import concurrent.futures
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import unittest

from cap.auth import AuthBroker, AuthError, clean_environment
from cap.configuration import new_account


class AuthenticationTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="cap-auth-")
        self.root = Path(self.temporary.name)
        self.extra = {"CAP_FAKE_DIRECTORY": str(self.root)}
        outer = self
        class Capture(BaseHTTPRequestHandler):
            def log_message(self, *args): pass
            def do_POST(self):
                self.rfile.read(int(self.headers.get("Content-Length", "0")))
                ticket = self.path.split("/")[2]
                status, message = outer.broker.accept_bootstrap(ticket, self.headers.get("Authorization", ""), bool(self.headers.get("x-api-key")))
                body = json.dumps({"error": {"type": "authentication_error" if status == 401 else "invalid_request_error", "message": message}}).encode()
                self.send_response(status); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Capture)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True); self.thread.start()
        self.account = new_account("personal", "Personal", self.root / "profile")
        self.broker = AuthBroker(self.root / "state", [sys.executable, str(Path(__file__).with_name("fake_claude.py"))],
                                 lambda: f"http://127.0.0.1:{self.server.server_port}",
                                 lambda a: {"accountUuid": "verified-account", "organizationUuid": "verified-org"},
                                 verifier=lambda token: {"account": {"uuid": "verified-account", "email_address": "person@example.test"}, "organization": {"uuid": "verified-org", "name": "Research"}},
                                 extra_environment=self.extra, sync_timeout=3)

    def tearDown(self):
        self.server.shutdown(); self.server.server_close(); self.thread.join(); self.temporary.cleanup()

    def commands(self):
        path = self.root / "commands.jsonl"
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []

    def test_delegation_uses_private_file_not_secret_process_arguments(self):
        session = self.broker.acquire(self.account)
        self.assertEqual(session.account_uuid, "verified-account")
        self.assertNotIn(session.token, repr(session))
        arguments = self.commands()[-1]
        self.assertNotIn(session.token, json.dumps(arguments))
        self.assertNotIn("/bootstrap/", json.dumps(arguments))
        self.assertEqual(int((self.root / "settings-mode").read_text()), 0o600)
        self.assertEqual(list((self.root / "state/auth-setup").glob("login-*.json")), [])
        self.assertEqual(self.broker.tickets, {})

    def test_many_concurrent_requests_share_one_login_sync(self):
        with concurrent.futures.ThreadPoolExecutor(max_workers=12) as executor:
            sessions = list(executor.map(lambda _: self.broker.acquire(self.account), range(40)))
        self.assertEqual(len(self.commands()), 2)  # one status and one handoff
        self.assertTrue(all(s == sessions[0] for s in sessions))

    def test_missing_login_is_not_retried_fifty_times(self):
        self.extra["CAP_FAKE_MODE"] = "no-login"
        for _ in range(50):
            with self.assertRaises(AuthError): self.broker.acquire(self.account)
        self.assertEqual(len(self.commands()), 1)

    def test_api_key_login_is_not_used_for_subscription_routing(self):
        self.extra["CAP_FAKE_MODE"] = "api-key"
        with self.assertRaises(AuthError): self.broker.acquire(self.account)
        self.assertEqual(len(self.commands()), 1)

    def test_identity_change_pauses_and_does_not_leak_identity_in_error(self):
        self.broker.verifier = lambda token: {"account": {"uuid": "another-account"}}
        with self.assertRaises(AuthError) as caught: self.broker.acquire(self.account)
        self.assertEqual(caught.exception.code, "identity-mismatch")
        self.assertNotIn("another-account", str(caught.exception))
        with self.assertRaises(AuthError): self.broker.acquire(self.account)
        self.assertEqual(len(self.commands()), 2)
        self.broker.verifier = lambda token: {"account": {"uuid": "verified-account"}}
        with self.assertRaises(AuthError) as missing_org: self.broker.acquire(self.account, force=True)
        self.assertEqual(missing_org.exception.code, "identity-mismatch")

    def test_explicit_retry_and_refresh_challenge_are_bounded(self):
        old = self.broker.acquire(self.account)
        self.broker.invalidate(self.account["id"])
        self.extra["CAP_FAKE_NEW_TOKEN"] = "synthetic-only-oauth-token-0000002"
        fresh = self.broker.acquire(self.account, force=True, refresh=True)
        self.assertNotEqual(old.token, fresh.token)
        self.assertEqual(len(self.commands()), 4)

    def test_timeout_cleans_up_the_official_cli_process_group(self):
        self.extra["CAP_FAKE_MODE"] = "timeout"
        self.broker.sync_timeout = 0.3
        with self.assertRaises(AuthError): self.broker.acquire(self.account)
        pid = int((self.root / "child-pid").read_text())
        with self.assertRaises(ProcessLookupError): os.kill(pid, 0)
        for _ in range(4):
            with self.assertRaises(AuthError): self.broker.acquire(self.account)
        self.assertEqual(len(self.commands()), 2)

    def test_unknown_or_replayed_bootstrap_ticket_is_rejected(self):
        self.assertEqual(self.broker.accept_bootstrap("unknown", "Bearer synthetic-token-000000000")[0], 404)
        self.broker.acquire(self.account)
        self.assertEqual(self.broker.tickets, {})

    def test_environment_does_not_reuse_other_provider_credentials(self):
        from unittest.mock import patch
        with patch.dict(os.environ, {"ANTHROPIC_API_KEY": "test-only", "CLAUDE_CODE_USE_VERTEX": "1"}):
            environment = clean_environment(self.account)
        self.assertNotIn("ANTHROPIC_API_KEY", environment)
        self.assertNotIn("CLAUDE_CODE_USE_VERTEX", environment)
        self.assertEqual(environment["CLAUDE_CONFIG_DIR"], self.account["configDir"])

    def test_temporary_identity_lookup_retries_without_relaunching_cli(self):
        now = [1000]
        self.broker.clock = lambda: now[0]
        original = self.broker.verifier
        self.broker.verifier = lambda token: (_ for _ in ()).throw(OSError("synthetic network failure"))
        with self.assertRaises(AuthError) as caught: self.broker.acquire(self.account)
        self.assertEqual(caught.exception.code,"profile-unavailable")
        self.assertEqual(len(self.commands()),2)
        for _ in range(20):
            with self.assertRaises(AuthError): self.broker.acquire(self.account)
        self.assertEqual(len(self.commands()),2)
        now[0] += 61
        self.broker.verifier = original
        self.assertEqual(self.broker.acquire(self.account).account_uuid,"verified-account")
        self.assertEqual(len(self.commands()),2)
        self.assertEqual(self.broker.verification_pending,{})
