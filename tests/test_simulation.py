"""Run the real Runtime against accounts whose true usage is known, and judge every switch by it."""
from pathlib import Path
import random
import tempfile
import unittest

from cap.auth import AuthSession
from cap.runtime import Runtime
from cap.storage import atomic_json
from tests.support import config_with_accounts

THRESHOLD = 98


class SyntheticProvider:
    """Five-hour quotas that reset on time; five usage lookups per window, then refused for five minutes.

    Claude Code spends three of the five, so even the fastest interval has to adapt.
    """
    def __init__(self, names, rng):
        self.now, self.rng = 1_000_000.0, rng
        self.weekly_reset = self.now + 4 * 86400
        self.lookups = self.refusals = 0
        self.accounts = {name: {"used": 0.0, "reset": None, "window": 0.0, "asked": 0, "refused": 0.0} for name in names}

    def advance(self, seconds):
        self.now += seconds
        for account in self.accounts.values():
            if account["reset"] and self.now >= account["reset"]: account.update(used=0.0, reset=None)

    def available(self, name): return self.accounts[name]["used"] < THRESHOLD

    def lookup(self, token):
        account = self.accounts[token.removeprefix("synthetic-")]
        self.lookups += 1
        if self.now - account["window"] > 330: account.update(window=self.now, asked=0)
        account["asked"] += 1
        if account["asked"] > 2 and self.now >= account["refused"]: account["refused"] = self.now + 300
        if self.now < account["refused"]:
            self.refusals += 1
            return 429, {"Retry-After": str(int(account["refused"] - self.now))}, None
        window = {"utilization": account["used"], "resets_at": account["reset"]} if account["reset"] else None
        return 200, {}, {"five_hour": window, "seven_day": {"utilization": 20, "resets_at": self.weekly_reset}}

    def request(self, name):
        account = self.accounts[name]
        if not account["reset"]: account["reset"] = (self.now // 600 + 30) * 600
        account["used"] = min(100, account["used"] + self.rng.uniform(.05, .3))
        prefix = "anthropic-ratelimit-unified-"
        return {prefix+"5h-utilization": str(account["used"] / 100), prefix+"5h-reset": str(account["reset"]),
                prefix+"7d-utilization": "0.2", prefix+"7d-reset": str(self.weekly_reset)}


class SwitchingSimulationTests(unittest.TestCase):
    def simulate(self, seed, hours):
        rng = random.Random(seed)
        temporary = tempfile.TemporaryDirectory(); self.addCleanup(temporary.cleanup)
        root = Path(temporary.name); directory = root / "state"; directory.mkdir()
        config = config_with_accounts(3, root / "profiles")
        config.update(routingEnabled=True, returnPolicy="priority", pollSeconds=120, thresholdFiveHour=THRESHOLD, thresholdSevenDay=100)
        for account in config["accounts"]: account["routeSessions"] = True
        atomic_json(directory / "config.json", config)
        order = [account["id"] for account in config["accounts"]]
        provider = SyntheticProvider(order, rng)

        class Broker:
            def __init__(self, *args, **kwargs): pass
            def acquire(self, account, **kwargs): return AuthSession("synthetic-" + account["id"], 9e12, account["configDir"], account["id"] + "-uuid", "example-org")
            def invalidate(self, *args, **kwargs): pass

        def start_service(): return Runtime(directory, "fake-claude", user_home=root, clock=lambda: provider.now, usage_fetcher=provider.lookup, broker_factory=Broker)
        runtime = start_service()
        needless, refused, exhausted, returned, login_at = [], [], 0, 0, {}
        try:
            # Staggered lookups, as in real use: accounts must not all go stale at the same moment.
            for name in order: runtime.query(name); provider.advance(110)
            active, busy, until, start = runtime.public_state()["activeAccount"], False, provider.now, provider.now
            restart = start + 3600 * rng.uniform(1, 3)
            while provider.now < start + hours * 3600:
                provider.advance(10)
                if provider.now >= restart:
                    runtime.close(restore=False); runtime = start_service()
                    login_at = {name: provider.now + rng.choice((0, 10, 20)) for name in order}
                    restart = provider.now + 3600 * rng.uniform(1, 3)
                if provider.now >= until: busy, until = not busy, provider.now + rng.uniform(600, 4200)
                for name in order:
                    if provider.now < login_at.get(name, 0): continue
                    if runtime.snapshots[name]["nextFetchAt"] <= provider.now: runtime.query(name)
                    elif runtime.snapshots[name]["authStatus"] == "unknown": runtime.acquire(name)
                with runtime.lock: runtime._decide_locked()
                if busy:
                    try: name = runtime.select()[0]["id"]
                    except ValueError as error:
                        if any(provider.available(item) for item in order): refused.append((int(provider.now - start), str(error)))
                    else: runtime.ingest_headers(name, provider.request(name))
                chosen = runtime.rule_state.active_account
                if chosen != active:
                    if order.index(chosen) < order.index(active): returned += 1
                    elif provider.available(active): needless.append((int(provider.now - start), active, chosen))
                    else: exhausted += 1
                    active = chosen
        finally: runtime.close()
        return needless, refused, provider.refusals / provider.lookups, exhausted, returned

    def test_an_account_with_quota_left_is_never_abandoned(self):
        exhausted = returned = 0
        for seed in range(3):
            with self.subTest(seed=seed):
                needless, refused, limited, used_up, back = self.simulate(seed, hours=16)
                self.assertEqual(needless, [])
                self.assertEqual(refused, [])  # Never turn a request away while an account has quota.
                self.assertLess(limited, .02)  # Lookups must settle below the provider's limit.
                exhausted += used_up; returned += back
        # The run must actually contain the interesting events, or an empty list proves nothing.
        self.assertGreater(exhausted, 2); self.assertGreater(returned, 2)


if __name__ == "__main__": unittest.main()
