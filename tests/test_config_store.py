import concurrent.futures
from pathlib import Path
import tempfile
import unittest

from cap.configuration import ConfigurationError
from cap.config_store import ConfigurationStore, RevisionConflict
from cap.storage import atomic_json, read_json


class ConfigStoreTests(unittest.TestCase):
    def test_stale_editor_is_rejected_without_losing_the_saved_update(self):
        with tempfile.TemporaryDirectory() as d:
            store = ConfigurationStore(Path(d))
            initial = store.snapshot()
            saved = store.update(lambda c: c.update(thresholdFiveHour=75), initial["revision"])
            with self.assertRaises(RevisionConflict): store.update(lambda c: c.update(thresholdFiveHour=20), initial["revision"])
            self.assertEqual(store.snapshot()["thresholdFiveHour"], 75)
            self.assertEqual(read_json(store.path)["revision"], saved["revision"])

    def test_invalid_update_does_not_change_disk_or_revision(self):
        with tempfile.TemporaryDirectory() as d:
            store = ConfigurationStore(Path(d)); before = store.path.read_bytes()
            with self.assertRaises(ConfigurationError): store.update(lambda c: c.update(thresholdFiveHour=-1))
            self.assertEqual(store.path.read_bytes(), before)

    def test_older_fast_interval_opens_as_the_nearest_supported_choice(self):
        with tempfile.TemporaryDirectory() as d:
            store = ConfigurationStore(Path(d)); value = store.snapshot()
            atomic_json(store.path, {**value, "pollSeconds": 60})
            self.assertEqual(ConfigurationStore(Path(d)).snapshot(), value)
            self.assertEqual(read_json(store.path)["pollSeconds"], 120)

    def test_concurrent_writers_serialize_without_corrupting_json(self):
        with tempfile.TemporaryDirectory() as d:
            stores = [ConfigurationStore(Path(d)) for _ in range(4)]
            def change(index):
                return stores[index % 4].update(lambda c: c.update(switchCooldownSeconds=30 + index))["revision"]
            with concurrent.futures.ThreadPoolExecutor(max_workers=8) as executor:
                revisions = list(executor.map(change, range(120)))
            self.assertEqual(sorted(revisions), list(range(1, 121)))
            self.assertEqual(read_json(stores[0].path)["revision"], 120)

    def test_export_contains_no_control_or_relay_capabilities(self):
        with tempfile.TemporaryDirectory() as d:
            store = ConfigurationStore(Path(d))
            exported = str(store.export_settings())
            self.assertNotIn(store.snapshot()["controlToken"], exported)
            self.assertNotIn(store.snapshot()["relayToken"], exported)
