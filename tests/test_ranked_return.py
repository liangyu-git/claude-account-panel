import copy
import random
import unittest

from cap.configuration import ConfigurationError, validate_config
from cap.config_store import RevisionConflict
from cap.rules import RuleState, decide, observe, apply_decision
from tests.support import config_with_accounts, all_snapshots, snapshot
from tests.test_runtime import RuntimeFixture


class RankedReturnTests(unittest.TestCase):
    def setUp(self):
        self.config = config_with_accounts()
        self.config.update(returnPolicy="priority", switchCooldownSeconds=30)
        self.state = RuleState("research", 0)
        self.samples = all_snapshots(self.config)
        self.now = 1000
    def choose(self):
        observe(self.config,self.samples,self.state,self.now)
        return decide(self.config,self.samples,self.state,self.now)
    def test_three_two_one_recovery_requires_fresh_observations(self):
        self.samples["personal"] = snapshot(99)
        self.samples["work"] = snapshot(20,100)
        observe(self.config,self.samples,self.state,1000)
        self.state.blocks["profile:work"]["seven_day"]["until"] = 1700
        self.assertEqual(self.choose().account_id,"research")
        self.now=1701;self.samples["research"]=snapshot(now=1701,reset=4000)
        self.samples["personal"]=snapshot(99,now=1701,reset=2000)
        self.assertEqual(self.choose().account_id,"research")
        self.samples["work"]=snapshot(now=1701,reset=4000)
        second=self.choose();self.assertEqual(second.account_id,"work");apply_decision(self.state,second,self.now)
        self.now=2001;self.samples=all_snapshots(self.config,2001)
        self.assertEqual(self.choose().account_id,"personal")
    def test_early_voucher_reset_returns_before_the_unchanged_deadline(self):
        # A provider reset voucher zeroes usage but keeps advertising the original weekly deadline.
        for key in ("five_hour", "seven_day"):
            with self.subTest(window=key):
                self.setUp()
                deadline = self.samples["personal"]["usage"][key]["resetsAt"]
                self.samples["personal"]["usage"][key]["usedPercentage"] = 100
                self.assertEqual(self.choose().account_id, "work")
                apply_decision(self.state, self.choose(), self.now)
                self.now = 1100
                self.samples = all_snapshots(self.config, self.now)
                self.samples["personal"]["usage"][key].update(usedPercentage=0, resetsAt=deadline)
                self.assertLess(self.now, deadline)
                self.assertEqual(self.choose().account_id, "personal")
                # Spending the refreshed allowance in the same period blocks the account again.
                apply_decision(self.state, self.choose(), self.now)
                self.now = 1200
                self.samples = all_snapshots(self.config, self.now)
                self.samples["personal"]["usage"][key].update(usedPercentage=100, resetsAt=deadline)
                self.assertEqual(self.choose().account_id, "work")
    def test_early_reset_needs_a_newer_reading_beyond_the_margin(self):
        self.samples["personal"] = snapshot(20, 100)
        apply_decision(self.state, self.choose(), self.now)
        self.samples["personal"]["usage"]["seven_day"]["usedPercentage"] = 0
        self.assertEqual(self.choose().account_id, "work")  # Same timestamp, not newer proof.
        self.now = 1100
        self.samples = all_snapshots(self.config, self.now)
        self.samples["personal"] = snapshot(20, 88, now=self.now)
        self.samples["personal"]["usage"]["seven_day"]["resetsAt"] = 11000
        self.assertEqual(self.choose().account_id, "work")  # 90% threshold, 5-point margin.
    def test_rank_is_authoritative_not_the_legacy_favorite(self):
        self.config["preferredAccount"]="research"
        self.assertEqual(self.choose().account_id,"personal")
    def test_recovered_second_rank_preempts_healthy_third(self):
        self.samples["personal"] = snapshot(99)
        self.assertEqual(self.choose().account_id,"work")
    def test_cooldown_blocks_return_but_not_emergency_failover(self):
        self.state.switched_at=990
        self.assertEqual(self.choose().account_id,"research")
        self.samples["research"]["authStatus"]="login-required"
        self.assertEqual(self.choose().account_id,"personal")
    def test_paused_stale_disabled_and_invalid_higher_ranks_do_not_preempt(self):
        self.samples["personal"]["authStatus"]="login-required"
        self.samples["work"] = snapshot(now=0)
        self.assertEqual(self.choose().account_id,"research")
        self.samples["work"]=snapshot();self.state.provider_pauses["profile:work"]=1100
        self.assertEqual(self.choose().account_id,"research")
        self.state.provider_pauses.clear();self.config["accounts"][1]["enabled"]=False
        self.assertEqual(self.choose().account_id,"research")
    def test_manual_selection_remains_pinned(self):
        self.config.update(mode="manual",activeAccount="research")
        self.assertEqual(self.choose().account_id,"research")
    def test_conflicting_policy_settings_are_rejected(self):
        for field,value in [("returnPolicy","random"),("returnAfterReset",False),("fallbackPolicy","most-headroom")]:
            config=copy.deepcopy(self.config);config[field]=value
            with self.subTest(field=field),self.assertRaises(ConfigurationError):validate_config(config)
    def test_rapid_reorders_choose_the_first_eligible_rank(self):
        rng=random.Random(1907);config=config_with_accounts(20)
        config.update(returnPolicy="priority",switchCooldownSeconds=0)
        samples=all_snapshots(config);state=RuleState("personal")
        for _ in range(1000):
            rng.shuffle(config["accounts"])
            for index,row in enumerate(config["accounts"]):row["priority"]=index
            valid=[]
            for row in config["accounts"]:
                ready=rng.choice((True,True,False));samples[row["id"]]["authStatus"]="ready" if ready else "login-required"
                if ready:valid.append(row["id"])
            decision=decide(config,samples,state,1000)
            if valid:self.assertEqual(decision.account_id,valid[0]);apply_decision(state,decision,1000)
            else:self.assertTrue(decision.blocked)


class RankedOrderRuntimeTests(RuntimeFixture):
    def test_conflicted_reorder_and_stale_revision_do_not_partially_apply(self):
        before = copy.deepcopy(self.runtime.config)
        with self.assertRaises(ConfigurationError):
            self.action("update-config", settings={"returnPolicy":"priority", "fallbackPolicy":"most-headroom", "accountOrder":["research","work","personal"]})
        self.assertEqual(self.runtime.config, before)
        self.action("add-account", name="New", configDir=str(self.root / "new"))
        after = copy.deepcopy(self.runtime.config)
        with self.assertRaises(RevisionConflict):
            self.runtime.action({"action":"update-config", "ifRevision":before["revision"], "settings":{"returnPolicy":"priority", "accountOrder":["research","work","personal"]}})
        self.assertEqual(self.runtime.config, after)

    def test_reorder_saves_priorities_and_policy_together(self):
        state=self.action("update-config",settings={"returnPolicy":"priority","accountOrder":["research","work","personal"]})
        self.assertEqual(state["preferredAccount"],"research")
        self.assertEqual(state["lastDecision"],"switch-cooldown")
        self.now += 31
        state = self.runtime.public_state()
        self.assertEqual(state["activeAccount"],"research")
        self.assertEqual({a["id"]:a["priority"] for a in self.runtime.config["accounts"]},{"research":0,"work":1,"personal":2})
        self.assertNotIn("accountOrder",self.runtime.config)
    def test_malformed_order_is_atomic(self):
        before=copy.deepcopy(self.runtime.config)
        for order in [["personal","personal","work"],["personal"],["personal","work",{}],None]:
            with self.subTest(order=order),self.assertRaises(ValueError):self.action("update-config",settings={"thresholdFiveHour":98,"accountOrder":order})
            self.assertEqual(self.runtime.config,before)
    def test_reorder_does_not_change_a_manual_pin(self):
        self.action("use",accountId="work")
        state=self.action("update-config",settings={"returnPolicy":"priority","accountOrder":["research","personal","work"]})
        self.assertEqual(state["mode"],"manual");self.assertEqual(state["activeAccount"],"work")
    def test_new_account_is_appended_after_removal(self):
        self.action("update-config",settings={"returnPolicy":"priority"})
        self.action("remove-account",accountId="work")
        state=self.action("add-account",name="New",configDir=str(self.root/'new'))
        ordered=sorted(state['accounts'],key=lambda a:(a['priority'],a['id']))
        self.assertEqual(ordered[-1]['name'],'New')
