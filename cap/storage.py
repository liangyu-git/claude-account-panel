"""Private atomic state and reversible, ownership-checked Claude setting edits."""
from contextlib import contextmanager
import copy
import fcntl
import hashlib
import json
import os
from pathlib import Path
import secrets
import stat


class StorageConflict(ValueError):
    pass


def private_directory(path):
    path = Path(path)
    if path.is_symlink(): raise StorageConflict("The application's state directory cannot be a symbolic link.")
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    if path.stat().st_uid != os.getuid(): raise StorageConflict("The directory belongs to another user.")
    path.chmod(0o700)
    return path


def owned_regular_file(path, required=False):
    path = Path(path)
    if path.is_symlink(): raise StorageConflict("Symbolic-link settings are not modified automatically.")
    if not path.exists():
        if required: raise StorageConflict("The settings file no longer exists.")
        return
    info = path.stat()
    if info.st_uid != os.getuid() or not stat.S_ISREG(info.st_mode):
        raise StorageConflict("The settings file must be a regular file owned by this user.")


def atomic_json(path, value):
    path = Path(path)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    owned_regular_file(path)
    payload = (json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode()
    temporary = path.with_name("." + path.name + "." + secrets.token_hex(8) + ".tmp")
    descriptor = os.open(str(temporary), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(payload); stream.flush(); os.fsync(stream.fileno())
        os.replace(temporary, path)
        try:
            parent = os.open(str(path.parent), os.O_RDONLY)
            try: os.fsync(parent)
            finally: os.close(parent)
        except OSError:
            pass
    finally:
        if temporary.exists(): temporary.unlink()


def read_json(path, default=None):
    path = Path(path)
    owned_regular_file(path)
    try:
        return json.loads(path.read_text())
    except FileNotFoundError:
        return copy.deepcopy(default)


@contextmanager
def file_lock(path, blocking=True):
    path = Path(path)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    owned_regular_file(path)
    descriptor = os.open(str(path), os.O_CREAT | os.O_RDWR, 0o600)
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX | (0 if blocking else fcntl.LOCK_NB))
        yield
    finally:
        os.close(descriptor)


def fingerprint(path):
    path = Path(path)
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None


class SettingsRoutes:
    """Journal before changing anything; restore only the exact URL this instance owns."""
    def __init__(self, state_directory, user_home=None):
        self.directory = private_directory(state_directory)
        self.user_home = Path(user_home or Path.home())
        self.records_path = self.directory / "route-backups.json"
        self.records = read_json(self.records_path, {})

    def settings_path(self, account):
        directory = Path(account["configDir"]) if account["configDir"] else self.user_home / ".claude"
        return directory / "settings.json"

    def _plan(self, account, target):
        path = self.settings_path(account)
        if path.parent.is_symlink() or (path.parent.exists() and path.parent.stat().st_uid != os.getuid()):
            raise StorageConflict("Choose a profile directory owned by this user.")
        owned_regular_file(path)
        data = read_json(path, {})
        if not isinstance(data, dict) or not isinstance(data.get("env", {}), dict):
            raise StorageConflict("Claude settings must contain a JSON object and an env object.")
        env = data.get("env", {})
        overrides = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CLAUDE_CODE_OAUTH_TOKEN", "CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX", "CLAUDE_CODE_USE_FOUNDRY")
        if any(env.get(key) for key in overrides) or data.get("apiKeyHelper"):
            raise StorageConflict("This profile uses another authentication/provider override; subscription routing was not enabled.")
        current = env.get("ANTHROPIC_BASE_URL")
        record = self.records.get(str(path))
        if record is not None and current != record["managedBaseURL"]:
            record = None  # A new ownership cycle backs up the user's latest direct-connection choice.
        permitted = (None, "", "https://api.anthropic.com", "https://api.anthropic.com/") if record is None else (record["managedBaseURL"],)
        if current not in permitted:
            raise StorageConflict("Another gateway controls this profile. Its connection settings were preserved.")
        if record is None:
            record = {"hadBaseURL": "ANTHROPIC_BASE_URL" in env, "oldBaseURL": current,
                      "hadEnv": "env" in data, "managedBaseURL": target}
        record = {**record, "managedBaseURL": target}
        changed = copy.deepcopy(data)
        changed.setdefault("env", {})["ANTHROPIC_BASE_URL"] = target
        rollback = {"hadBaseURL": "ANTHROPIC_BASE_URL" in env, "oldBaseURL": current,
                    "hadEnv": "env" in data, "managedBaseURL": target}
        return path, changed, record, fingerprint(path), rollback

    def apply(self, accounts, url_for):
        with file_lock(self.directory / "routes.lock"):
            self.records = read_json(self.records_path, {})
            plans = [self._plan(account, url_for(account)) for account in accounts]
            journal = {"phase": "prepared", "paths": [str(plan[0]) for plan in plans]}
            atomic_json(self.directory / "route-transaction.json", journal)
            previous_records = copy.deepcopy(self.records)
            changed = []
            try:
                for path, data, record, expected, rollback in plans:
                    if fingerprint(path) != expected:
                        raise StorageConflict("Claude settings changed while routing was being enabled. Retry after reviewing them.")
                    self.records[str(path)] = record
                    atomic_json(self.records_path, self.records)
                    atomic_json(path, data)
                    changed.append((str(path), rollback))
            except Exception:
                for path_string, rollback in reversed(changed): self._restore(path_string, rollback)
                self.records = previous_records
                atomic_json(self.records_path, self.records)
                atomic_json(self.directory / "route-transaction.json", {"phase": "rolled-back"})
                raise
            atomic_json(self.directory / "route-transaction.json", {"phase": "committed"})

    def _restore(self, path_string, record_override=None):
        record = record_override or self.records[path_string]
        path = Path(path_string)
        owned_regular_file(path)
        data = read_json(path, {})
        if not isinstance(data, dict) or not isinstance(data.get("env", {}), dict):
            raise StorageConflict("Review the changed Claude settings before restoring routing.")
        env = data.get("env", {})
        if env.get("ANTHROPIC_BASE_URL") != record["managedBaseURL"]:
            return "changed-by-user"
        if record["hadBaseURL"]: env["ANTHROPIC_BASE_URL"] = record["oldBaseURL"]
        else: env.pop("ANTHROPIC_BASE_URL", None)
        if not env and not record.get("hadEnv", True): data.pop("env", None)
        atomic_json(path, data)
        return "restored"

    def restore(self, accounts=None):
        with file_lock(self.directory / "routes.lock"):
            self.records = read_json(self.records_path, {})
            paths = [str(self.settings_path(a)) for a in accounts] if accounts is not None else list(self.records)
            plans, report = [], {}
            for path_string in paths:
                if path_string not in self.records: continue
                path, record = Path(path_string), self.records[path_string]
                owned_regular_file(path)
                data = read_json(path, {})
                if not isinstance(data, dict) or not isinstance(data.get("env", {}), dict):
                    raise StorageConflict("Review the changed Claude settings before restoring routing.")
                env = data.get("env", {})
                if env.get("ANTHROPIC_BASE_URL") != record["managedBaseURL"]:
                    report[path_string] = "changed-by-user"; continue
                rollback = {"managedBaseURL": record["oldBaseURL"] if record["hadBaseURL"] else None,
                            "hadBaseURL": True, "oldBaseURL": record["managedBaseURL"], "hadEnv": "env" in data}
                plans.append((path_string, fingerprint(path), rollback))
            journal_path = self.directory / "route-restore-transaction.json"
            atomic_json(journal_path, {"phase":"prepared", "paths":[p[0] for p in plans]})
            changed = []
            try:
                for path_string, expected, rollback in plans:
                    if fingerprint(path_string) != expected: raise StorageConflict("Claude settings changed during restore. Review them and retry.")
                    report[path_string] = self._restore(path_string)
                    changed.append((path_string, rollback))
            except Exception:
                for path_string, rollback in reversed(changed): self._restore(path_string, rollback)
                atomic_json(journal_path, {"phase":"rolled-back"})
                raise
            atomic_json(journal_path, {"phase":"committed"})
            return report

    def recover_incomplete_transaction(self):
        restore_path = self.directory / "route-restore-transaction.json"
        restoring = read_json(restore_path, {})
        restored = False
        if restoring.get("phase") == "prepared":
            with file_lock(self.directory / "routes.lock"):
                self.records = read_json(self.records_path, {})
                for path in restoring.get("paths", []):
                    if path in self.records: self._restore(path)
                atomic_json(restore_path, {"phase":"recovered"})
                restored = True
        transaction = read_json(self.directory / "route-transaction.json", {})
        if transaction.get("phase") != "prepared": return restored
        with file_lock(self.directory / "routes.lock"):
            self.records = read_json(self.records_path, {})
            for path in transaction.get("paths", []):
                if path in self.records: self._restore(path)
            atomic_json(self.directory / "route-transaction.json", {"phase": "recovered"})
        return True
