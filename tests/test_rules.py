import copy
import random
import unittest

from cap.rules import RuleState, decide, observe, apply_decision, principal_key
from tests.support import config_with_accounts, snapshot, all_snapshots, window


class RoutingTests(unittest.TestCase):
    def setUp(self):
        self.config = config_with_accounts()
        self.snapshots = all_snapshots(self.config)
        self.state = RuleState("personal", 0)
        self.now = 1000

    def decision(self):
        observe(self.config, self.snapshots, self.state, self.now)
        return decide(self.config, self.snapshots, self.state, self.now)

    def test_preferred_threshold_fails_over_and_returns_after_reset(self):
        self.snapshots["personal"] = snapshot(90)
        first = self.decision(); self.assertEqual(first.account_id, "work")
        apply_decision(self.state, first, self.now)
        self.snapshots["personal"] = snapshot(88, now=1001)
        self.now = 1001
        self.assertEqual(self.decision().account_id, "work")
        self.now = 2001
        self.snapshots = {a["id"]: snapshot(now=2001, reset=4000) for a in self.config["accounts"]}
        self.assertEqual(self.decision().account_id, "personal")

    def test_repeated_breached_periods_roll_the_reset_deadline_forward(self):
        self.snapshots["personal"] = snapshot(90)
        apply_decision(self.state, self.decision(), self.now)
        self.now = 2001
        self.snapshots = all_snapshots(self.config, now=2001)
        self.snapshots["personal"] = snapshot(91, now=2001, reset=4000)
        self.decision()
        self.snapshots["personal"] = snapshot(89, now=2002, reset=4000)
        self.now = 2002
        self.assertNotEqual(self.decision().account_id, "personal")

    def test_cooldown_prevents_early_return_but_not_emergency_failover(self):
        self.state = RuleState("work", 990)
        self.assertEqual(self.decision().account_id, "work")
        self.snapshots["work"]["authStatus"] = "needs-login"
        self.assertEqual(self.decision().account_id, "personal")

    def test_manual_pin_overrides_local_threshold_not_expired_auth(self):
        self.config.update(mode="manual", activeAccount="work")
        self.snapshots["work"] = snapshot(99)
        self.assertFalse(self.decision().blocked)
        self.assertEqual(self.decision().account_id, "work")
        self.snapshots["work"]["authStatus"] = "needs-login"
        self.assertTrue(self.decision().blocked)
        self.assertEqual(self.decision().reason, "manual-login-required")

    def test_all_at_limit_and_all_invalid_are_distinct(self):
        for a in self.config["accounts"]: self.snapshots[a["id"]] = snapshot(90)
        self.assertEqual(self.decision().reason, "all-at-threshold")
        self.assertTrue(self.decision().blocked)
        self.snapshots = all_snapshots(self.config)
        self.state = RuleState("personal")
        for s in self.snapshots.values(): s["authStatus"] = "needs-login"
        self.assertEqual(self.decision().reason, "no-valid-login")

    def test_query_outage_does_not_force_a_switch(self):
        self.snapshots["personal"] = snapshot(now=0)
        self.snapshots["personal"]["usageError"] = "query-rate-limited"
        self.assertEqual(self.decision().account_id, "personal")
        self.assertFalse(self.decision().blocked)
        self.config["unknownUsagePolicy"] = "pause"
        self.assertNotEqual(self.decision().account_id, "personal")

    def test_new_header_for_one_window_does_not_refresh_old_other_window(self):
        self.snapshots["work"]["usage"]["seven_day"]["observedAt"] = 0
        self.snapshots["personal"] = snapshot(90)
        self.assertEqual(self.decision().account_id, "research")

    def test_duplicate_principals_do_not_create_spare_quota(self):
        self.snapshots["personal"] = snapshot(90, principal="same-principal")
        self.snapshots["work"] = snapshot(0, principal="same-principal")
        self.config["accounts"][1]["thresholdFiveHour"] = 95
        self.assertEqual(self.decision().account_id, "research")

    def test_auth_failed_alias_can_use_valid_same_principal_login(self):
        self.snapshots["personal"] = snapshot(principal="same-principal")
        self.snapshots["work"] = snapshot(principal="same-principal")
        self.snapshots["personal"]["authStatus"] = "needs-login"
        self.assertEqual(self.decision().account_id, "work")

    def test_provider_throttle_applies_to_duplicate_principal(self):
        for key in ("personal", "work"): self.snapshots[key]["principal"] = "same-principal"
        self.state.provider_pauses["principal:same-principal"] = 1100
        self.assertEqual(self.decision().account_id, "research")

    def test_priority_ties_and_least_pressure_are_deterministic(self):
        self.snapshots["personal"] = snapshot(90)
        for a in self.config["accounts"]: a["priority"] = 1
        self.assertEqual(self.decision().account_id, "research")
        self.config["fallbackPolicy"] = "most-headroom"
        self.snapshots["work"] = snapshot(1, 1)
        self.assertEqual(self.decision().account_id, "work")

    def test_empty_and_disabled_accounts_are_handled(self):
        self.assertEqual(decide(config_with_accounts(0), {}, RuleState(), 1000).reason, "no-enabled-accounts")
        for a in self.config["accounts"]: a["enabled"] = False
        self.assertTrue(self.decision().blocked)

    def test_explicit_threshold_increase_relaxes_a_soft_block(self):
        self.snapshots["personal"] = snapshot(92)
        apply_decision(self.state, self.decision(), self.now)
        self.config["thresholdFiveHour"] = 95
        self.now = 1050
        self.snapshots["personal"] = snapshot(92, now=1050)
        self.snapshots["work"] = snapshot(now=1050)
        self.assertEqual(self.decision().account_id, "personal")

    def test_unknown_reset_uses_hysteresis(self):
        self.snapshots["personal"] = snapshot(90, reset=None)
        apply_decision(self.state, self.decision(), self.now)
        self.now = 1100
        self.snapshots["personal"] = snapshot(89, now=1100, reset=None)
        self.assertNotEqual(self.decision().account_id, "personal")
        self.snapshots["personal"] = snapshot(84, now=1101, reset=None)
        self.now = 1101
        self.assertEqual(self.decision().account_id, "personal")

    def recover(self):
        """Personal reaches its limit, then a reading after the reset proves it is available again."""
        self.snapshots["personal"] = snapshot(90)
        apply_decision(self.state, self.decision(), self.now)
        self.assertEqual(self.state.active_account, "work")
        self.now = 2001
        self.snapshots = {a["id"]: snapshot(now=self.now, reset=9000) for a in self.config["accounts"]}
        self.snapshots["personal"] = snapshot(0, now=self.now, reset=None)
        apply_decision(self.state, self.decision(), self.now)
        self.assertEqual(self.state.active_account, "personal")

    def test_recovered_idle_account_is_kept_when_its_reading_goes_stale(self):
        self.recover()
        for self.now in range(2010, 6000, 10):
            for name in ("work", "research"): self.snapshots[name] = snapshot(now=self.now, reset=9000)
            decision = self.decision()
            self.assertEqual((decision.account_id, decision.blocked), ("personal", False), self.now)

    def test_unproven_reset_stays_blocked_even_after_its_deadline(self):
        self.snapshots["personal"] = snapshot(90)
        apply_decision(self.state, self.decision(), self.now)
        for self.now in (1500, 2001, 3000):
            for name in ("work", "research"): self.snapshots[name] = snapshot(now=self.now, reset=9000)
            self.assertEqual(self.decision().account_id, "work")
        self.assertIn("five_hour", self.state.blocks["profile:personal"])

    def test_new_breach_after_an_early_reset_waits_for_the_new_deadline(self):
        self.snapshots["personal"] = snapshot(90, reset=2000); self.decision()
        self.now = 1100; self.snapshots["personal"] = snapshot(0, now=1100, reset=2000); self.decision()
        self.assertEqual(self.state.blocks["profile:personal"], {})
        self.now = 1200; self.snapshots["personal"] = snapshot(95, now=1200, reset=6000); self.decision()
        self.assertEqual(self.state.blocks["profile:personal"]["five_hour"]["until"], 6000)

    def test_recent_reading_is_enough_when_the_alternative_is_refusing(self):
        self.snapshots["personal"] = snapshot(95, now=2000, reset=9000); self.now = 2000
        for name in ("work", "research"): self.snapshots[name] = snapshot(20, now=1400, reset=9000)
        self.assertEqual((self.decision().account_id, self.decision().blocked), ("work", False))
        self.snapshots["research"] = snapshot(20, now=2000, reset=9000)
        self.assertEqual(self.decision().account_id, "research")  # A fresh reading still comes first.

    def test_old_full_missing_or_paused_readings_are_not_spare_quota(self):
        for label, change in (("old", lambda s: s.update(snapshot(20, now=100, reset=9000))), ("full", lambda s: s.update(snapshot(92, now=1400, reset=9000))),
                              ("missing", lambda s: s["usage"].pop("seven_day")), ("login", lambda s: s.update(authStatus="login-required"))):
            with self.subTest(label):
                self.setUp(); self.now = 2000; self.snapshots["personal"] = snapshot(95, now=2000, reset=9000)
                for name in ("work", "research"): self.snapshots[name] = snapshot(20, now=1400, reset=9000); change(self.snapshots[name])
                self.assertTrue(self.decision().blocked)
        self.setUp(); self.now = 2000; self.config["unknownUsagePolicy"] = "pause"
        self.snapshots["personal"] = snapshot(95, now=2000, reset=9000)
        self.assertTrue(self.decision().blocked)

    def test_seeded_many_account_failure_and_switch_simulation(self):
        # Every seed exercises 20 profiles with quota changes, stale windows, outages, and revocations.
        total = 0
        for seed in range(12):
            rng = random.Random(seed)
            config = config_with_accounts(20)
            state = RuleState("personal")
            now = 1000
            samples = all_snapshots(config, now)
            for _ in range(2000):
                now += rng.randint(1, 15)
                account = rng.choice(config["accounts"])
                account_id = account["id"]
                sample = samples[account_id]
                event = rng.randrange(6)
                if event == 0:
                    sample["authStatus"] = "needs-login"
                elif event == 1:
                    sample.update(snapshot(rng.randrange(101), rng.randrange(101), now=now, reset=now+300))
                elif event == 2:
                    sample["usageError"] = "query-rate-limited"
                elif event == 3:
                    sample["usage"]["five_hour"] = window(rng.randrange(101), now, now+300)
                elif event == 4:
                    state.provider_pauses[principal_key(account_id, sample)] = now + 45
                else:
                    sample["authStatus"] = "ready"
                observe(config, samples, state, now)
                decision = decide(config, samples, state, now)
                if not decision.blocked:
                    self.assertIn(decision.account_id, samples)
                    self.assertEqual(samples[decision.account_id]["authStatus"], "ready")
                    self.assertTrue(next(a for a in config["accounts"] if a["id"] == decision.account_id)["enabled"])
                    self.assertLessEqual(state.provider_pauses.get(principal_key(decision.account_id, samples[decision.account_id]), 0), now)
                    apply_decision(state, decision, now)
                total += 1
        self.assertEqual(total, 24000)
