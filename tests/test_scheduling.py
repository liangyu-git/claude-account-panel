import concurrent.futures
import datetime as dt
from pathlib import Path
import tempfile
import unittest

from cap.configuration import new_account
from cap.scheduling import due_slot, WakeupClaims


def timestamp(value): return dt.datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()


class SchedulingTests(unittest.TestCase):
    def account(self):
        a = new_account("profile", "Profile", "/private/tmp/fictional-profile")
        a["wakeup"].update(enabled=True, timeZone="America/New_York", times=["01:30"])
        return a

    def test_fall_back_repeated_hour_executes_once(self):
        a = self.account()
        first = timestamp("2025-11-02T05:30:00Z")
        second = timestamp("2025-11-02T06:30:00Z")
        slot = due_slot(a, first)
        self.assertIsNotNone(slot)
        self.assertEqual(slot, due_slot(a, second))
        with tempfile.TemporaryDirectory() as d:
            claims = WakeupClaims(Path(d))
            self.assertTrue(claims.claim(a["id"], slot, first))
            self.assertFalse(claims.claim(a["id"], slot, second))

    def test_spring_forward_nonexistent_time_is_skipped(self):
        a = self.account(); a["wakeup"]["times"] = ["02:30"]
        start = timestamp("2025-03-09T06:00:00Z")
        self.assertTrue(all(due_slot(a, start+i*60) is None for i in range(120)))

    def test_per_account_different_time_zones(self):
        moment = timestamp("2026-01-01T21:00:00Z")
        a = self.account(); a["wakeup"].update(timeZone="Asia/Taipei", times=["05:00"])
        b = self.account(); b["wakeup"].update(timeZone="America/Los_Angeles", times=["13:00"])
        self.assertTrue(due_slot(a, moment).startswith("2026-01-02 05:00"))
        self.assertTrue(due_slot(b, moment).startswith("2026-01-01 13:00"))

    def test_no_catchup_burst_on_late_start(self):
        a = self.account()
        self.assertIsNone(due_slot(a, timestamp("2025-11-02T08:00:00Z")))
        a["enabled"] = False
        self.assertIsNone(due_slot(a, timestamp("2025-11-02T05:30:00Z")))

    def test_restart_and_concurrent_workers_do_not_duplicate_slot(self):
        with tempfile.TemporaryDirectory() as d:
            directory = Path(d)
            def claim(_): return WakeupClaims(directory).claim("profile", "2026-01-01 05:00 UTC", 1000)
            with concurrent.futures.ThreadPoolExecutor(max_workers=12) as executor:
                result = list(executor.map(claim, range(50)))
            self.assertEqual(sum(result), 1)
            self.assertFalse(WakeupClaims(directory).claim("profile", "2026-01-01 05:00 UTC", 1100))

    def test_clock_rollback_within_retention_does_not_repeat(self):
        with tempfile.TemporaryDirectory() as d:
            claims = WakeupClaims(Path(d))
            self.assertTrue(claims.claim("profile", "2026-01-02 05:00 UTC", 2000))
            self.assertTrue(claims.claim("profile", "2026-01-02 05:01 UTC", 2060))
            self.assertFalse(claims.claim("profile", "2026-01-02 05:00 UTC", 1999))
