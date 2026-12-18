#!/usr/bin/python3
"""Private, loopback-only Claude Code account controller. Python standard library only."""
import argparse
import copy
import datetime as dt
import gzip
import hashlib
import hmac
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import secrets
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.parse

MAX_BODY = 64 * 1024 * 1024
HOP_HEADERS = {'connection', 'keep-alive', 'proxy-authenticate', 'proxy-authorization', 'te', 'trailer', 'transfer-encoding', 'upgrade', 'host', 'content-length'}
AUTH_VARS = ('ANTHROPIC_API_KEY', 'ANTHROPIC_AUTH_TOKEN', 'CLAUDE_CODE_OAUTH_TOKEN', 'ANTHROPIC_BASE_URL', 'ANTHROPIC_PROFILE', 'CLAUDE_CONFIG_DIR', 'CLAUDE_SECURE_STORAGE_DIR', 'CLAUDE_CODE_USE_BEDROCK', 'CLAUDE_CODE_USE_VERTEX', 'CLAUDE_CODE_USE_FOUNDRY')


def atomic_json(path, value):
    path = Path(path)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.' + secrets.token_hex(6) + '.tmp')
    fd = os.open(str(temporary), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, 'w') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write('\n')
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)


def read_json(path, default=None):
    try:
        return json.loads(Path(path).read_text())
    except FileNotFoundError:
        return copy.deepcopy(default)


def epoch(value):
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    if isinstance(value, str):
        try:
            return dt.datetime.fromisoformat(value.replace('Z', '+00:00')).timestamp()
        except ValueError:
            return None
    return None


def normalize_usage(raw, now=None):
    now = time.time() if now is None else now
    if not isinstance(raw, dict) or not any(k in raw for k in ('five_hour', 'seven_day')):
        raise ValueError('用量回覆缺少額度欄位')
    result = {}
    for key, value in raw.items():
        if not (key == 'five_hour' or key.startswith('seven_day')):
            continue
        if value is None:
            if key in ('five_hour', 'seven_day'):
                result[key] = {'usedPercentage': 0.0, 'resetsAt': None, 'observedAt': now, 'notStarted': True}
            continue
        if not isinstance(value, dict):
            continue
        used = value.get('utilization')
        if not isinstance(used, (int, float)) or isinstance(used, bool) or not 0 <= used <= 100:
            continue
        result[key] = {'usedPercentage': float(used), 'resetsAt': epoch(value.get('resets_at')), 'observedAt': now, 'notStarted': False}
    if not result:
        raise ValueError('用量回覆沒有有效額度')
    return result


def default_config():
    return {
        'schemaVersion': 1, 'port': 0, 'controlToken': secrets.token_urlsafe(36), 'relayToken': secrets.token_urlsafe(36),
        'mode': 'auto', 'activeAccount': 'personal', 'preferredAccount': 'personal', 'routingEnabled': False,
        'thresholdFiveHour': 90, 'thresholdSevenDay': 90, 'returnAfterReset': True, 'includeModelLimits': True,
        'pollSeconds': 60, 'launchAtLogin': True, 'schedulingEnabled': False,
        'accounts': [
            {'id': 'personal', 'name': 'claude-personal', 'configDir': str(Path.home() / '.claude-personal'), 'priority': 0, 'enabled': True, 'thresholdFiveHour': None, 'thresholdSevenDay': None,
             'wakeup': {'enabled': True, 'times': ['05:00', '10:00', '15:00'], 'weekdays': list(range(7)), 'skipActiveWindow': True, 'model': 'haiku', 'prompt': 'Reply only OK.'}},
            {'id': 'work', 'name': 'claude-work', 'configDir': None, 'priority': 1, 'enabled': True, 'thresholdFiveHour': None, 'thresholdSevenDay': None,
             'wakeup': {'enabled': True, 'times': ['05:00', '10:00', '15:00'], 'weekdays': list(range(7)), 'skipActiveWindow': True, 'model': 'haiku', 'prompt': 'Reply only OK.'}},
        ],
    }


def threshold(config, account, key):
    field = 'thresholdFiveHour' if key == 'five_hour' else 'thresholdSevenDay'
    return account.get(field) or config[field]


def exceeded(config, account, usage, now):
    result = {}
    keys = ['five_hour', 'seven_day']
    if config.get('includeModelLimits', True):
        keys += [key for key in ('seven_day_opus', 'seven_day_sonnet', 'seven_day_fable', 'seven_day_haiku') if key in usage]
    for key in keys:
        window = usage.get(key)
        if not window:
            continue
        # A passed reset time is unknown until a fresh observation, not zero usage.
        if window.get('resetsAt') and window['resetsAt'] <= now:
            continue
        if window['usedPercentage'] >= threshold(config, account, key):
            result[key] = window
    return result


def choose_account(config, snapshots, reset_blocks, now=None):
    """Pure decision function. Never treats missing or stale usage as spare capacity."""
    now = time.time() if now is None else now
    current = config.get('activeAccount')
    if config['mode'] == 'manual':
        return current, 'manual'
    accounts = [a for a in config['accounts'] if a['enabled']]
    eligible = []
    for account in accounts:
        snapshot = snapshots.get(account['id'], {})
        if snapshot.get('authStatus') != 'ready' or snapshot.get('blockedUntil', 0) > now:
            continue
        usage = snapshot.get('usage', {})
        if not usage or now - snapshot.get('lastUsageAt', 0) > max(180, config['pollSeconds'] * 3):
            continue
        relevant = ('five_hour', 'seven_day', 'seven_day_opus', 'seven_day_sonnet', 'seven_day_fable', 'seven_day_haiku')
        if any(w.get('resetsAt') and w['resetsAt'] <= now for key, w in usage.items() if key in relevant):
            continue
        if not exceeded(config, account, usage, now):
            eligible.append(account)
    eligible.sort(key=lambda a: (a['id'] != config['preferredAccount'], a['priority'], a['id']))
    if not eligible:
        return current, 'no-known-capacity'
    candidate = eligible[0]['id']
    current_ok = any(a['id'] == current for a in eligible)
    current_account = next((a for a in accounts if a['id'] == current), None)
    current_snapshot = snapshots.get(current, {})
    current_viable = bool(current_account and current_snapshot.get('authStatus') == 'ready' and current_snapshot.get('blockedUntil', 0) <= now and not exceeded(config, current_account, current_snapshot.get('usage', {}), now))
    if not current_ok and current_viable and (current == config['preferredAccount'] or candidate != config['preferredAccount']):
        # A monitoring outage is not evidence that the current account reached a limit.
        return current, 'keep-current-usage-unknown'
    if (current_ok or current_viable) and candidate != current:
        if candidate != config['preferredAccount'] or not config['returnAfterReset']:
            return current, 'keep-current'
        blocks = reset_blocks.get(candidate, {})
        for key, value in blocks.items():
            if value is None:
                window = snapshots[candidate].get('usage', {}).get(key)
                account = next(a for a in accounts if a['id'] == candidate)
                if not window or window['usedPercentage'] > max(0, threshold(config, account, key) - 5):
                    return current, 'wait-for-confirmed-reset'
                continue
            if now < value or snapshots[candidate].get('lastUsageAt', 0) < value:
                return current, 'wait-for-confirmed-reset'
    return candidate, 'preferred-ready' if candidate == config['preferredAccount'] else 'threshold-failover'


def rewrite_metadata(body, headers, target, accounts):
    """Change account attribution only; leave prompts, tools, and system blocks intact."""
    encoding = headers.get('Content-Encoding', '').lower()
    if encoding not in ('', 'identity', 'gzip'):
        raise ValueError('不支援的請求壓縮格式')
    decoded = gzip.decompress(body) if encoding == 'gzip' else body
    if len(decoded) > MAX_BODY:
        raise ValueError('請求過大')
    try:
        data = json.loads(decoded)
    except ValueError:
        return body
    metadata = data.get('metadata') if isinstance(data, dict) else None
    changed = False
    if isinstance(metadata, dict) and isinstance(metadata.get('user_id'), str):
        original = metadata['user_id']
        result = original
        target_uuid = target.get('accountUuid')
        if target_uuid:
            for account in accounts:
                source = account.get('accountUuid')
                if source:
                    result = result.replace(source, target_uuid)
        if result != original:
            metadata['user_id'] = result
            changed = True
    if not changed:
        return body
    result = json.dumps(data, ensure_ascii=False, separators=(',', ':')).encode()
    return gzip.compress(result) if encoding == 'gzip' else result


class Controller:
    def __init__(self, data_dir, executable, claude):
        self.directory = Path(data_dir)
        self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.config_path = self.directory / 'config.json'
        self.config = read_json(self.config_path, default_config())
        self.executable = str(executable)
        self.claude = str(claude)
        self.lock = threading.RLock()
        self.auth_locks = {}
        self.credentials = {}
        self.auth_sync_blocked = set()
        self.pending_captures = {}
        self.snapshots = {}
        self.events = read_json(self.directory / 'events.json', [])[-150:]
        persisted = read_json(self.directory / 'runtime-state.json', {})
        self.wake_stamps = persisted.get('wakeStamps', {})
        self.reset_blocks = persisted.get('resetBlocks', {})
        self.routes = read_json(self.directory / 'route-backups.json', {})
        self.sessions = {}
        self.inflight = 0
        self.stopping = threading.Event()
        self.refresh_event = threading.Event()
        self.refreshing = False
        self.last_decision = 'starting'
        self.login_jobs = set()
        self.port = self.config.get('port', 0)
        self.save_config()

    def save_config(self):
        with self.lock:
            atomic_json(self.config_path, self.config)

    def persist_runtime(self):
        atomic_json(self.directory / 'runtime-state.json', {'wakeStamps': self.wake_stamps, 'resetBlocks': self.reset_blocks})

    def event(self, kind, message, account_id=None):
        with self.lock:
            self.events.append({'id': secrets.token_hex(8), 'time': time.time(), 'kind': kind, 'message': message, 'accountId': account_id})
            self.events = self.events[-150:]
            atomic_json(self.directory / 'events.json', self.events)

    def account(self, account_id):
        for account in self.config['accounts']:
            if account['id'] == account_id:
                return account
        raise ValueError('找不到帳號')

    def account_info(self, account):
        directory = Path(account['configDir']) if account['configDir'] else Path.home() / '.claude'
        path = directory / '.claude.json' if account['configDir'] else Path.home() / '.claude.json'
        try:
            data = read_json(path, {})
            info = data.get('oauthAccount') or {}
            return {'accountUuid': info.get('accountUuid'), 'organizationUuid': info.get('organizationUuid'), 'email': info.get('emailAddress'), 'organization': info.get('organizationName')}
        except (OSError, ValueError):
            return {}

    def clean_env(self, account):
        env = dict(os.environ)
        for key in AUTH_VARS:
            env.pop(key, None)
        if account['configDir']:
            env['CLAUDE_CONFIG_DIR'] = account['configDir']
        env['CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC'] = '1'
        env['DISABLE_TELEMETRY'] = '1'
        env['DISABLE_ERROR_REPORTING'] = '1'
        return env

    def sync_login(self, account, refresh=False):
        """Official CLI delegates its existing login over a private loopback request.

        No foreign Keychain reads, no synthetic model success, and no inference sent.
        The bootstrap endpoint deliberately rejects the model request after accepting auth.
        """
        event = threading.Event()
        account_id = account['id']
        pending = {'event': event, 'refresh': refresh, 'challenged': False, 'credential': None}
        with self.lock:
            self.pending_captures[account_id] = pending
        endpoint = f'http://127.0.0.1:{self.port}/capture/{self.config["relayToken"]}/{account_id}'
        settings = json.dumps({'env': {'ANTHROPIC_BASE_URL': endpoint}})
        command = [self.claude, '--safe-mode', '-p', 'Synchronize local login only.', '--model', 'haiku', '--tools', '', '--strict-mcp-config', '--mcp-config', '{"mcpServers":{}}', '--no-session-persistence', '--settings', settings]
        process = None
        try:
            process = subprocess.Popen(command, cwd=str(self.directory), env=self.clean_env(account), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            deadline = time.monotonic() + 25
            while time.monotonic() < deadline and not event.wait(0.2):
                if process.poll() is not None:
                    break
            if not pending['credential']:
                raise ValueError('無法由官方 Claude Code 同步登入；已停止自動重試，請按同步或重新登入')
            return pending['credential']
        except OSError:
            raise ValueError('無法啟動官方 Claude Code 同步登入')
        finally:
            with self.lock:
                self.pending_captures.pop(account_id, None)
            if process is not None and process.poll() is None:
                try:
                    process.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid, signal.SIGTERM)
                    try:
                        process.wait(timeout=2)
                    except subprocess.TimeoutExpired:
                        os.killpg(process.pid, signal.SIGKILL)
                        process.wait()

    def get_credential(self, account_id, force=False, allow_ui=False, refresh=False):
        with self.lock:
            auth_lock = self.auth_locks.setdefault(account_id, threading.Lock())
        with auth_lock:
            now = time.time()
            cached = self.credentials.get(account_id)
            if not force and not allow_ui and cached and cached.get('expiresAt', 0) > now + 60:
                return cached
            if account_id in self.auth_sync_blocked and not (allow_ui or force):
                raise ValueError('登入同步已暫停，請在面板按同步或重新登入；背景不再重試')
            if allow_ui or force:
                self.auth_sync_blocked.discard(account_id)
            account = copy.deepcopy(self.account(account_id))
            try:
                credential = self.sync_login(account, refresh=refresh)
            except (ValueError, subprocess.TimeoutExpired):
                self.auth_sync_blocked.add(account_id)
                raise ValueError('官方 Claude Code 登入同步未完成；背景不再重試，請在面板按同步')
            with self.lock:
                self.credentials[account_id] = credential
                self.snapshots.setdefault(account_id, {}).update(authStatus='ready', authError=None)
            return credential

    def relay_url(self):
        return f'http://127.0.0.1:{self.port}/relay/{self.config["relayToken"]}'

    def install_route(self, account):
        directory = Path(account['configDir']) if account['configDir'] else Path.home() / '.claude'
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        path = directory / 'settings.json'
        data = read_json(path, {})
        if not isinstance(data, dict) or not isinstance(data.get('env', {}), dict):
            raise ValueError('Claude 設定格式不正確，未更動設定')
        env = data.setdefault('env', {})
        current = env.get('ANTHROPIC_BASE_URL')
        if str(path) not in self.routes:
            if current and current != 'https://api.anthropic.com' and current != self.relay_url():
                raise ValueError('此設定目錄已使用其他轉送服務，未覆寫')
            self.routes[str(path)] = {'hadBaseURL': 'ANTHROPIC_BASE_URL' in env, 'oldBaseURL': current, 'managedBaseURL': self.relay_url()}
            atomic_json(self.directory / 'route-backups.json', self.routes)
        old_managed = self.routes[str(path)]['managedBaseURL']
        if current not in (old_managed, self.relay_url(), self.routes[str(path)].get('oldBaseURL')):
            raise ValueError('轉送設定已被其他程式更改，未覆寫')
        if current != self.relay_url():
            env['ANTHROPIC_BASE_URL'] = self.relay_url()
            atomic_json(path, data)
        self.routes[str(path)]['managedBaseURL'] = self.relay_url()
        atomic_json(self.directory / 'route-backups.json', self.routes)

    def restore_route(self, path_string):
        backup = self.routes[path_string]
        path = Path(path_string)
        data = read_json(path, {})
        env = data.get('env', {})
        if env.get('ANTHROPIC_BASE_URL') != backup['managedBaseURL']:
            return
        if backup['hadBaseURL']:
            env['ANTHROPIC_BASE_URL'] = backup['oldBaseURL']
        else:
            env.pop('ANTHROPIC_BASE_URL', None)
        atomic_json(path, data)

    def fetch_usage(self, account_id, allow_ui=False, retrying=False):
        now = time.time()
        with self.lock:
            snapshot = self.snapshots.setdefault(account_id, {})
            if snapshot.get('nextFetchAt', 0) > now:
                return
        try:
            credential = self.get_credential(account_id, allow_ui=allow_ui)
            connection = http.client.HTTPSConnection('api.anthropic.com', timeout=20)
            try:
                connection.request('GET', '/api/oauth/usage', headers={'Authorization': 'Bearer ' + credential['accessToken'], 'anthropic-beta': 'oauth-2025-04-20', 'Accept': 'application/json', 'User-Agent': 'ClaudeAccountPanel/1.0'})
                response = connection.getresponse()
                body = response.read(1024 * 1024)
                if response.status == 429:
                    try:
                        wait = max(60, min(3600, int(response.getheader('Retry-After', '300'))))
                    except ValueError:
                        wait = 300
                    with self.lock:
                        failures = snapshot.get('fetchFailures', 0) + 1
                        snapshot.update(nextFetchAt=now + max(wait, min(900, 60 * 2 ** min(failures, 4))), fetchFailures=failures, usageError='用量查詢暫時受限；稍後自動重試')
                    return
                if response.status == 401:
                    with self.lock:
                        self.credentials.pop(account_id, None)
                    if not retrying:
                        self.get_credential(account_id, force=True, refresh=True)
                        return self.fetch_usage(account_id, retrying=True)
                    raise ValueError('登入需要更新，請按重新登入')
                if response.status != 200:
                    raise ValueError(f'用量服務回傳 HTTP {response.status}')
                usage = normalize_usage(json.loads(body), now)
            finally:
                connection.close()
            with self.lock:
                # Do not replace headers observed during the in-flight fetch with older snapshots.
                for key, window in snapshot.get('usage', {}).items():
                    if window.get('observedAt', 0) > now:
                        usage[key] = window
                snapshot.update(usage=usage, lastUsageAt=now, usageError=None, nextFetchAt=now + self.config['pollSeconds'], fetchFailures=0)
                self.record_breaches(account_id)
                self.decide()
        except Exception as error:
            message = str(error) if isinstance(error, ValueError) else '暫時無法取得用量，稍後自動重試'
            with self.lock:
                snapshot.update(usageError=message, nextFetchAt=now + 90)
                if '登入' in message or '同步' in message:
                    snapshot.update(authStatus='needs-attention', authError=message)

    def record_breaches(self, account_id):
        account = self.account(account_id)
        for key, window in exceeded(self.config, account, self.snapshots[account_id].get('usage', {}), time.time()).items():
            self.reset_blocks.setdefault(account_id, {})[key] = window.get('resetsAt')
        self.persist_runtime()

    def decide(self):
        account_id, reason = choose_account(self.config, self.snapshots, self.reset_blocks)
        self.last_decision = reason
        if account_id != self.config.get('activeAccount'):
            previous = self.config.get('activeAccount')
            self.config['activeAccount'] = account_id
            self.save_config()
            self.event('switch', f'自動切換：{self.account(previous)["name"]} → {self.account(account_id)["name"]}', account_id)

    def ingest_headers(self, account_id, headers):
        now = time.time()
        with self.lock:
            snapshot = self.snapshots.setdefault(account_id, {})
            usage = snapshot.setdefault('usage', {})
            updated = False
            for key, suffix in (('five_hour', '5h'), ('seven_day', '7d')):
                value = headers.get('anthropic-ratelimit-unified-' + suffix + '-utilization')
                if value is None:
                    continue
                try:
                    percentage = float(value) * 100
                    reset = epoch(float(headers.get('anthropic-ratelimit-unified-' + suffix + '-reset', '0'))) or None
                    if not 0 <= percentage <= 100:
                        continue
                except ValueError:
                    continue
                usage[key] = {'usedPercentage': percentage, 'resetsAt': reset, 'observedAt': now, 'notStarted': False}
                updated = True
            if updated:
                snapshot.update(lastUsageAt=now, usageError=None)
                self.record_breaches(account_id)
                self.decide()

    def public_state(self):
        with self.lock:
            accounts = []
            for account in self.config['accounts']:
                item = copy.deepcopy(account)
                snapshot = self.snapshots.get(account['id'], {})
                info = self.account_info(account)
                item.update(email=info.get('email'), organization=info.get('organization'), authStatus=snapshot.get('authStatus', 'checking'), authError=snapshot.get('authError'), usage=copy.deepcopy(snapshot.get('usage', {})), lastUsageAt=snapshot.get('lastUsageAt'), usageError=snapshot.get('usageError'), wakeupRunning=snapshot.get('wakeupRunning', False), lastWakeup=snapshot.get('lastWakeup'), loginRunning=account['id'] in self.login_jobs)
                accounts.append(item)
            return {
                'schemaVersion': 1, 'mode': self.config['mode'],
                'activeAccount': self.config['activeAccount'], 'preferredAccount': self.config['preferredAccount'],
                'thresholdFiveHour': self.config['thresholdFiveHour'], 'thresholdSevenDay': self.config['thresholdSevenDay'],
                'returnAfterReset': self.config['returnAfterReset'], 'pollSeconds': self.config['pollSeconds'],
                'includeModelLimits': self.config.get('includeModelLimits', True),
                'accounts': accounts, 'events': self.events[-40:][::-1],
                'inflight': self.inflight, 'observedSessions': len(self.sessions),
                'lastDecision': self.last_decision, 'updatedAt': time.time(), 'refreshing': self.refreshing,
                'routingEnabled': self.config.get('routingEnabled', False),
                'schedulingEnabled': self.config.get('schedulingEnabled', False),
            }

    def request_refresh(self, account_id=None, allow_ui=False):
        def run():
            with self.lock:
                if self.refreshing:
                    return
                self.refreshing = True
                ids = [account_id] if account_id else [a['id'] for a in self.config['accounts'] if a['enabled']]
            try:
                for item in ids:
                    self.fetch_usage(item, allow_ui)
            finally:
                with self.lock:
                    self.refreshing = False
        threading.Thread(target=run, daemon=True).start()

    def wakeup(self, account_id, scheduled=False):
        with self.lock:
            account = copy.deepcopy(self.account(account_id))
            snapshot = self.snapshots.setdefault(account_id, {})
            if snapshot.get('wakeupRunning'):
                return
            window = snapshot.get('usage', {}).get('five_hour', {})
            if scheduled and account['wakeup']['skipActiveWindow'] and window.get('resetsAt', 0) and window['resetsAt'] > time.time():
                self.event('wakeup', '已有啟動的 5 小時時段，略過排程喚醒', account_id)
                return
            snapshot['wakeupRunning'] = True

        def run():
            success = False
            try:
                wake = account['wakeup']
                result = subprocess.run([self.claude, '--safe-mode', '-p', wake['prompt'], '--model', wake['model'], '--tools', '', '--strict-mcp-config', '--mcp-config', '{"mcpServers":{}}', '--no-session-persistence', '--settings', '{"env":{"ANTHROPIC_BASE_URL":"https://api.anthropic.com"}}'], cwd=str(self.directory), env=self.clean_env(account), capture_output=True, timeout=90, start_new_session=True)
                success = result.returncode == 0
            except (OSError, subprocess.TimeoutExpired):
                pass
            finally:
                with self.lock:
                    snapshot.update(wakeupRunning=False, lastWakeup={'time': time.time(), 'success': success})
                    snapshot['nextFetchAt'] = 0
                    self.credentials.pop(account_id, None)
                self.event('wakeup', '喚醒成功' if success else '喚醒失敗；請檢查登入與可用額度', account_id)
                self.fetch_usage(account_id)
        threading.Thread(target=run, daemon=True).start()

    def login(self, account_id):
        with self.lock:
            if account_id in self.login_jobs:
                return
            self.login_jobs.add(account_id)
            account = copy.deepcopy(self.account(account_id))

        def run():
            success = False
            try:
                process = subprocess.Popen([self.claude, 'auth', 'login', '--claudeai'], env=self.clean_env(account), cwd=str(self.directory), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
                try:
                    success = process.wait(timeout=300) == 0
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid, signal.SIGTERM)
                    process.wait(timeout=5)
            except (OSError, subprocess.TimeoutExpired):
                pass
            finally:
                with self.lock:
                    self.login_jobs.discard(account_id)
                    self.credentials.pop(account_id, None)
                    if success:
                        self.auth_sync_blocked.discard(account_id)
                    self.snapshots.setdefault(account_id, {})['nextFetchAt'] = 0
                self.event('login', '登入完成' if success else '登入未完成，可以重試', account_id)
                if success:
                    self.fetch_usage(account_id, allow_ui=True)
        threading.Thread(target=run, daemon=True).start()

    def action(self, data):
        action = data.get('action')
        with self.lock:
            if action == 'activate':
                if any(self.snapshots.get(a['id'], {}).get('authStatus') != 'ready' for a in self.config['accounts'] if a['enabled']):
                    raise ValueError('請先完成每個帳號的登入與同步')
                installed = []
                try:
                    for account in self.config['accounts']:
                        self.install_route(account)
                        installed.append(str((Path(account['configDir']) if account['configDir'] else Path.home() / '.claude') / 'settings.json'))
                except Exception:
                    for path in installed:
                        self.restore_route(path)
                    raise
                self.config['routingEnabled'] = True
                self.save_config()
                self.event('service', '已啟用全域切換；既有 session 將自動載入連線設定')
            elif action == 'deactivate':
                for path in self.routes:
                    self.restore_route(path)
                self.config['routingEnabled'] = False
                self.save_config()
                self.event('service', '已停用全域切換，還原各帳號原本連線')
            elif action == 'enable-scheduling':
                self.config['schedulingEnabled'] = True
                self.save_config()
                self.event('wakeup', '已啟用各帳號的獨立喚醒排程')
            elif action == 'select':
                account = self.account(data['accountId'])
                if not account['enabled']:
                    raise ValueError('此帳號已停用')
                self.config.update(mode='manual', activeAccount=account['id'])
                self.save_config()
                self.event('switch', '手動指定：' + account['name'], account['id'])
            elif action == 'auto':
                self.config['mode'] = 'auto'
                self.decide()
                self.save_config()
                self.event('mode', '已恢復自動切換')
            elif action == 'refresh':
                self.request_refresh()
            elif action == 'authorize':
                account = self.account(data['accountId'])
                self.snapshots.setdefault(account['id'], {})['nextFetchAt'] = 0
                self.request_refresh(account['id'], allow_ui=True)
            elif action == 'wakeup':
                self.wakeup(data['accountId'])
            elif action == 'login':
                self.login(data['accountId'])
            elif action == 'rules':
                preferred = self.account(data['preferredAccount'])
                if not preferred['enabled']:
                    raise ValueError('優先帳號必須啟用')
                changes = {}
                for field in ('thresholdFiveHour', 'thresholdSevenDay'):
                    value = data[field]
                    if type(value) is not int or not 1 <= value <= 100:
                        raise ValueError('門檻必須為 1–100%')
                    changes[field] = value
                if type(data['pollSeconds']) is not int or not 30 <= data['pollSeconds'] <= 600:
                    raise ValueError('更新間隔必須為 30–600 秒')
                self.config.update(changes)
                self.config.update(preferredAccount=preferred['id'], returnAfterReset=bool(data['returnAfterReset']), pollSeconds=data['pollSeconds'], includeModelLimits=bool(data.get('includeModelLimits', True)))
                self.decide()
                self.save_config()
                self.event('settings', '已更新自動切換規則')
            elif action == 'save-account':
                account = self.account(data['accountId'])
                name = str(data.get('name', '')).strip()
                if not name or len(name) > 80:
                    raise ValueError('帳號名稱長度需為 1–80 字')
                times = data['times']
                if not isinstance(times, list) or len(times) > 24 or any(not isinstance(x, str) or not re.fullmatch(r'(?:[01][0-9]|2[0-3]):[0-5][0-9]', x) for x in times):
                    raise ValueError('喚醒時間請使用 HH:mm 格式')
                days = data['weekdays']
                if not isinstance(days, list) or any(type(x) is not int or not 0 <= x <= 6 for x in days):
                    raise ValueError('星期設定無效')
                for field in ('thresholdFiveHour', 'thresholdSevenDay'):
                    value = data.get(field)
                    if value is not None and (type(value) is not int or not 1 <= value <= 100):
                        raise ValueError('帳號門檻必須為 1–100%')
                model = str(data.get('model', 'haiku')).strip()
                prompt = str(data.get('prompt', 'Reply only OK.')).strip()
                if not model or len(model) > 100 or not prompt or len(prompt) > 2000:
                    raise ValueError('喚醒模型或訊息格式無效')
                account.update(name=name, priority=int(data.get('priority', account['priority'])), thresholdFiveHour=data.get('thresholdFiveHour'), thresholdSevenDay=data.get('thresholdSevenDay'))
                account['wakeup'].update(enabled=bool(data['wakeupEnabled']), times=sorted(set(times)), weekdays=sorted(set(days)), skipActiveWindow=bool(data['skipActiveWindow']), model=model, prompt=prompt)
                self.save_config()
                self.event('settings', '已更新帳號與喚醒設定', account['id'])
            elif action == 'add-account':
                name = str(data.get('name', '')).strip()
                if not name or len(name) > 80:
                    raise ValueError('請輸入帳號名稱')
                account_id = 'account-' + secrets.token_hex(6)
                directory = self.directory / 'profiles' / account_id
                directory.mkdir(mode=0o700, parents=True)
                account = {'id': account_id, 'name': name, 'configDir': str(directory), 'enabled': True, 'priority': len(self.config['accounts']), 'thresholdFiveHour': None, 'thresholdSevenDay': None, 'wakeup': {'enabled': False, 'times': ['05:00', '10:00', '15:00'], 'weekdays': list(range(7)), 'skipActiveWindow': True, 'model': 'haiku', 'prompt': 'Reply only OK.'}}
                if self.config.get('routingEnabled', False):
                    self.install_route(account)
                self.config['accounts'].append(account)
                self.save_config()
                self.event('account', '已新增帳號；正在開啟瀏覽器登入', account_id)
                self.login(account_id)
            elif action == 'remove-account':
                account = self.account(data['accountId'])
                if account['id'] == self.config['activeAccount'] or len(self.config['accounts']) < 2 or self.inflight:
                    raise ValueError('請先切換到其他帳號，並等待進行中的回覆結束')
                if account['id'] in self.login_jobs or self.snapshots.get(account['id'], {}).get('wakeupRunning'):
                    raise ValueError('登入或喚醒進行中，請稍後再移除')
                path = str((Path(account['configDir']) if account['configDir'] else Path.home() / '.claude') / 'settings.json')
                if path in self.routes:
                    self.restore_route(path)
                self.config['accounts'] = [a for a in self.config['accounts'] if a['id'] != account['id']]
                if self.config['preferredAccount'] == account['id']:
                    self.config['preferredAccount'] = self.config['activeAccount']
                self.credentials.pop(account['id'], None)
                self.save_config()
                self.event('account', '已移除帳號管理，保留原本登入與對話')
            else:
                raise ValueError('不支援的操作')
        return self.public_state()

    def start_workers(self):
        def loop():
            while not self.stopping.is_set():
                self.request_refresh()
                local = dt.datetime.now()
                minute = local.strftime('%H:%M')
                day = local.strftime('%Y-%m-%d')
                with self.lock:
                    accounts = copy.deepcopy(self.config['accounts'])
                    self.sessions = {k: v for k, v in self.sessions.items() if time.time() - v < 86400}
                for account in accounts:
                    wake = account['wakeup']
                    stamp = day + ' ' + minute
                    if self.config.get('schedulingEnabled', False) and account['enabled'] and wake['enabled'] and minute in wake['times'] and local.weekday() in wake['weekdays'] and self.wake_stamps.get(account['id']) != stamp:
                        with self.lock:
                            self.wake_stamps[account['id']] = stamp
                            self.persist_runtime()
                        self.wakeup(account['id'], scheduled=True)
                self.stopping.wait(10)
        threading.Thread(target=loop, daemon=True).start()


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def handle_error(self, request, client_address):
        # No exception repr, URL, headers, or request bodies in logs.
        print('A local request ended unexpectedly.', file=sys.stderr, flush=True)


class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, *args):
        pass

    @property
    def controller(self):
        return self.server.controller

    def json_response(self, status, data):
        body = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Connection', 'close')
        self.end_headers()
        self.close_connection = True
        if self.command != 'HEAD':
            self.wfile.write(body)

    def control_authorized(self):
        expected = 'Bearer ' + self.controller.config['controlToken']
        host = self.headers.get('Host', '')
        return host in (f'127.0.0.1:{self.controller.port}', f'localhost:{self.controller.port}') and not self.headers.get('Origin') and hmac.compare_digest(self.headers.get('Authorization', ''), expected)

    def read_body(self):
        if self.headers.get('Transfer-Encoding', '').lower() == 'chunked':
            parts = []
            length = 0
            while True:
                chunk_size = int(self.rfile.readline(128).split(b';')[0].strip(), 16)
                if chunk_size < 0 or length + chunk_size > MAX_BODY:
                    raise ValueError('請求過大')
                if not chunk_size:
                    while self.rfile.readline(8192).strip():
                        pass
                    break
                part = self.rfile.read(chunk_size)
                if len(part) != chunk_size or self.rfile.read(2) != b'\r\n':
                    raise ValueError('請求格式錯誤')
                parts.append(part)
                length += chunk_size
            return b''.join(parts)
        length = int(self.headers.get('Content-Length', '0'))
        if not 0 <= length <= MAX_BODY:
            raise ValueError('請求過大')
        body = self.rfile.read(length)
        if len(body) != length:
            raise ValueError('請求未完整傳送')
        return body

    def do_GET(self):
        if self.path == '/state' and self.control_authorized():
            self.json_response(200, self.controller.public_state())
        else:
            self.relay()

    def do_HEAD(self):
        self.relay()

    def do_POST(self):
        capture_prefix = '/capture/' + self.controller.config['relayToken'] + '/'
        if self.path.startswith(capture_prefix):
            self.capture_login(capture_prefix)
            return
        if self.path == '/action':
            if not self.control_authorized():
                self.json_response(403, {'error': 'Unauthorized local request'})
                return
            try:
                body = self.read_body()
                if len(body) > 100000:
                    raise ValueError('設定過大')
                self.json_response(200, self.controller.action(json.loads(body)))
            except ValueError as error:
                self.json_response(400, {'error': str(error)})
            except (KeyError, TypeError):
                self.json_response(400, {'error': '設定無效，請檢查名稱、時間與門檻'})
            return
        self.relay()

    def capture_login(self, prefix):
        account_id, _, path = self.path[len(prefix):].partition('/')
        with self.controller.lock:
            pending = self.controller.pending_captures.get(account_id)
        if pending is None or not path.startswith('v1/messages') or path.startswith('v1/messages/count_tokens'):
            self.json_response(404, {'error': 'No pending login synchronization'})
            return
        try:
            self.read_body()
        except (OSError, ValueError):
            self.json_response(400, {'error': 'Invalid local synchronization request'})
            return
        token = self.headers.get('Authorization', '')
        if not token.startswith('Bearer ') or len(token) < 20:
            self.json_response(401, {'type': 'error', 'error': {'type': 'authentication_error', 'message': 'A Claude subscription login is required.'}})
            return
        if pending['refresh'] and not pending['challenged']:
            pending['challenged'] = True
            self.json_response(401, {'type': 'error', 'error': {'type': 'authentication_error', 'message': 'OAuth token has expired. Please refresh your access token.'}})
            return
        pending['credential'] = {'accessToken': token[len('Bearer '):], 'readAt': time.time(), 'expiresAt': time.time() + 6 * 3600}
        pending['event'].set()
        # Intentionally end the bootstrap without making an inference request or pretending one succeeded.
        self.json_response(400, {'type': 'error', 'error': {'type': 'invalid_request_error', 'message': 'Local login synchronization completed; no model request was submitted.'}})

    def relay(self):
        controller = self.controller
        prefix = '/relay/' + controller.config['relayToken']
        if not (self.path.startswith(prefix + '/') or self.path.startswith(prefix + '?')):
            self.json_response(404, {'error': 'Not found'})
            return
        path = self.path[len(prefix):]
        parsed = urllib.parse.urlsplit(path)
        if parsed.netloc or parsed.scheme or not parsed.path.startswith(('/v1/', '/api/')) or '..' in parsed.path.split('/'):
            self.json_response(403, {'error': 'Unsupported upstream path'})
            return
        try:
            body = self.read_body() if self.command == 'POST' else None
        except (ValueError, OSError):
            self.json_response(400, {'error': {'type': 'invalid_request_error', 'message': 'Invalid local request'}})
            return
        if parsed.path == '/api/hello':
            self.json_response(200, {})
            return
        with controller.lock:
            controller.decide()
            account_id = controller.config['activeAccount']
            if controller.config['mode'] == 'auto' and exceeded(controller.config, controller.account(account_id), controller.snapshots.get(account_id, {}).get('usage', {}), time.time()) and controller.last_decision == 'no-known-capacity':
                self.json_response(429, {'type': 'error', 'error': {'type': 'rate_limit_error', 'message': '所有已確認可用的帳號都已達切換門檻。請等待 reset，或從 Claude Accounts 面板手動指定帳號。'}})
                return
            controller.inflight += 1
            session = self.headers.get('x-claude-code-session-id')
            if session:
                controller.sessions[hashlib.sha256(session.encode()).hexdigest()[:16]] = time.time()
        started_response = False
        connection = None
        try:
            for attempt in range(2):
                account = copy.deepcopy(controller.account(account_id))
                credential = controller.get_credential(account_id)
                info = controller.account_info(account)
                infos = [controller.account_info(a) for a in controller.config['accounts']]
                outgoing = rewrite_metadata(body, self.headers, info, infos) if body else None
                headers = {k: v for k, v in self.headers.items() if k.lower() not in HOP_HEADERS | {'authorization', 'x-api-key', 'accept-encoding'}}
                headers['Authorization'] = 'Bearer ' + credential['accessToken']
                headers['Accept-Encoding'] = 'identity'
                for key in list(headers):
                    if 'organization' in key.lower() and info.get('organizationUuid'):
                        for source in infos:
                            if source.get('organizationUuid'):
                                headers[key] = headers[key].replace(source['organizationUuid'], info['organizationUuid'])
                beta = headers.get('anthropic-beta', headers.get('Anthropic-Beta', ''))
                if 'oauth-2025-04-20' not in beta:
                    headers['anthropic-beta'] = (beta + ',' if beta else '') + 'oauth-2025-04-20'
                connection = http.client.HTTPSConnection('api.anthropic.com', timeout=600)
                connection.request(self.command, path, body=outgoing, headers=headers)
                response = connection.getresponse()
                with controller.lock:
                    controller.snapshots.setdefault(account_id, {}).update(lastRequestAt=time.time(), lastHTTPStatus=response.status)
                controller.ingest_headers(account_id, response.headers)
                if response.status in (401, 429) and attempt == 0 and controller.config['mode'] == 'auto':
                    with controller.lock:
                        snapshot = controller.snapshots.setdefault(account_id, {})
                        snapshot['blockedUntil'] = time.time() + 60
                        if response.status == 401:
                            snapshot['authStatus'] = 'needs-attention'
                            controller.credentials.pop(account_id, None)
                        controller.decide()
                        next_id = controller.config['activeAccount']
                    if next_id != account_id:
                        response.read(1024 * 1024)
                        connection.close()
                        connection = None
                        account_id = next_id
                        continue
                self.send_response(response.status)
                for key, value in response.getheaders():
                    if key.lower() not in HOP_HEADERS:
                        self.send_header(key, value)
                self.send_header('Connection', 'close')
                self.end_headers()
                self.close_connection = True
                started_response = True
                if self.command != 'HEAD':
                    while True:
                        chunk = response.read1(32768)
                        if not chunk:
                            break
                        self.wfile.write(chunk)
                        self.wfile.flush()
                break
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as error:
            if not started_response:
                message = str(error) if isinstance(error, ValueError) else '本機帳號轉送暫時無法連線；請查看 Claude Accounts 面板'
                self.json_response(503, {'type': 'error', 'error': {'type': 'api_error', 'message': message}})
        finally:
            if connection:
                connection.close()
            with controller.lock:
                controller.inflight -= 1


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--data-dir', required=True)
    parser.add_argument('--app-executable', required=True)
    parser.add_argument('--claude-path', required=True)
    args = parser.parse_args()
    os.umask(0o077)
    controller = Controller(args.data_dir, args.app_executable, args.claude_path)
    server = Server(('127.0.0.1', controller.port), Handler)
    server.controller = controller
    controller.port = server.server_port
    controller.config['port'] = server.server_port
    controller.save_config()
    atomic_json(controller.directory / 'connection.json', {'port': server.server_port, 'controlToken': controller.config['controlToken']})
    if controller.config.get('routingEnabled', False):
        for account in controller.config['accounts']:
            controller.install_route(account)
    controller.start_workers()
    controller.event('service', '帳號控制服務已啟動；用量每分鐘更新，模型回覆標頭即時更新')
    try:
        server.serve_forever(poll_interval=0.5)
    finally:
        controller.stopping.set()
        server.server_close()


if __name__ == '__main__':
    main()
