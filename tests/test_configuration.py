import copy
import math
from pathlib import Path
import unittest

from cap.configuration import ConfigurationError, default_config, validate_config
from tests.support import config_with_accounts


class ConfigurationTests(unittest.TestCase):
    def test_fresh_public_install_has_no_private_profiles(self):
        result, warnings = validate_config(default_config())
        self.assertEqual(result["accounts"], [])
        self.assertFalse(result["routingEnabled"])

    def test_zero_one_twenty_and_one_hundred_accounts(self):
        for count in (0, 1, 20, 100):
            with self.subTest(count=count):
                normalized, _ = validate_config(config_with_accounts(count))
                self.assertEqual(len(normalized["accounts"]), count)

    def test_too_many_accounts_is_rejected(self):
        with self.assertRaises(ConfigurationError): validate_config(config_with_accounts(101))

    def test_complete_validation_does_not_partially_apply(self):
        config = config_with_accounts()
        original = copy.deepcopy(config)
        config["thresholdFiveHour"] = 70
        config["thresholdSevenDay"] = 101
        invalid = copy.deepcopy(config)
        with self.assertRaises(ConfigurationError): validate_config(config)
        self.assertEqual(config, invalid)
        self.assertEqual(original["thresholdFiveHour"], 90)

    def test_booleans_are_not_numbers(self):
        for field in ("thresholdFiveHour", "pollSeconds", "revision", "port", "usageFreshSeconds", "maxFailoverAttempts"):
            config = config_with_accounts(); config[field] = False
            with self.subTest(field=field), self.assertRaises(ConfigurationError): validate_config(config)

    def test_lookup_interval_is_a_choice_of_at_least_two_minutes(self):
        for value, expected in ((30, 120), (60, 120), (120, 120), (121, 180), (240, 300), (601, 900), (1800, 1800)):
            self.assertEqual(validate_config({**config_with_accounts(), "pollSeconds": value})[0]["pollSeconds"], expected)
        for value in (0, 29, 1801, 120.0, "120", None):
            with self.subTest(value=value), self.assertRaises(ConfigurationError): validate_config({**config_with_accounts(), "pollSeconds": value})

    def test_unknown_and_conflicting_rules_are_errors(self):
        mutations = [
            lambda c: c.update(fallbackPolicy="random-python-expression"),
            lambda c: c.update(preferredAccount="missing"),
            lambda c: c.update(mode="manual", activeAccount=""),
            lambda c: c.update(hysteresisPoints=49, thresholdFiveHour=40),
            lambda c: c.update(controlToken=c["relayToken"]),
            lambda c: c.update(eval="not supported"),
        ]
        for mutation in mutations:
            config = config_with_accounts(); mutation(config)
            with self.subTest(mutation=mutation), self.assertRaises(ConfigurationError): validate_config(config)

    def test_duplicate_paths_names_and_ids_are_rejected(self):
        for field in ("id", "name", "configDir"):
            config = config_with_accounts(); config["accounts"][1][field] = config["accounts"][0][field]
            with self.subTest(field=field), self.assertRaises(ConfigurationError): validate_config(config)

    def test_default_and_explicit_default_directory_collide(self):
        config = config_with_accounts()
        config["accounts"][0]["configDir"] = None
        config["accounts"][1]["configDir"] = "/private/tmp/fake-home/.claude"
        with self.assertRaises(ConfigurationError): validate_config(config, user_home="/private/tmp/fake-home")

    def test_priority_ties_have_a_warning_not_nondeterminism(self):
        config = config_with_accounts()
        for a in config["accounts"]: a["priority"] = 1
        _, warnings = validate_config(config)
        self.assertIn("tie", [w.code for w in warnings])

    def test_all_disabled_is_valid_only_without_routing_or_manual_pin(self):
        config = config_with_accounts()
        for a in config["accounts"]: a["enabled"] = False
        validate_config(config)
        config["routingEnabled"] = True
        with self.assertRaises(ConfigurationError): validate_config(config)

    def test_wakeup_time_zone_days_and_empty_schedules(self):
        for field, value in (("times", ["24:00"]), ("times", []), ("weekdays", []), ("weekdays", [True]), ("timeZone", "Not/AZone"), ("timeoutSeconds", -1)):
            config = config_with_accounts(); wake = config["accounts"][0]["wakeup"]
            wake["enabled"] = True; wake[field] = value
            with self.subTest(field=field, value=value), self.assertRaises(ConfigurationError): validate_config(config)

    def test_duplicate_wakeup_slots_coalesce_and_report_it(self):
        config = config_with_accounts()
        config["accounts"][0]["wakeup"].update(times=["05:00", "05:00"], weekdays=[0, 0, 1], timeZone="America/New_York")
        result, warnings = validate_config(config)
        self.assertEqual(result["accounts"][0]["wakeup"]["times"], ["05:00"])
        self.assertEqual(result["accounts"][0]["wakeup"]["weekdays"], [0, 1])
        self.assertIn("deduplicated", [w.code for w in warnings])

    def test_malformed_shapes_raise_validation_error_not_internal_exception(self):
        cases = [[], None, {"accounts": None}, {"preferences": []}, {"schemaVersion": True}]
        for field in ("id", "name", "configDir", "priority", "wakeup"):
            config = config_with_accounts(); config["accounts"][0][field] = ["bad"]
            cases.append(config)
        for field in ("activeAccount", "preferredAccount"):
            config = config_with_accounts(); config[field] = {"bad": True}; cases.append(config)
        for config in cases:
            with self.subTest(config=config), self.assertRaises(ConfigurationError): validate_config(config)

    def test_preferences_are_validated_and_migrated(self):
        config = config_with_accounts()
        config["preferences"] = {"notifications": {"switch": True}, "appearance": "dark"}
        result, _ = validate_config(config)
        self.assertEqual(result["preferences"]["notifications"], {"switch": True, "authFailure": False, "wakeupFailure": False})
        config["preferences"]["panelWidth"] = 9999
        with self.assertRaises(ConfigurationError): validate_config(config)

    def test_first_run_choices_are_opt_in_and_existing_installs_can_reopen_tour(self):
        fresh, _ = validate_config(default_config())
        self.assertFalse(fresh['onboardingCompleted'])
        self.assertEqual(fresh['onboardingStep'], 0)
        self.assertFalse(fresh['preferences']['launchAtLogin'])
        old = config_with_accounts()
        old.pop('onboardingCompleted'); old.pop('onboardingStep')
        for account in old['accounts']: account.pop('statusLineEnabled')
        migrated, _ = validate_config(old)
        self.assertTrue(migrated['onboardingCompleted'])
        self.assertTrue(all(not a['statusLineEnabled'] for a in migrated['accounts']))
        for field, value in [('onboardingStep', True), ('onboardingStep', 5), ('onboardingCompleted', 'yes')]:
            invalid = default_config(); invalid[field] = value
            with self.subTest(field=field, value=value), self.assertRaises(ConfigurationError): validate_config(invalid)
