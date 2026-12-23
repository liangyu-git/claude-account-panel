"""Official-CLI authentication delegation; this module never reads macOS Keychain."""
from dataclasses import dataclass, field
import hashlib
import http.client
import json
import os
from pathlib import Path
import secrets
import signal
import subprocess
import tempfile
import threading
import time

from .storage import private_directory
from .usage import retry_after_seconds

AUTH_VARIABLES = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CLAUDE_CODE_OAUTH_TOKEN",
                  "ANTHROPIC_BASE_URL", "ANTHROPIC_PROFILE", "CLAUDE_CONFIG_DIR",
                  "CLAUDE_SECURE_STORAGE_DIR", "CLAUDE_CODE_USE_BEDROCK",
                  "CLAUDE_CODE_USE_VERTEX", "CLAUDE_CODE_USE_FOUNDRY")


class AuthError(ValueError):
    def __init__(self, code, message):
        self.code = code
        super().__init__(message)


@dataclass(frozen=True)
class AuthSession:
    token: str = field(repr=False)
    expires_at: float
    profile_identity: str
    account_uuid: str
    organization_uuid: str
    email: str = ""
    organization: str = ""

    @property
    def principal(self):
        return hashlib.sha256((self.account_uuid + "\0" + self.organization_uuid).encode()).hexdigest()


def profile_identity(account):
    return "default" if account["configDir"] is None else account["configDir"]


def clean_environment(account, extra=None):
    environment = dict(os.environ)
    for key in AUTH_VARIABLES: environment.pop(key, None)
    if account["configDir"] is not None: environment["CLAUDE_CONFIG_DIR"] = account["configDir"]
    environment.update(CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1", DISABLE_TELEMETRY="1", DISABLE_ERROR_REPORTING="1")
    if extra: environment.update(extra)
    return environment


def stop_process(process):
    if process is None or process.poll() is not None: return
    try: os.killpg(process.pid, signal.SIGTERM)
    except ProcessLookupError: return
    try: process.wait(timeout=2)
    except subprocess.TimeoutExpired:
        try: os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError: pass
        process.wait()


def fetch_profile(token):
    connection = http.client.HTTPSConnection("api.anthropic.com", timeout=15)
    try:
        connection.request("GET", "/api/oauth/profile", headers={
            "Authorization": "Bearer " + token, "anthropic-beta": "oauth-2025-04-20",
            "Accept": "application/json", "User-Agent": "ClaudeAccountPanel/0.3.6"})
        response = connection.getresponse()
        body = response.read(1024 * 1024 + 1)
        if response.status in (401, 403):
            raise AuthError("login-required", "The subscription login could not be verified. Sign in again.")
        if response.status != 200 or len(body) > 1024 * 1024:
            error = AuthError("profile-unavailable", "Account identity lookup is temporarily unavailable; login remains unverified.")
            error.retry_after = max(30, retry_after_seconds(response.getheader("Retry-After")) or 60)
            raise error
        return json.loads(body)
    finally:
        connection.close()


class AuthBroker:
    def __init__(self, directory, cli_command, relay_base, metadata, verifier=fetch_profile, clock=time.time, extra_environment=None, sync_timeout=25):
        self.directory = private_directory(Path(directory) / "auth-setup")
        self.command = [cli_command] if isinstance(cli_command, str) else list(cli_command)
        self.relay_base = relay_base
        self.metadata = metadata
        self.verifier = verifier
        self.clock = clock
        self.extra_environment = extra_environment
        self.sync_timeout = sync_timeout
        self.lock = threading.RLock()
        self.account_locks = {}
        self.sessions = {}
        self.verification_pending = {}
        self.paused = set()
        self.bad_token_hashes = {}
        self.tickets = {}
        self.capacity = threading.BoundedSemaphore(2)
        self.closed = False

    def close(self):
        with self.lock:
            self.closed = True
            for pending in self.tickets.values(): pending["event"].set()
            self.sessions.clear()
            self.verification_pending.clear()

    def invalidate(self, account_id, pause=False):
        with self.lock:
            previous = self.sessions.pop(account_id, None)
            self.verification_pending.pop(account_id, None)
            if previous: self.bad_token_hashes[account_id] = hashlib.sha256(previous.token.encode()).hexdigest()
            if pause: self.paused.add(account_id)

    def public_identity(self, account_id, expected_profile=None):
        with self.lock:
            session = self.sessions.get(account_id)
            if session is None or (expected_profile is not None and session.profile_identity != expected_profile): return {}
            return {"principal": session.principal, "accountUuid": session.account_uuid,
                    "organizationUuid": session.organization_uuid, "email": session.email,
                    "organization": session.organization}

    def acquire(self, account, force=False, refresh=False):
        account_id = account["id"]
        with self.lock:
            if self.closed: raise AuthError("stopped", "The account service is stopping.")
            account_lock = self.account_locks.setdefault(account_id, threading.Lock())
        with account_lock:
            with self.lock:
                cached = self.sessions.get(account_id)
                if not force and cached and cached.profile_identity == profile_identity(account) and cached.expires_at > self.clock() + 60:
                    return cached
                if account_id in self.paused and not force:
                    raise AuthError("sync-paused", "Login synchronization is paused. Choose Sync login or Sign in to retry.")
                if force:
                    self.paused.discard(account_id)
                    self.verification_pending.pop(account_id, None)
                pending = self.verification_pending.get(account_id)
                if pending and pending["profile"] != profile_identity(account):
                    self.verification_pending.pop(account_id, None); pending = None
                if pending and pending["expiresAt"] <= self.clock():
                    self.paused.add(account_id)
                    self.verification_pending.pop(account_id, None)
                    raise AuthError("profile-verification-expired", "Identity verification did not recover. Choose Sync login to retry.")
                if pending and pending["retryAt"] > self.clock():
                    raise AuthError("profile-cooldown", "Account identity lookup is cooling down. No login process was restarted.")
            if not self.capacity.acquire(timeout=1):
                raise AuthError("sync-busy", "Other login synchronizations are in progress. Try again shortly.")
            try:
                session = self._verify_token(account, pending["token"]) if pending else self._synchronize(account, refresh)
                with self.lock: self.sessions[account_id] = session
                return session
            except AuthError as error:
                if error.code not in ("profile-unavailable", "profile-cooldown"):
                    with self.lock: self.paused.add(account_id)
                raise
            except (OSError, ValueError, subprocess.SubprocessError):
                with self.lock: self.paused.add(account_id)
                raise AuthError("login-required", "Official Claude Code could not synchronize this subscription login.")
            finally:
                self.capacity.release()

    def _synchronize(self, account, refresh):
        environment = clean_environment(account, self.extra_environment)
        status = subprocess.run(self.command + ["auth", "status", "--json"], env=environment,
                                cwd=self.directory, capture_output=True, timeout=12)
        try: details = json.loads(status.stdout)
        except (ValueError, TypeError): details = {}
        if not isinstance(details, dict) or details.get("loggedIn") is not True or details.get("authMethod") != "claude.ai":
            raise AuthError("login-required", "Sign in to a Claude subscription with official Claude Code first.")
        with self.lock:
            if self.closed: raise AuthError("stopped", "The account service is stopping.")
        ticket = secrets.token_urlsafe(36)
        event = threading.Event()
        pending = {"event": event, "accountId": account["id"], "expiresAt": self.clock() + 30,
                   "token": None, "refresh": refresh, "challenged": False}
        with self.lock: self.tickets[ticket] = pending
        descriptor, filename = tempfile.mkstemp(prefix="login-", suffix=".json", dir=self.directory)
        process = None
        try:
            os.fchmod(descriptor, 0o600)
            with os.fdopen(descriptor, "w") as stream:
                json.dump({"env": {"ANTHROPIC_BASE_URL": self.relay_base() + "/bootstrap/" + ticket}}, stream)
            # Only a private filename appears in process arguments, never the routing capability or OAuth token.
            arguments = self.command + ["--safe-mode", "-p", "Synchronize local login only.", "--model", "haiku",
                         "--tools", "", "--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}',
                         "--no-session-persistence", "--settings", filename]
            process = subprocess.Popen(arguments, cwd=self.directory, env=environment, stdin=subprocess.DEVNULL,
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            deadline = time.monotonic() + self.sync_timeout
            while time.monotonic() < deadline and not event.wait(0.1):
                if process.poll() is not None: break
            if not pending["token"]:
                raise AuthError("sync-failed", "Login synchronization did not complete; automatic retries are paused.")
            token = pending["token"]
            return self._verify_token(account, token)
        finally:
            with self.lock: self.tickets.pop(ticket, None)
            try: process.wait(timeout=2) if process is not None else None
            except subprocess.TimeoutExpired: stop_process(process)
            Path(filename).unlink(missing_ok=True)

    def _verify_token(self, account, token):
        try:
            profile = self.verifier(token)
        except (OSError, http.client.HTTPException, ValueError) as error:
            if isinstance(error, AuthError) and error.code != "profile-unavailable": raise
            with self.lock:
                previous = self.verification_pending.get(account["id"], {})
                self.verification_pending[account["id"]] = {
                    "token": token, "profile": profile_identity(account),
                    "expiresAt": previous.get("expiresAt", self.clock() + 300),
                    "retryAt": self.clock() + min(300, max(30, getattr(error, "retry_after", 60)))}
            raise AuthError("profile-unavailable", "Account identity lookup is temporarily unavailable. The captured login stays in memory for a bounded retry.")
        with self.lock: self.verification_pending.pop(account["id"], None)
        if not isinstance(profile, dict): raise AuthError("identity-mismatch", "The account identity was not verified.")
        actual_account = profile.get("account") or {}
        actual_org = profile.get("organization") or {}
        if not isinstance(actual_account, dict) or not isinstance(actual_org, dict):
            raise AuthError("identity-mismatch", "The account identity was not verified.")
        account_uuid = actual_account.get("uuid") or profile.get("account_uuid") or profile.get("accountUuid")
        organization_uuid = actual_org.get("uuid") or profile.get("organization_uuid") or profile.get("organizationUuid") or ""
        expected = self.metadata(account)
        if not isinstance(account_uuid, str) or not account_uuid or len(account_uuid) > 128:
            raise AuthError("identity-mismatch", "The account identity was not verified.")
        if not isinstance(organization_uuid, str) or len(organization_uuid) > 128:
            raise AuthError("identity-mismatch", "The organization identity was not verified.")
        if expected.get("accountUuid") and expected["accountUuid"] != account_uuid:
            raise AuthError("identity-mismatch", "This profile's login changed. Sign in again before routing conversations.")
        if expected.get("organizationUuid") and organization_uuid != expected["organizationUuid"]:
            raise AuthError("identity-mismatch", "This profile's organization changed. Review the login before routing conversations.")
        email = actual_account.get("email_address") or actual_account.get("email") or expected.get("email") or ""
        organization = actual_org.get("name") or expected.get("organization") or ""
        return AuthSession(token, self.clock() + 6 * 3600, profile_identity(account), account_uuid, organization_uuid,
                           email if isinstance(email, str) else "", organization if isinstance(organization, str) else "")

    def accept_bootstrap(self, ticket, authorization, has_api_key=False):
        with self.lock:
            pending = self.tickets.get(ticket)
            if pending is None or pending["expiresAt"] < self.clock() or pending["token"] is not None:
                return 404, "No pending login synchronization."
            if has_api_key or not authorization.startswith("Bearer ") or not 24 <= len(authorization) <= 16384:
                return 401, "A Claude subscription login is required."
            token = authorization[7:]
            old_hash = self.bad_token_hashes.get(pending["accountId"])
            if pending["refresh"] and not pending["challenged"] and old_hash == hashlib.sha256(token.encode()).hexdigest():
                pending["challenged"] = True
                return 401, "OAuth token has expired. Please refresh your access token."
            pending["token"] = token
            pending["event"].set()
            return 400, "Local login synchronization completed; no model request was submitted."
