import concurrent.futures
import copy
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

from cap.auth import AuthError, AuthSession
from cap.config_store import RevisionConflict
from cap.configuration import ConfigurationError
from cap.runtime import JobPool, Runtime
from cap.storage import atomic_json, read_json
from tests.support import all_snapshots, config_with_accounts, snapshot


class FakeBroker:
    def __init__(self, directory, command, relay, metadata, clock):
        self.directory = Path(directory) / "auth-setup"
        self.directory.mkdir()
        self.sessions, self.failures = {}, set()

    def acquire(self, account, **kwargs):
        if account["id"] in self.failures: raise AuthError("login-required", "Sign in required.")
        return self.sessions.setdefault(account["id"], AuthSession("synthetic-token-" + account["id"] * 4, 999999,
            account["configDir"] or "default", account["id"] + "-uuid", "example-org"))

    def invalidate(self, account_id, pause=False): pass


class RuntimeFixture(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.directory = self.root / "state"
        self.directory.mkdir()
        self.config = config_with_accounts(3, self.root / "profiles")
        for account in self.config["accounts"]: account["routeSessions"] = True
        atomic_json(self.directory / "config.json", self.config)
        self.now = 1000
        self.runtime = Runtime(self.directory, "fake-claude", user_home=self.root, clock=lambda:self.now,
            usage_fetcher=lambda token:(200, {}, {"five_hour":{"utilization":20,"resets_at":2000},"seven_day":{"utilization":20,"resets_at":9000}}), broker_factory=FakeBroker)
        self.runtime.configure_ports(54320, 54321)
        for account in self.config["accounts"]: self.runtime.query(account["id"])

    def tearDown(self):
        self.runtime.close()
        self.temporary.cleanup()

    def action(self, action, **kwargs):
        return self.runtime.action({"action":action,"ifRevision":self.runtime.config["revision"],**kwargs})

    def activate(self): self.action("activate")


class RuntimeTests(RuntimeFixture):
    def test_start_empty_has_no_implicit_login_or_routing(self):
        other = Runtime(self.root / "empty", "fake", user_home=self.root, broker_factory=FakeBroker)
        try:
            self.assertEqual(other.public_state()["accounts"], [])
            self.assertTrue(other.public_state()["routingBlocked"])
        finally: other.close()

    def test_activation_and_removal_restore_settings_and_preserve_transcripts(self):
        profile = Path(self.config["accounts"][0]["configDir"])
        profile.mkdir(parents=True)
        conversation = profile / "conversation.jsonl"; conversation.write_text("keep this history")
        self.activate()
        self.assertIn("/personal", read_json(profile/"settings.json")["env"]["ANTHROPIC_BASE_URL"])
        self.action("remove-account", accountId="personal")
        self.assertNotIn("ANTHROPIC_BASE_URL", read_json(profile/"settings.json").get("env",{}))
        self.assertEqual(conversation.read_text(), "keep this history")
        self.assertEqual(self.runtime.config["preferredAccount"], "work")

    def test_deleting_last_and_disabling_every_account_are_valid(self):
        for name in ("personal","work","research"): self.action("remove-account", accountId=name)
        state = self.runtime.public_state()
        self.assertEqual(state["accounts"], [])
        self.assertFalse(state["routingEnabled"])
        self.assertTrue(state["routingBlocked"])

    def test_stale_config_never_partially_changes_routes(self):
        self.activate()
        before = self.runtime.config["revision"]
        self.action("use", accountId="work")
        with self.assertRaises(RevisionConflict):
            self.runtime.action({"action":"deactivate","ifRevision":before})
        self.assertTrue(self.runtime.config["routingEnabled"])

    def test_invalid_whole_config_never_partially_changes_routes(self):
        self.activate()
        accounts = copy.deepcopy(self.runtime.config["accounts"])
        accounts[1]["configDir"] = accounts[0]["configDir"]
        with self.assertRaises(ConfigurationError): self.action("update-config", settings={"accounts":accounts})
        self.assertNotEqual(self.runtime.config["accounts"][0]["configDir"], self.runtime.config["accounts"][1]["configDir"])

    def test_config_disk_failure_rolls_settings_routes_back(self):
        from cap.storage import atomic_json as original
        def fail_config(path, value):
            if Path(path) == self.directory/"config.json": raise OSError("synthetic disk failure")
            original(path,value)
        with patch("cap.config_store.atomic_json", side_effect=fail_config), self.assertRaises(OSError): self.activate()
        self.assertFalse(self.runtime.config["routingEnabled"])
        for account in self.config["accounts"]:
            self.assertNotIn("ANTHROPIC_BASE_URL", read_json(Path(account["configDir"])/"settings.json",{}).get("env",{}))

    def test_verified_identity_change_requires_explicit_acceptance(self):
        self.runtime.broker.sessions["personal"] = AuthSession("new-synthetic-token-value",999999,self.config["accounts"][0]["configDir"],"different-uuid","example-org")
        with self.assertRaises(AuthError): self.runtime.acquire("personal", force=True)
        self.assertEqual(self.runtime.snapshots["personal"]["authStatus"], "identity-changed")
        with self.assertRaises(ValueError): self.runtime.action({"action":"accept-identity","accountId":"personal","expectedPrincipal":"stale"})
        pending = self.runtime.snapshots["personal"]["pendingPrincipal"]
        # The reviewed binding is exact; another identity change still cannot pass.
        with self.runtime.lock: self.runtime.bindings["personal"] = pending
        self.assertEqual(self.runtime.acquire("personal", force=True).account_uuid, "different-uuid")

    def test_query_rate_limit_keeps_active_account_and_honors_retry_after(self):
        self.activate()
        self.now += 200
        self.runtime.usage_fetcher = lambda token:(429,{"Retry-After":"600"},None)
        self.runtime.query("personal")
        self.assertEqual(self.runtime.public_state()["activeAccount"], "personal")
        self.assertEqual(self.runtime.snapshots["personal"]["queryStatus"], "query-cooldown")
        self.assertEqual(self.runtime.snapshots["personal"]["nextFetchAt"], self.now+600)
        self.runtime.usage_fetcher = lambda token:(_ for _ in ()).throw(AssertionError("must not query"))
        self.runtime.query("personal",force_auth=True)
        self.runtime.query("personal")

    def test_rate_limited_lookups_settle_at_a_slower_interval(self):
        self.assertEqual(self.runtime.config["pollSeconds"], 120)
        for expected in (240, 300, 300):
            self.now = self.runtime.snapshots["personal"]["nextFetchAt"]
            self.runtime.usage_fetcher = lambda token: (429, {"Retry-After": "300"}, None)
            self.runtime.query("personal"); self.assertEqual(self.runtime.snapshots["personal"]["nextFetchAt"], self.now + 300)
            self.now += 300; self.runtime.usage_fetcher = lambda token: (200, {}, {"five_hour": None, "seven_day": None})
            self.runtime.query("personal"); self.assertEqual(self.runtime.snapshots["personal"]["nextFetchAt"], self.now + expected)

    def restart(self):
        self.activate(); self.runtime.close(restore=False)
        (self.directory / "auth-setup").rmdir()
        self.runtime = Runtime(self.directory, "fake-claude", user_home=self.root, clock=lambda: self.now,
            usage_fetcher=self.runtime.usage_fetcher, broker_factory=FakeBroker)

    def test_restart_keeps_the_selected_account_until_its_login_is_confirmed(self):
        self.restart()
        self.assertEqual(self.runtime.select()[0]["id"], "personal")  # Nobody is confirmed yet; the request waits for this login.
        self.runtime.acquire("work"); self.now += 5
        self.assertEqual(self.runtime.public_state()["lastDecision"], "login-syncing")
        self.assertEqual(self.runtime.select()[0]["id"], "personal")
        self.runtime.acquire("personal")
        self.assertEqual(self.runtime.public_state()["lastDecision"], "keep-current")

    def test_restart_moves_on_when_the_selected_login_fails_or_hangs(self):
        for hang in (False, True):
            with self.subTest(hang=hang):
                if hang: self.tearDown(); self.setUp()
                self.restart(); self.runtime.acquire("work")
                if hang: self.now += 31
                else:
                    self.runtime.broker.failures.add("personal")
                    with self.assertRaises(AuthError): self.runtime.acquire("personal")
                self.assertEqual(self.runtime.select()[0]["id"], "work")

    def test_startup_restores_extra_routes_from_a_config_commit_interruption(self):
        self.activate()
        orphan={"id":"orphan","configDir":str(self.root/"orphan")}
        self.runtime.routes.apply([orphan], self.runtime.route_url)
        path=Path(orphan["configDir"])/"settings.json"
        self.assertIn("ANTHROPIC_BASE_URL",read_json(path)["env"])
        self.runtime.configure_ports(54320,54321)
        self.assertNotIn("ANTHROPIC_BASE_URL",read_json(path).get("env",{}))

    def test_late_usage_result_after_removal_is_discarded(self):
        self.now += 200
        entered, proceed = threading.Event(), threading.Event()
        def delayed(token):
            entered.set(); proceed.wait(5)
            return 200,{}, {"five_hour":{"utilization":99,"resets_at":2000},"seven_day":None}
        self.runtime.usage_fetcher = delayed
        worker = threading.Thread(target=lambda:self.runtime.query("personal")); worker.start()
        self.assertTrue(entered.wait(2))
        self.action("remove-account", accountId="personal")
        proceed.set(); worker.join(3)
        self.assertNotIn("personal", self.runtime.snapshots)

    def test_provider_throttle_and_revocation_fail_over_but_manual_pin_blocks(self):
        self.activate()
        self.runtime.reject("personal",429,{"Retry-After":"300"})
        self.assertEqual(self.runtime.select()[0]["id"], "work")
        self.action("use", accountId="personal")
        with self.assertRaises(ValueError): self.runtime.select()
        self.action("auto")
        self.runtime.reject("work",401,{})
        self.assertEqual(self.runtime.select()[0]["id"], "research")
        self.runtime.reject("research",401,{})
        with self.assertRaises(ValueError): self.runtime.select()

    def test_concurrent_manual_switches_keep_monotonic_revisions_and_capabilities_private(self):
        self.activate()
        def switch(index):
            while True:
                revision = self.runtime.settings.snapshot()["revision"]
                try: return self.runtime.action({"action":"use","accountId":("personal","work","research")[index%3],"ifRevision":revision})["revision"]
                except RevisionConflict: continue
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(switch, range(150)))
        self.assertEqual(len(set(results)),150)
        state = json.dumps(self.runtime.public_state())
        self.assertNotIn(self.runtime.config["controlToken"],state)
        self.assertNotIn(self.runtime.config["relayToken"],state)
        self.assertNotIn("synthetic-token",(self.directory/"runtime-state.json").read_text())

    def test_pool_capacity_and_duplicate_jobs_are_bounded(self):
        pool = JobPool(1,2); started, release = threading.Event(),threading.Event()
        try:
            self.assertTrue(pool.submit("a",lambda:(started.set(),release.wait(3))))
            self.assertTrue(started.wait(1))
            self.assertFalse(pool.submit("a",lambda:None))
            self.assertTrue(pool.submit("b",lambda:None))
            self.assertFalse(pool.submit("c",lambda:None))
        finally: release.set(); pool.close()

    def test_wakeup_overlap_is_suppressed_and_prompt_is_a_literal_argument(self):
        accounts=copy.deepcopy(self.runtime.config["accounts"])
        accounts[0]["wakeup"].update(skipActiveWindow=False,prompt="--dangerously-skip-permissions")
        self.action("update-config",settings={"accounts":accounts})
        entered,release=threading.Event(),threading.Event()
        process=Mock();process.poll.return_value=0
        process.wait.side_effect=lambda timeout:(entered.set(),release.wait(3),0)[-1]
        with patch("cap.runtime.subprocess.Popen",return_value=process) as launch:
            self.assertTrue(self.runtime.queue_wakeup("personal","synthetic-slot"))
            self.assertTrue(entered.wait(2))
            self.assertFalse(self.runtime.queue_wakeup("personal"))
            self.assertFalse(self.runtime.queue_wakeup("personal","synthetic-slot"))
            command=launch.call_args.args[0]
            self.assertEqual(command[-2:],["--","--dangerously-skip-permissions"])
            self.assertIn("--model=haiku",command)
            release.set()
            self.runtime.wake_jobs.close()
        self.assertTrue(self.runtime.snapshots["personal"]["lastWakeup"]["success"])
        self.assertFalse(self.runtime.queue_wakeup("personal","synthetic-slot"))
        self.assertEqual(list(self.runtime.broker.directory.glob("wakeup-*.json")),[])
