"""Separate bounded local control and inference listeners. Never log request content."""
from concurrent.futures import ThreadPoolExecutor
import copy
import hashlib
import hmac
import http.client
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import re
import resource
import socket
from socketserver import TCPServer
import threading
import time
from urllib.parse import urlsplit
import zlib

from .auth import AuthError, fetch_profile
from .config_store import RevisionConflict
from .configuration import ConfigurationError

# Many local agents can stream at once. The bound only guards against runaway local clients.
RELAY_CAPACITY = 256
VERIFY_WAIT = 30
# These clear by themselves, for example while logins synchronize after a restart. A 401 would
# tell Claude Code to sign in again; a 503 makes it retry.
TRANSIENT_AUTH = {"sync-busy", "source-busy", "profile-unavailable", "profile-cooldown", "stopped"}
MAX_BODY = 32 * 1024 * 1024
MAX_DECODED = 64 * 1024 * 1024
HOP = {"connection", "keep-alive", "proxy-authenticate", "proxy-authorization", "te", "trailer", "transfer-encoding", "upgrade", "host", "content-length"}


class RequestError(ValueError):
    pass


def decode_body(body, encoding):
    if not encoding or encoding == "identity": return body
    if encoding != "gzip": raise RequestError("Unsupported content encoding.")
    decoder = zlib.decompressobj(16 + zlib.MAX_WBITS)
    try: result = decoder.decompress(body, MAX_DECODED + 1)
    except zlib.error: raise RequestError("Invalid gzip data.")
    if len(result) > MAX_DECODED or decoder.unconsumed_tail or not decoder.eof or decoder.unused_data:
        raise RequestError("Compressed request is too large or malformed.")
    return result


def rewrite_body(body, encoding, source, target):
    decoded = decode_body(body, encoding)
    try:
        data = json.loads(decoded, parse_constant=lambda _: (_ for _ in ()).throw(ValueError()))
    except (ValueError, UnicodeError, RecursionError): raise RequestError("A valid JSON request is required.")
    if not isinstance(data, dict): raise RequestError("The request must be a JSON object.")
    metadata = data.get("metadata")
    if isinstance(metadata, dict) and isinstance(metadata.get("user_id"), str):
        metadata["user_id"] = metadata["user_id"].replace(source.account_uuid, target.account_uuid)
    # Decode once and send identity encoding. Never inspect or rewrite prompts, tools or messages.
    return json.dumps(data, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode()


def upstream_headers(incoming, session, source):
    result = {}
    for name, value in incoming.items():
        key = name.lower()
        if key in ("anthropic-version", "anthropic-beta", "user-agent", "content-type", "x-app", "x-claude-code-session-id") or key.startswith("x-stainless-"):
            result[key] = value
        elif "organization" in key and key.startswith(("anthropic-", "x-")) and session.organization_uuid:
            if value == source.organization_uuid: result[key] = session.organization_uuid
    result.update(authorization="Bearer " + session.token, **{"accept-encoding":"identity", "content-type":"application/json"})
    beta = result.get("anthropic-beta", "")
    if "oauth-2025-04-20" not in [item.strip() for item in beta.split(",")]:
        result["anthropic-beta"] = (beta + "," if beta else "") + "oauth-2025-04-20"
    return result


def raise_descriptor_limit(wanted=4096):
    """launchd starts jobs with 256 descriptors; each relayed stream needs two."""
    soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
    target = wanted if hard == resource.RLIM_INFINITY else min(wanted, hard)
    if soft != resource.RLIM_INFINITY and soft < target:
        resource.setrlimit(resource.RLIMIT_NOFILE, (target, hard))
    return resource.getrlimit(resource.RLIMIT_NOFILE)[0]


class BoundedServer(HTTPServer):
    allow_reuse_address = True
    request_queue_size = 128  # The inherited backlog of 5 drops bursts of new agents.

    def __init__(self, address, runtime, role, capacity=8, upstream_factory=None, source_verifier=fetch_profile):
        self.runtime, self.role = runtime, role
        self.capacity = threading.BoundedSemaphore(capacity)
        self.executor = ThreadPoolExecutor(max_workers=capacity, thread_name_prefix="cap-" + role)
        self.upstream_factory = upstream_factory or (lambda: http.client.HTTPSConnection("api.anthropic.com", timeout=600))
        self.source_verifier = source_verifier
        self.verified_sources = {}
        self.verify_lock = threading.Lock()
        self.verify_capacity = threading.BoundedSemaphore(2)
        self.active_lock = threading.Lock()
        self.clients, self.outgoing = set(), set()
        self.stopped = False
        super().__init__(address, Handler)

    def server_bind(self):
        # HTTPServer normally resolves a reverse hostname here. A fixed loopback
        # listener needs no DNS, and should start even when a resolver is slow.
        TCPServer.server_bind(self)
        self.server_name = self.server_address[0]
        self.server_port = self.server_address[1]

    def process_request(self, request, address):
        if not self.capacity.acquire(False):
            try: request.sendall(b"HTTP/1.1 503 Service Unavailable\r\nContent-Length: 0\r\nRetry-After: 2\r\nConnection: close\r\n\r\n")
            except OSError: pass
            self.shutdown_request(request)
            return
        def run():
            with self.active_lock: self.clients.add(request)
            try: self.finish_request(request, address)
            except (OSError, ValueError, http.client.HTTPException): pass
            finally:
                self.shutdown_request(request)
                with self.active_lock: self.clients.discard(request)
                self.capacity.release()
        self.executor.submit(run)

    def server_close(self):
        super().server_close()
        self.executor.shutdown(wait=True)

    def abort_active(self):
        with self.active_lock: sockets, outgoing = list(self.clients), list(self.outgoing)
        for connection in outgoing:
            if getattr(connection, "sock", None): sockets.append(connection.sock)
        for client in sockets:
            try: client.shutdown(socket.SHUT_RDWR)
            except OSError: pass

    def _source_verified(self, key):
        with self.verify_lock:
            self.verified_sources = {k:v for k,v in self.verified_sources.items() if v > time.monotonic()}
            if key in self.verified_sources: return True
            if len(self.verified_sources) >= 128: raise AuthError("source-busy", "Too many login changes; retry shortly.")
            return False

    def source_login(self, account_id, authorization):
        if not authorization.startswith("Bearer ") or not 24 <= len(authorization) <= 16384:
            raise AuthError("subscription-required", "Only verified Claude subscription sessions can use shared routing.")
        source = self.runtime.acquire(account_id)
        token = authorization[7:]
        if hmac.compare_digest(token, source.token): return source
        key = hashlib.sha256((source.principal + "\0" + token).encode()).hexdigest()
        if self._source_verified(key): return source
        # Agents sharing a renewed login arrive together. Wait for the lookup in progress and reuse it.
        if not self.verify_capacity.acquire(timeout=VERIFY_WAIT): raise AuthError("source-busy", "Login verification is busy; retry shortly.")
        try:
            if self._source_verified(key): return source
            profile = self.source_verifier(token)
            account, organization = profile.get("account") or {}, profile.get("organization") or {}
            account_uuid = account.get("uuid") or profile.get("account_uuid") or profile.get("accountUuid")
            organization_uuid = organization.get("uuid") or profile.get("organization_uuid") or profile.get("organizationUuid") or ""
            if account_uuid != source.account_uuid or organization_uuid != source.organization_uuid:
                raise AuthError("source-mismatch", "The calling session does not match this imported subscription profile.")
            with self.verify_lock: self.verified_sources[key] = time.monotonic() + 60
            return source
        except (OSError, ValueError, AttributeError, http.client.HTTPException):
            raise AuthError("source-unverified", "The calling subscription could not be verified.")
        finally: self.verify_capacity.release()


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "ClaudeAccountPanel"
    sys_version = ""

    def setup(self):
        super().setup()
        self.connection.settimeout(15)

    def log_message(self, *args): pass

    def handle_expect_100(self):
        self.send_error(417, "Send the request without Expect.")
        return False

    def parse_request(self):
        if not super().parse_request(): return False
        self.close_connection = True
        headers = self.headers
        if len(self.path) > 4096 or len(headers) > 64 or sum(len(k)+len(v) for k,v in headers.items()) > 32768:
            self.json_response(431, {"error":"Request headers are too large."}); return False
        for key in ("Host", "Authorization", "Content-Length", "Content-Type", "Content-Encoding", "Transfer-Encoding", "Origin", "x-api-key"):
            if len(headers.get_all(key, [])) > 1:
                self.json_response(400, {"error":"Duplicate framing or authentication header."}); return False
        if headers.get("Content-Length") is not None and headers.get("Transfer-Encoding") is not None:
            self.json_response(400, {"error":"Ambiguous request framing."}); return False
        expected = (f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}")
        if headers.get("Host") not in expected or headers.get("Origin") is not None or headers.get("Sec-Fetch-Site", "none") != "none":
            self.json_response(403, {"error":"This endpoint accepts local native clients only."}); return False
        return True

    def json_response(self, status, data, headers=None):
        body = json.dumps(data, ensure_ascii=False, allow_nan=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        for key, value in (headers or {}).items(): self.send_header(key, value)
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True
        self.wfile.write(body)

    def read_body(self, limit=MAX_BODY):
        transfer = self.headers.get("Transfer-Encoding")
        if transfer is not None:
            if transfer.lower() != "chunked": raise RequestError("Unsupported transfer encoding.")
            parts, length, count = [], 0, 0
            while True:
                line = self.rfile.readline(130)
                if len(line) > 128 or not line.endswith(b"\r\n"): raise RequestError("Invalid chunk framing.")
                number = line[:-2].split(b";", 1)[0]
                if not re.fullmatch(b"[0-9a-fA-F]{1,8}", number): raise RequestError("Invalid chunk length.")
                size = int(number, 16)
                length += size; count += 1
                if length > limit or count > 65536: raise RequestError("Request body is too large.")
                if not size:
                    if self.rfile.readline(8194) != b"\r\n": raise RequestError("Request trailers are unsupported.")
                    return b"".join(parts)
                data = self.rfile.read(size)
                if len(data) != size or self.rfile.read(2) != b"\r\n": raise RequestError("Incomplete chunk.")
                parts.append(data)
        raw = self.headers.get("Content-Length", "0")
        if not re.fullmatch(r"[0-9]{1,9}", raw): raise RequestError("Invalid content length.")
        length = int(raw)
        if length > limit: raise RequestError("Request body is too large.")
        body = self.rfile.read(length)
        if len(body) != length: raise RequestError("Incomplete request body.")
        return body

    def do_GET(self): self.dispatch()
    def do_POST(self): self.dispatch()
    def do_HEAD(self): self.json_response(405, {"error":"Unsupported method."})

    def dispatch(self):
        try:
            if self.server.role == "control": self.control()
            else: self.relay()
        except RevisionConflict as error:
            self.json_response(409, {"error":str(error), "revision":error.revision})
        except ConfigurationError as error:
            self.json_response(400, {"error":str(error), "issues":[i.as_dict() for i in error.issues]})
        except AuthError as error:
            if error.code in TRANSIENT_AUTH:
                self.json_response(503, {"type":"error", "error":{"type":"api_error", "code":error.code, "message":str(error)}}, {"Retry-After":"2"}); return
            self.json_response(401, {"type":"error", "error":{"type":"authentication_error", "code":error.code, "message":str(error)}})
        except (ValueError, UnicodeError, RecursionError) as error:
            self.json_response(400, {"error":str(error) if isinstance(error, ValueError) and not isinstance(error, json.JSONDecodeError) else "Invalid request."})
        except (BrokenPipeError, ConnectionResetError): pass
        except (OSError, http.client.HTTPException):
            self.json_response(503, {"error":"The local service could not finish this request. Retry explicitly."})

    def control(self):
        runtime = self.server.runtime
        path = urlsplit(self.path)
        bootstrap = re.fullmatch(r"/bootstrap/([A-Za-z0-9_-]{32,128})/v1/messages", path.path)
        if bootstrap and self.command == "POST":
            self.read_body(256 * 1024)
            status, message = runtime.broker.accept_bootstrap(bootstrap[1], self.headers.get("Authorization", ""), self.headers.get("x-api-key") is not None)
            self.json_response(status, {"type":"error", "error":{"type":"authentication_error" if status == 401 else "invalid_request_error", "message":message}})
            return
        if not hmac.compare_digest(self.headers.get("Authorization", ""), "Bearer " + runtime.config["controlToken"]):
            self.json_response(403, {"error":"Unauthorized local request."}); return
        if self.path == "/state" and self.command == "GET": self.json_response(200, runtime.public_state())
        elif self.path == "/export" and self.command == "GET": self.json_response(200, runtime.settings.export_settings())
        elif self.path == "/action" and self.command == "POST":
            if self.headers.get_content_type() != "application/json" or self.headers.get("Content-Encoding") not in (None, "identity"):
                raise RequestError("Settings actions require uncompressed JSON.")
            body = json.loads(self.read_body(256 * 1024), parse_constant=lambda _: (_ for _ in ()).throw(ValueError("Non-finite JSON value.")))
            self.json_response(200, runtime.action(body))
        else: self.json_response(404, {"error":"Not found."})

    def relay(self):
        runtime = self.server.runtime
        parsed = urlsplit(self.path)
        match = re.fullmatch(r"/relay/([A-Za-z0-9_-]{32,128})/([a-z0-9][a-z0-9_-]{0,63})(/.*)", parsed.path)
        if not match or not hmac.compare_digest(match[1], runtime.config["relayToken"]):
            self.json_response(404, {"error":"Not found."}); return
        account_id, endpoint = match[2], match[3]
        if endpoint not in ("/v1/messages", "/v1/messages/count_tokens", "/api/hello") or len(parsed.query) > 2048:
            self.json_response(403, {"error":"Unsupported upstream endpoint."}); return
        if self.headers.get("x-api-key") is not None: raise AuthError("api-key-unsupported", "API key requests cannot use subscription account routing.")
        with runtime.lock:
            source_account = runtime._account_locked(account_id)
            if not runtime.config["routingEnabled"] or not source_account["enabled"] or not source_account["routeSessions"]:
                raise RequestError("This profile has not enabled shared session routing.")
        source = self.server.source_login(account_id, self.headers.get("Authorization", ""))
        if endpoint == "/api/hello" and self.command == "GET": self.json_response(200, {}); return
        if self.command != "POST": self.json_response(405, {"error":"Unsupported method."}); return
        if self.headers.get_content_type() != "application/json": raise RequestError("A JSON model request is required.")
        body = self.read_body()
        encoding = self.headers.get("Content-Encoding", "identity").lower()
        with runtime.request_slot(self.headers.get("x-claude-code-session-id", "")[:256]):
            started, connection, excluded, principals = False, None, set(), set()
            try:
                account, policy = runtime.select()
                attempt, refreshed = 0, False
                while attempt <= policy["maxFailoverAttempts"]:
                    target = runtime.acquire(account["id"])
                    outgoing = rewrite_body(body, encoding, source, target)
                    connection = self.server.upstream_factory()
                    with self.server.active_lock: self.server.outgoing.add(connection)
                    connection.request("POST", endpoint + ("?" + parsed.query if parsed.query else ""), body=outgoing, headers=upstream_headers(self.headers, target, source))
                    response = connection.getresponse()
                    runtime.ingest_headers(account["id"], response.headers)
                    refresh_failed = False
                    if response.status == 401 and not refreshed:
                        refreshed = True
                        runtime.broker.invalidate(account["id"])
                        try:
                            fresh = runtime.acquire(account["id"], force=True, refresh=True)
                            if fresh.token != target.token:
                                with self.server.active_lock: self.server.outgoing.discard(connection)
                                connection.close(); connection = None
                                continue
                        except AuthError: refresh_failed = True
                    retry = response.status in (401, 429) and policy["mode"] == "auto" and attempt < policy["maxFailoverAttempts"]
                    if response.status in (401, 429) and not refresh_failed: runtime.reject(account["id"], response.status, response.headers)
                    if retry:
                        excluded.add(account["id"]); principals.add("principal:" + target.principal)
                        try: replacement, _ = runtime.select(excluded, principals, policy)
                        except ValueError: replacement = None
                        if replacement:
                            with self.server.active_lock: self.server.outgoing.discard(connection)
                            connection.close(); connection = None
                            account = replacement
                            attempt += 1
                            continue
                    self.send_response(response.status)
                    connection_tokens = {x.strip().lower() for x in response.headers.get("Connection", "").split(",")}
                    for key, value in response.getheaders():
                        if key.lower() not in HOP | connection_tokens | {"set-cookie"}: self.send_header(key, value)
                    self.send_header("Connection", "close")
                    self.end_headers()
                    self.close_connection = True
                    started = True
                    while True:
                        chunk = response.read1(32768)
                        if not chunk: break
                        self.wfile.write(chunk); self.wfile.flush()
                    break
            except (BrokenPipeError, ConnectionResetError): pass
            except RequestError as error:
                if not started: self.json_response(400, {"error":str(error)})
            except (OSError, http.client.HTTPException, ValueError):
                if not started:
                    self.json_response(503, {"type":"error", "error":{"type":"api_error", "message":"No verified account can complete this request. Check account status in Claude Accounts and retry explicitly."}})
                # A partly forwarded response is closed; it is never replayed on another account.
            finally:
                if connection:
                    with self.server.active_lock: self.server.outgoing.discard(connection)
                    connection.close()
