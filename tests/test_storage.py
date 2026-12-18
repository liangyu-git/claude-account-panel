import copy
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from cap.configuration import new_account
from cap.storage import SettingsRoutes, StorageConflict, atomic_json, read_json


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="cap-storage-")
        self.root = Path(self.temp.name)
        self.accounts = [new_account("profile-" + str(i), "Profile " + str(i), self.root / str(i)) for i in range(3)]
        self.routes = SettingsRoutes(self.root / "state", self.root / "home")
        for a in self.accounts:
            p = self.routes.settings_path(a)
            p.parent.mkdir()
            atomic_json(p, {"theme": "dark", "permissions": {"allow": ["Read"]}})
    def tearDown(self): self.temp.cleanup()
    def url(self, account): return "http://127.0.0.1:12345/relay/test-local-capability/" + account["id"]

    def test_restore_changes_only_owned_route(self):
        self.routes.apply(self.accounts, self.url)
        p = self.routes.settings_path(self.accounts[0])
        data = read_json(p); data["model"] = "haiku"; data["env"]["OTHER"] = "preserve"; atomic_json(p, data)
        self.routes.restore()
        restored = read_json(p)
        self.assertEqual(restored["model"], "haiku")
        self.assertEqual(restored["env"], {"OTHER": "preserve"})
        self.assertEqual(restored["permissions"], {"allow": ["Read"]})
        restored["env"]["ANTHROPIC_BASE_URL"] = "https://api.anthropic.com/"
        atomic_json(p, restored)
        self.routes.apply(self.accounts, self.url)
        self.routes.restore()
        self.assertEqual(read_json(p)["env"]["ANTHROPIC_BASE_URL"], "https://api.anthropic.com/", "A later activation must preserve the user's latest direct-route choice")

    def test_other_gateway_is_not_overwritten(self):
        p = self.routes.settings_path(self.accounts[1]); data = read_json(p)
        data["env"] = {"ANTHROPIC_BASE_URL": "https://gateway.example.test"}; atomic_json(p, data)
        before = [read_json(self.routes.settings_path(a)) for a in self.accounts]
        with self.assertRaises(StorageConflict): self.routes.apply(self.accounts, self.url)
        self.assertEqual(before, [read_json(self.routes.settings_path(a)) for a in self.accounts])

    def test_api_key_profile_is_not_silently_converted_to_subscription(self):
        p = self.routes.settings_path(self.accounts[0]); data = read_json(p)
        data["env"] = {"ANTHROPIC_API_KEY": "not-a-real-key"}; atomic_json(p, data)
        with self.assertRaises(StorageConflict): self.routes.apply(self.accounts, self.url)

    def test_failed_multi_profile_write_rolls_back(self):
        before = [read_json(self.routes.settings_path(a)) for a in self.accounts]
        real = atomic_json
        fail_path = self.routes.settings_path(self.accounts[1])
        def fail(path, value):
            if Path(path) == fail_path: raise OSError("simulated write failure")
            return real(path, value)
        with patch("cap.storage.atomic_json", side_effect=fail), self.assertRaises(OSError): self.routes.apply(self.accounts, self.url)
        self.assertEqual(before, [read_json(self.routes.settings_path(a)) for a in self.accounts])

    def test_failed_reconfiguration_restores_previous_owned_route_not_direct(self):
        self.routes.apply(self.accounts, self.url)
        before = [read_json(self.routes.settings_path(a)) for a in self.accounts]
        real = atomic_json
        fail_path = self.routes.settings_path(self.accounts[1])
        def fail(path, value):
            if Path(path) == fail_path: raise OSError("simulated write failure")
            return real(path, value)
        with patch("cap.storage.atomic_json", side_effect=fail), self.assertRaises(OSError):
            self.routes.apply(self.accounts, lambda a: self.url(a) + "/new")
        self.assertEqual(before, [read_json(self.routes.settings_path(a)) for a in self.accounts])

    def test_later_user_gateway_change_is_preserved_on_uninstall(self):
        self.routes.apply(self.accounts, self.url)
        p = self.routes.settings_path(self.accounts[0]); data = read_json(p)
        data["env"]["ANTHROPIC_BASE_URL"] = "https://changed.example.test"; atomic_json(p, data)
        report = self.routes.restore()
        self.assertEqual(report[str(p)], "changed-by-user")
        self.assertEqual(read_json(p)["env"]["ANTHROPIC_BASE_URL"], "https://changed.example.test")

    def test_symlink_profile_settings_are_refused(self):
        p = self.routes.settings_path(self.accounts[0]); target = self.root / "unrelated.json"
        p.rename(target); p.symlink_to(target)
        with self.assertRaises(StorageConflict): self.routes.apply(self.accounts, self.url)
        self.assertEqual(read_json(target), {"theme": "dark", "permissions": {"allow": ["Read"]}})

    def test_incomplete_activation_is_recovered_after_restart(self):
        self.routes.apply(self.accounts, self.url)
        atomic_json(self.root / "state/route-transaction.json", {"phase": "prepared", "paths": [str(self.routes.settings_path(a)) for a in self.accounts]})
        restarted = SettingsRoutes(self.root / "state")
        self.assertTrue(restarted.recover_incomplete_transaction())
        for a in self.accounts: self.assertNotIn("env", read_json(self.routes.settings_path(a)))

    def test_private_files_are_mode_600(self):
        self.routes.apply(self.accounts, self.url)
        self.assertEqual((self.root / "state/route-backups.json").stat().st_mode & 0o777, 0o600)
        for a in self.accounts: self.assertEqual(self.routes.settings_path(a).stat().st_mode & 0o777, 0o600)
