"""Serialized configuration commits with optimistic edit conflict detection."""
import copy
import threading
from pathlib import Path

from .configuration import default_config, validate_config
from .storage import StorageConflict, atomic_json, file_lock, private_directory, read_json


class RevisionConflict(StorageConflict):
    def __init__(self, revision):
        self.revision = revision
        super().__init__("Settings changed in another window. Reload the latest settings before saving this draft.")


class ConfigurationStore:
    def __init__(self, directory, user_home=None):
        self.directory = private_directory(directory)
        self.path = self.directory / "config.json"
        self.user_home = user_home
        self.lock = threading.RLock()
        with file_lock(self.directory / "config.lock"):
            raw = read_json(self.path)
            value, self.warnings = validate_config(raw if raw is not None else default_config(), user_home)
            if raw != value: atomic_json(self.path, value)
            self.value = value

    def snapshot(self):
        with self.lock: return copy.deepcopy(self.value)

    def update(self, mutate, expected_revision=None, before_commit=None):
        with self.lock, file_lock(self.directory / "config.lock"):
            current, _ = validate_config(read_json(self.path), self.user_home)
            if expected_revision is not None and (type(expected_revision) is not int or expected_revision != current["revision"]):
                raise RevisionConflict(current["revision"])
            candidate = copy.deepcopy(current)
            mutate(candidate)
            for key in ("controlToken", "relayToken", "schemaVersion"):
                if candidate[key] != current[key]:
                    raise StorageConflict("Local service identity cannot be changed through a settings edit.")
            candidate["revision"] = current["revision"] + 1
            value, warnings = validate_config(candidate, self.user_home)
            undo = before_commit(current, value) if before_commit else None
            try:
                atomic_json(self.path, value)
            except Exception:
                if undo: undo()
                raise
            self.value = value
            self.warnings = warnings
            return copy.deepcopy(value)

    def export_settings(self):
        value = self.snapshot()
        for key in ("controlToken", "relayToken", "port", "revision", "routingEnabled", "schedulingEnabled", "activeAccount", "onboardingCompleted", "onboardingStep"):
            value.pop(key, None)
        # Profile paths and labels remain user settings; the UI explicitly discloses that when exporting.
        return value
