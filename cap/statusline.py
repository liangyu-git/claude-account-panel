"""Reversible wrappers around existing statusLine commands; scripts stay untouched."""
import copy
import hashlib
import os
from pathlib import Path
import secrets
import shlex
import sys

from .storage import StorageConflict, atomic_json, file_lock, fingerprint, owned_regular_file, private_directory, read_json


class StatusLines:
    def __init__(self, directory, home):
        self.directory = Path(directory) / 'statusline'
        self.home = Path(home)
        self._display_value = None
        self._display_time = 0

    def _records(self):
        records = read_json(self.directory / 'records.json', {})
        if not isinstance(records, dict) or any(not isinstance(r, dict) or not isinstance(r.get('settingsPath'), str)
                or not Path(r['settingsPath']).is_absolute() or type(r.get('installed')) is not bool
                or not isinstance(r.get('managedStatusLine'), dict) or not isinstance(r['managedStatusLine'].get('command'), str)
                or 'originalStatusLine' not in r or type(r.get('hadStatusLine')) is not bool
                for r in records.values()):
            raise StorageConflict('Status-line restoration records need attention. Keep the private app data before retrying.')
        return records

    def settings_path(self, account):
        return (Path(account['configDir']) if account['configDir'] else self.home / '.claude') / 'settings.json'

    def _current(self, path):
        if path.parent.is_symlink() or (path.parent.exists() and path.parent.stat().st_uid != os.getuid()):
            raise StorageConflict('Choose a profile directory owned by this user.')
        owned_regular_file(path)
        data = read_json(path, {})
        if not isinstance(data, dict): raise StorageConflict('Claude settings must contain a JSON object.')
        return data

    def _plan(self, account, records):
        path = self.settings_path(account)
        data = self._current(path)
        key = hashlib.sha256(str(path).encode()).hexdigest()[:24]
        previous = records.get(key)
        if previous and previous.get('installed'):
            current = data.get('statusLine')
            if not isinstance(current, dict) or current.get('type') != 'command' or current.get('command') != previous['managedStatusLine']['command']:
                raise StorageConflict('Another tool changed this status line. Its changes were preserved; disable profile labels before enabling them again.')
            return key, path, data, previous
        original = data.get('statusLine')
        if original is not None and (not isinstance(original, dict) or original.get('type') != 'command' or not isinstance(original.get('command'), str)):
            raise StorageConflict('This status-line format cannot be wrapped safely. Its settings were preserved.')
        if original and str(self.directory / 'helper.py') in original['command']:
            raise StorageConflict('The existing profile-label wrapper has no restoration record. Keep its private data before changing it.')
        managed = copy.deepcopy(original) if original else {'type': 'command'}
        managed['command'] = shlex.join([sys.executable, str(self.directory / 'helper.py'), str(self.directory), key])
        record = {'settingsPath': str(path), 'hadStatusLine': 'statusLine' in data,
                  'originalStatusLine': original, 'managedStatusLine': managed, 'installed': True}
        return key, path, data, record

    def preflight(self, accounts):
        records = self._records()
        wanted = {self._plan(account, records)[0] for account in accounts}
        for key, record in records.items():
            if key not in wanted and record['installed']: self._current(Path(record['settingsPath']))

    def reconcile(self, accounts):
        if not accounts and not self.directory.exists(): return
        private_directory(self.directory)
        with file_lock(self.directory / 'settings.lock'):
            records = self._records()
            plans = [self._plan(a, records) for a in accounts]
            previous_records = copy.deepcopy(records)
            wanted = {p[0] for p in plans}
            # Read every destination before writing any settings.
            restores = [(key, Path(record['settingsPath']), self._current(Path(record['settingsPath'])), record)
                        for key, record in records.items() if key not in wanted and record.get('installed')]
            helper = self.directory / 'helper.py'
            owned_regular_file(helper)
            source = Path(__file__).with_name('statusline_runner.py').read_bytes()
            if not helper.exists() or helper.read_bytes() != source:
                temporary = self.directory / ('.helper-' + secrets.token_hex(8))
                fd = os.open(str(temporary), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                with os.fdopen(fd, 'wb') as stream: stream.write(source); stream.flush(); os.fsync(stream.fileno())
                os.replace(temporary, helper)
            applied = []
            try:
                for key, path, data, record in plans + restores:
                    before = copy.deepcopy(data)
                    expected = fingerprint(path)
                    installing = key in wanted
                    if installing:
                        current = data.get('statusLine')
                        if not (isinstance(current, dict) and current.get('command') == record['managedStatusLine']['command']):
                            data['statusLine'] = record['managedStatusLine']
                    elif data.get('statusLine') == record['managedStatusLine']:
                        if record['hadStatusLine']: data['statusLine'] = record['originalStatusLine']
                        else: data.pop('statusLine', None)
                    elif isinstance(data.get('statusLine'), dict) and data['statusLine'].get('command') == record['managedStatusLine']['command']:
                        # The command is ours, but preserve later padding/style edits.
                        current = data['statusLine']
                        original = record.get('originalStatusLine')
                        restored = copy.deepcopy(original) if isinstance(original, dict) else {'type': 'command', 'command': ''}
                        managed = record['managedStatusLine']
                        for field in set(managed) | set(current):
                            if field in ('type', 'command'): continue
                            if field not in current: restored.pop(field, None)
                            elif current.get(field) != managed.get(field) or field not in managed: restored[field] = current[field]
                        data['statusLine'] = restored
                    updated = {**record, 'installed': installing}
                    records[key] = updated
                    atomic_json(self.directory / 'records.json', records)
                    if fingerprint(path) != expected: raise StorageConflict('Claude settings changed during status-line setup. Reload and retry.')
                    if data != before:
                        atomic_json(path, data)
                        applied.append((path, before, data))
            except Exception:
                rolled_back = True
                for path, before, written in reversed(applied):
                    try:
                        latest = self._current(path)
                        if latest.get('statusLine') == written.get('statusLine'):
                            if 'statusLine' in before: latest['statusLine'] = before['statusLine']
                            else: latest.pop('statusLine', None)
                            atomic_json(path, latest)
                    except (OSError, ValueError): rolled_back = False
                if rolled_back: atomic_json(self.directory / 'records.json', previous_records)
                raise

    def display(self, config, decision, base_for, now, online=True):
        if not self.directory.exists(): return
        active = next((a['name'] for a in config['accounts'] if a['id'] == decision.account_id), '')
        targets = {hashlib.sha256(base_for(a).encode()).hexdigest(): True for a in config['accounts']
                   if config['routingEnabled'] and a['enabled'] and a['routeSessions']}
        value = {'routingEnabled': online and config['routingEnabled'], 'blocked': decision.blocked,
                 'activeProfileName': active, 'targets': targets}
        if value == self._display_value and 0 <= now - self._display_time < 5: return
        self._display_value, self._display_time = value, now
        value = {**value, 'updatedAt': now}
        atomic_json(self.directory / 'display.json', value)
