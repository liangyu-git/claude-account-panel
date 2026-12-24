import concurrent.futures
import gzip
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import socket
import threading
import time
import unittest
from unittest.mock import patch

from cap.transport import BoundedServer, MAX_DECODED, RELAY_CAPACITY, RequestError, decode_body, raise_descriptor_limit
from cap.storage import atomic_json, read_json
from tests.test_runtime import RuntimeFixture


class Upstream(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(self,*args): pass
    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        self.server.calls.append(({k.lower():v for k,v in self.headers.items()},json.loads(body)))
        if self.server.statuses:
            code = self.server.statuses.pop(0)
            if code != 200:
                self.send_response(code); self.send_header("Content-Length","0"); self.send_header("Retry-After","60"); self.end_headers(); return
        self.send_response(200)
        self.send_header("Content-Type","text/event-stream")
        self.send_header("Connection","close")
        self.end_headers()
        self.close_connection = True
        self.wfile.write(b"data: first\n\n"); self.wfile.flush()
        self.server.first.set()
        if self.server.hold: self.server.release.wait(5)
        if self.server.partial: return
        self.wfile.write(b"data: last\n\n"); self.wfile.flush()


class TransportFixture(RuntimeFixture):
    def setUp(self):
        super().setUp()
        self.upstream = ThreadingHTTPServer(("127.0.0.1",0),Upstream)
        self.upstream.calls, self.upstream.statuses = [],[]
        self.upstream.first, self.upstream.release = threading.Event(),threading.Event()
        self.upstream.hold = self.upstream.partial = False
        self.control = BoundedServer(("127.0.0.1",0),self.runtime,"control",capacity=4)
        self.relay = BoundedServer(("127.0.0.1",0),self.runtime,"relay",capacity=2,
            upstream_factory=lambda:http.client.HTTPConnection("127.0.0.1",self.upstream.server_port,timeout=5),
            source_verifier=lambda token:{"account":{"uuid":"unrelated-synthetic-uuid"},"organization":{"uuid":"example-org"}})
        self.runtime.configure_ports(self.control.server_port,self.relay.server_port)
        self.threads = []
        for server in (self.control,self.relay,self.upstream):
            thread=threading.Thread(target=server.serve_forever,kwargs={"poll_interval":.02},daemon=True); thread.start(); self.threads.append(thread)
        self.activate()

    def tearDown(self):
        self.upstream.release.set()
        for server in (self.control,self.relay,self.upstream): server.shutdown(); server.server_close()
        for thread in self.threads: thread.join(2)
        super().tearDown()

    def control_request(self,path="/state",body=None,headers=None):
        client = http.client.HTTPConnection("127.0.0.1",self.control.server_port,timeout=3)
        auth={"Authorization":"Bearer "+self.runtime.config["controlToken"],"Content-Type":"application/json"}
        auth.update(headers or {})
        client.request("POST" if body is not None else "GET",path,body=json.dumps(body).encode() if body else None,headers=auth)
        response=client.getresponse(); data=response.read(); status=response.status; client.close()
        return status,json.loads(data)

    def model(self,source="personal",headers=None,path="/v1/messages",body=None,stream=False):
        session = self.runtime.acquire(source)
        payload = body or {"model":"synthetic","messages":[{"role":"user","content":"leave personal-uuid in message"}],"metadata":{"user_id":"account_"+session.account_uuid+"_session_example"},"stream":True}
        raw = payload if isinstance(payload,bytes) else json.dumps(payload).encode()
        auth={"Authorization":"Bearer "+session.token,"Content-Type":"application/json","x-claude-code-session-id":"synthetic-session"}
        auth.update(headers or {})
        client = http.client.HTTPConnection("127.0.0.1",self.relay.server_port,timeout=4)
        client.request("POST", "/relay/"+self.runtime.config["relayToken"]+"/"+source+path,body=raw,headers=auth)
        response=client.getresponse()
        if stream: return client,response
        data=response.read(); status=response.status; client.close(); return status,data


class TransportTests(TransportFixture):
    def test_control_rejects_host_origin_and_wrong_capabilities(self):
        with patch("socket.getfqdn",side_effect=AssertionError("Loopback startup must not resolve a hostname")):
            local=BoundedServer(("127.0.0.1",0),self.runtime,"control",capacity=1)
            self.assertGreater(local.server_port,0)
            local.server_close()
        for headers in ({"Host":"evil.example"},{"Origin":"http://evil.example"},{"Authorization":"Bearer "+self.runtime.config["relayToken"]},{"Sec-Fetch-Site":"same-origin"}):
            self.assertEqual(self.control_request(headers=headers)[0],403)
        self.assertEqual(self.control_request()[0],200)

    def test_stale_action_conflict_is_reported_with_latest_revision(self):
        revision=self.runtime.config["revision"]
        self.action("use",accountId="work")
        code,payload=self.control_request("/action",{"action":"auto","ifRevision":revision})
        self.assertEqual(code,409); self.assertGreater(payload["revision"],revision)

    def test_only_opted_in_subscription_profile_can_submit_a_model_request(self):
        self.assertEqual(self.model(headers={"x-api-key":"synthetic-api-key"})[0],401)
        self.assertEqual(self.model(headers={"Authorization":"Bearer mismatching-token-value-long-enough"})[0],401)
        self.assertEqual(self.upstream.calls,[])

    def test_request_moves_to_an_account_read_a_few_minutes_ago(self):
        self.now += 400
        prefix = "anthropic-ratelimit-unified-"
        self.runtime.ingest_headers("personal", {prefix+"5h-utilization": ".99", prefix+"5h-reset": "2000", prefix+"7d-utilization": ".2", prefix+"7d-reset": "9000"})
        self.assertEqual(self.model()[0], 200); self.assertEqual(self.runtime.rule_state.active_account, "work")

    def test_temporary_login_states_ask_for_a_retry_instead_of_a_new_login(self):
        from cap.auth import AuthError
        token=self.runtime.acquire("personal").token
        for code,expected in (("sync-busy",503),("source-busy",503),("profile-unavailable",503),("profile-cooldown",503),("stopped",503),("login-required",401),("identity-mismatch",401)):
            with self.subTest(code=code),patch.object(self.relay,"source_login",side_effect=AuthError(code,"Synthetic state.")):
                client=http.client.HTTPConnection("127.0.0.1",self.relay.server_port,timeout=4)
                client.request("POST","/relay/"+self.runtime.config["relayToken"]+"/personal/v1/messages",body=b"{}",headers={"Authorization":"Bearer "+token,"Content-Type":"application/json"})
                response=client.getresponse();response.read();client.close()
                self.assertEqual(response.status,expected)
                self.assertEqual(response.getheader("Retry-After"),"2" if expected==503 else None)
        self.assertEqual(self.upstream.calls,[])

    def test_unsupported_paths_and_bad_json_never_reach_upstream(self):
        for path in ("/api/oauth/profile","/v1/../messages","/v1/messages/extra","/v1/%6dessages"):
            self.assertEqual(self.model(path=path)[0],403)
        self.assertEqual(self.model(body=b"[]")[0],400)
        self.assertEqual(self.upstream.calls,[])

    def test_gzip_metadata_changes_only_account_and_keeps_message_content(self):
        self.action("use",accountId="work")
        body={"metadata":{"user_id":"account_personal-uuid_session_keep"},"messages":[{"content":"personal-uuid in prompt"}],"model":"synthetic"}
        self.assertEqual(self.model(body=gzip.compress(json.dumps(body).encode()),headers={"Content-Encoding":"gzip"})[0],200)
        headers,actual=self.upstream.calls[0]
        self.assertEqual(actual["metadata"]["user_id"],"account_work-uuid_session_keep")
        self.assertEqual(actual["messages"],body["messages"])
        self.assertNotIn("content-encoding",headers)
        self.assertEqual(headers["authorization"],"Bearer "+self.runtime.acquire("work").token)

    def test_active_stream_stays_pinned_and_control_is_available_when_relay_is_full(self):
        self.upstream.hold=True
        first,response=self.model(stream=True)
        self.assertEqual(response.read(len(b"data: first\n\n")),b"data: first\n\n")
        second,response2=self.model(stream=True)
        self.assertEqual(response2.read(len(b"data: first\n\n")),b"data: first\n\n")
        started=time.monotonic()
        code,state=self.control_request("/action",{"action":"use","accountId":"work","ifRevision":self.runtime.config["revision"]})
        self.assertEqual(code,200); self.assertEqual(state["activeAccount"],"work")
        self.assertLess(time.monotonic()-started,1.5)
        self.upstream.release.set()
        self.assertIn(b"data: last",response.read()); response2.read(); first.close(); second.close()
        self.assertTrue(all(headers["authorization"]=="Bearer "+self.runtime.acquire("personal").token for headers,_ in self.upstream.calls))
        self.assertEqual(self.model()[0],200)
        self.assertEqual(self.upstream.calls[-1][0]["authorization"],"Bearer "+self.runtime.acquire("work").token)

    def test_definite_429_retries_before_any_bytes_and_rejects_duplicate_principal(self):
        self.upstream.statuses=[429,200]
        code,body=self.model()
        self.assertEqual(code,200); self.assertEqual(body,b"data: first\n\ndata: last\n\n")
        tokens=[headers["authorization"] for headers,_ in self.upstream.calls]
        self.assertNotEqual(tokens[0],tokens[1])
        self.assertEqual(self.runtime.snapshots["personal"]["queryStatus"],"current")

    def test_partial_response_is_never_replayed_and_manual_pin_does_not_fail_over(self):
        self.upstream.partial=True
        code,body=self.model()
        self.assertEqual(code,200); self.assertEqual(body,b"data: first\n\n"); self.assertEqual(len(self.upstream.calls),1)
        self.upstream.statuses=[429]
        self.action("use",accountId="personal")
        self.assertEqual(self.model()[0],429); self.assertEqual(len(self.upstream.calls),2)

    def test_ambiguous_framing_invalid_chunks_and_browser_requests_are_rejected(self):
        prefix=("POST /relay/"+self.runtime.config["relayToken"]+"/personal/v1/messages HTTP/1.1\r\nHost: 127.0.0.1:"+str(self.relay.server_port)+"\r\nAuthorization: Bearer "+self.runtime.acquire("personal").token+"\r\nContent-Type: application/json\r\n")
        cases=["Content-Length: 1\r\nTransfer-Encoding: chunked\r\n\r\n0\r\n\r\n",
               "Content-Length: 1\r\nContent-Length: 2\r\n\r\n{}",
               "Transfer-Encoding: chunked\r\n\r\n+1\r\nx\r\n0\r\n\r\n",
               "Content-Length: 999999999\r\n\r\n"]
        for suffix in cases:
            with socket.create_connection(("127.0.0.1",self.relay.server_port),timeout=2) as client:
                client.sendall((prefix+suffix).encode()); response=client.recv(4096)
                self.assertIn(b"400",response.split(b"\r\n",1)[0])
        self.assertEqual(self.upstream.calls,[])

    def test_query_401_and_provider_401_are_distinct_from_query_429(self):
        self.upstream.statuses=[401,200]
        self.assertEqual(self.model()[0],200)
        self.assertEqual(self.runtime.snapshots["personal"]["authStatus"],"login-required")
        self.assertEqual(self.runtime.public_state()["activeAccount"],"work")

    def test_duplicate_login_principal_is_not_a_spare_account(self):
        from cap.auth import AuthSession
        personal=self.runtime.acquire("personal")
        self.runtime.broker.sessions["work"]=AuthSession("different-synthetic-alias-token",999999,self.config["accounts"][1]["configDir"],personal.account_uuid,personal.organization_uuid)
        self.runtime.bindings.pop("work")
        alias=self.runtime.acquire("work")
        self.assertEqual(alias.principal,personal.principal)
        self.upstream.statuses=[429,200]
        self.assertEqual(self.model()[0],200)
        self.assertEqual(self.upstream.calls[-1][0]["authorization"],"Bearer "+self.runtime.acquire("research").token)

    def test_compressed_bomb_and_concatenated_stream_are_rejected(self):
        with self.assertRaises(RequestError): decode_body(gzip.compress(b"x"*(MAX_DECODED+1)),"gzip")
        with self.assertRaises(RequestError): decode_body(gzip.compress(b"{}")+gzip.compress(b"{}"),"gzip")
        with self.assertRaises(RequestError): decode_body(b"bad","gzip")


class DrainTests(TransportFixture):
    def settings(self): return read_json(Path(self.config["accounts"][0]["configDir"])/"settings.json",{}).get("env",{}).get("ANTHROPIC_BASE_URL")

    def test_reply_in_progress_finishes_and_no_request_slips_in_before_the_stop(self):
        self.upstream.hold=True
        client,response=self.model(stream=True)
        self.assertEqual(response.read(len(b"data: first\n\n")),b"data: first\n\n")
        self.assertIsNotNone(self.settings())
        code,state=self.control_request("/action",{"action":"drain"})
        self.assertEqual((code,state),(200,{"busy":1,"closed":False}))
        self.assertIsNone(self.settings())  # New sessions already go directly.
        late,response2=self.model(stream=True)  # A session that has not reloaded is still served.
        self.assertEqual(response2.status,200)
        self.assertEqual(self.runtime.drain(),{"busy":2,"closed":False})
        self.upstream.release.set()
        self.assertIn(b"data: last",response.read());self.assertIn(b"data: last",response2.read());client.close();late.close()
        deadline=time.monotonic()+3
        while self.runtime.inflight and time.monotonic()<deadline: time.sleep(.01)
        self.assertEqual(self.runtime.drain(),{"busy":0,"closed":True})
        calls=len(self.upstream.calls)
        self.assertEqual(self.model()[0],503);self.assertEqual(len(self.upstream.calls),calls)

    def test_upgrade_step_waits_for_a_real_reply_through_the_control_port(self):
        from cap.lifecycle import drain
        self.upstream.hold=True
        client,response=self.model(stream=True);response.read(len(b"data: first\n\n"))
        with patch("builtins.print"),concurrent.futures.ThreadPoolExecutor(1) as pool:
            waiting=pool.submit(drain,self.runtime.directory,20)
            with self.assertRaises(concurrent.futures.TimeoutError): waiting.result(timeout=1.2)
            self.upstream.release.set()
            self.assertIn(b"data: last",response.read());client.close()
            self.assertTrue(waiting.result(timeout=5))
        self.assertEqual(self.runtime.inflight,0);self.assertEqual(self.model()[0],503)

    def test_abandoned_upgrade_restores_routing(self):
        self.runtime.drain();self.assertIsNone(self.settings());self.assertEqual(self.model()[0],503)
        self.now+=15;self.runtime.expire_drain();self.assertIsNone(self.settings())
        self.now+=1;self.runtime.expire_drain()
        self.assertIn("/relay/",self.settings());self.assertEqual(self.model()[0],200)

    def test_abandoned_upgrade_leaves_a_profile_another_gateway_claimed(self):
        self.runtime.drain()
        path=Path(self.config["accounts"][0]["configDir"])/"settings.json"
        atomic_json(path,{"env":{"ANTHROPIC_BASE_URL":"https://gateway.example"}})
        self.now+=16;self.runtime.expire_drain()
        self.assertEqual(self.settings(),"https://gateway.example");self.assertFalse(self.runtime.config["routingEnabled"])

    def test_long_drain_stops_admitting_new_requests_but_keeps_the_running_reply(self):
        self.upstream.hold=True
        client,response=self.model(stream=True);response.read(len(b"data: first\n\n"))
        self.runtime.drain();self.now+=480
        self.assertEqual(self.runtime.drain(),{"busy":1,"closed":True});self.assertEqual(self.model()[0],503)
        self.upstream.release.set();self.assertIn(b"data: last",response.read());client.close()

    def test_failed_route_restore_does_not_start_a_drain(self):
        path=Path(self.config["accounts"][0]["configDir"])/"settings.json";before=path.read_bytes();path.write_text("[]")
        try:
            self.assertEqual(self.control_request("/action",{"action":"drain"})[0],400)
            self.assertIsNone(self.runtime.drain_started);self.assertFalse(self.runtime.drain_closed)
        finally:path.write_bytes(before)


class ManyAgentsTests(TransportFixture):
    AGENTS = 100

    def setUp(self):
        self.assertGreaterEqual(raise_descriptor_limit(), 1024)
        with patch.object(ThreadingHTTPServer, "request_queue_size", 128): super().setUp()
        self.lookups = 0
        self.many = BoundedServer(("127.0.0.1",0),self.runtime,"relay",capacity=RELAY_CAPACITY,
            upstream_factory=lambda:http.client.HTTPConnection("127.0.0.1",self.upstream.server_port,timeout=30),source_verifier=self.verify)
        threading.Thread(target=self.many.serve_forever,kwargs={"poll_interval":.02},daemon=True).start()

    def tearDown(self):
        self.upstream.release.set(); self.many.shutdown(); self.many.server_close()
        super().tearDown()

    def verify(self, token):
        self.lookups += 1
        time.sleep(.1)
        return {"account":{"uuid":"personal-uuid"},"organization":{"uuid":self.runtime.acquire("personal").organization_uuid}}

    def burst(self, token, on_first=lambda:None):
        barrier = threading.Barrier(self.AGENTS)
        def agent(index):
            client = http.client.HTTPConnection("127.0.0.1",self.many.server_port,timeout=30)
            try:
                barrier.wait(10)
                client.request("POST","/relay/"+self.runtime.config["relayToken"]+"/personal/v1/messages",body=json.dumps({"model":"synthetic","messages":[]}).encode(),
                    headers={"Authorization":"Bearer "+token,"Content-Type":"application/json","x-claude-code-session-id":"agent-"+str(index)})
                response = client.getresponse()
                if response.status != 200: return response.status, response.read()
                data = response.read(len(b"data: first\n\n")); on_first()
                return 200, data + response.read()
            finally: client.close()
        with concurrent.futures.ThreadPoolExecutor(self.AGENTS) as pool: return list(pool.map(agent,range(self.AGENTS)))

    def test_one_hundred_simultaneous_streams_complete_and_controls_stay_responsive(self):
        streaming, lock, seen = threading.Event(), threading.Lock(), []
        self.upstream.hold = True
        def first():
            with lock:
                seen.append(1)
                if len(seen) == self.AGENTS: streaming.set()
        with concurrent.futures.ThreadPoolExecutor(1) as runner:
            pending = runner.submit(self.burst,self.runtime.acquire("personal").token,first)
            open_together = streaming.wait(4)
            started = time.monotonic(); code, state = self.control_request(); elapsed = time.monotonic()-started
            self.upstream.release.set()
            results = pending.result(30)
        self.assertEqual({r[0] for r in results},{200})
        self.assertTrue(all(r[1] == b"data: first\n\ndata: last\n\n" for r in results))
        self.assertTrue(open_together); self.assertEqual(state["inflight"],self.AGENTS)
        self.assertEqual(code,200); self.assertLess(elapsed,1.5)

    def test_agents_with_a_renewed_login_share_one_verification_instead_of_failing(self):
        results = self.burst("renewed-synthetic-token-value-long-enough")
        self.assertEqual({r[0] for r in results},{200})
        self.assertLessEqual(self.lookups,2)
