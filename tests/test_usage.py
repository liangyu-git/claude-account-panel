import unittest
from email.message import Message

from cap.usage import normalize_usage, header_observations, merge_observations, query_backoff, retry_after_seconds, window_state
from tests.support import config_with_accounts, window


class UsageTests(unittest.TestCase):
    def test_fieldless_error_is_not_zero_capacity(self):
        for value in ({}, {"error": "error"}, {"five_hour": {"utilization": True}}, {"five_hour": {"utilization": float("nan")}}, {"five_hour": {"utilization": -1}}):
            with self.subTest(value=value), self.assertRaises(ValueError): normalize_usage(value, 1000)

    def test_missing_window_remains_missing(self):
        result = normalize_usage({"five_hour": None}, 1000)
        self.assertTrue(result["five_hour"]["notStarted"])
        self.assertNotIn("seven_day", result)

    def test_fraction_headers_and_percent_json_have_different_units(self):
        headers = {"anthropic-ratelimit-unified-5h-utilization": "0.9", "anthropic-ratelimit-unified-5h-reset": "2000"}
        self.assertEqual(header_observations(headers, 1000)["five_hour"]["usedPercentage"], 90)
        self.assertEqual(normalize_usage({"five_hour": {"utilization": 0.9}}, 1000)["five_hour"]["usedPercentage"], 0.9)

    def test_out_of_order_fetch_does_not_erase_newer_header_data(self):
        result = merge_observations({"five_hour": window(89, 1100)}, {"five_hour": window(20, 1000)})
        self.assertEqual(result["five_hour"]["usedPercentage"], 89)

    def test_retry_after_dates_and_long_delays_are_honored(self):
        self.assertEqual(retry_after_seconds("Thu, 01 Jan 1970 02:16:40 GMT", 1000), 7200)
        self.assertGreaterEqual(query_backoff({"Retry-After": "7200"}, 1, 60, 1000), 7200)
        self.assertGreater(query_backoff({}, 5, 60, 1000), query_backoff({}, 1, 60, 1000))
        for invalid in ("NaN", "inf", "-1", "nonsense"):
            self.assertIsNone(retry_after_seconds(invalid, 1000))

    def test_freshness_is_per_window_not_the_last_any_header(self):
        config = config_with_accounts()
        self.assertEqual(window_state(window(10, now=100), config, 1000), "stale")
        self.assertEqual(window_state(window(10, now=1000, reset=999), config, 1000), "reset-due")
        self.assertEqual(window_state(window(10, now=1100), config, 1000), "stale")
