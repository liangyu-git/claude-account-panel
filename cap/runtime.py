"""Bounded orchestration for profiles, routing rules, observations and wakeups."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import copy
import hashlib
import http.client
import json
import os
from pathlib import Path
import secrets
import subprocess
import tempfile
import threading
import time

from .auth import AuthBroker, AuthError, clean_environment, profile_identity, stop_process
from .config_store import ConfigurationStore, RevisionConflict
from .configuration import new_account
from .discovery import discover_profiles
from .statusline import StatusLines
from .rules import RuleState, account_status, apply_decision, combined_usage, decide, effective_account, observe, principal_key
from .scheduling import WakeupClaims, due_slot
from .storage import SettingsRoutes, StorageConflict, atomic_json, private_directory, read_json
from .usage import header_observations, merge_observations, next_query, normalize_usage, query_backoff, query_spacing, MAX_SPACING, retry_after_seconds, window_state


# A drain lets current replies finish before an upgrade stops the service.
DRAIN_LEASE = 15  # An abandoned upgrade stops renewing, and routing returns by itself.
DRAIN_CLOSE_AFTER = 480  # Refuse new requests late in the wait; clients retry for a few minutes.


# After a restart, keep the selected account while its known login is confirmed again.
LOGIN_GRACE = 30


class JobPool:
    """No unbounded executor queue; duplicate or excess work is retried by the next tick."""
    def __init__(self, workers, capacity):
        self.executor = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="cap-job")
        self.capacity = capacity
        self.lock = threading.Lock()
        self.pending = set()
        self.closed = False

    def submit(self, key, function):
        with self.lock:
            if self.closed or key in self.pending or len(self.pending) >= self.capacity: return False
            self.pending.add(key)
        def run():
            try: function()
            finally:
                with self.lock: self.pending.discard(key)
        try: self.executor.submit(run)
        except RuntimeError:
            with self.lock: self.pending.discard(key)
            return False
        return True

    def close(self):
        with self.lock: self.closed = True
        self.executor.shutdown(wait=True, cancel_futures=False)


def local_metadata(account, home):
    path = Path(account["configDir"]) / ".claude.json" if account["configDir"] else home / ".claude.json"
    try:
        raw = read_json(path, {})
        data = raw.get("oauthAccount", {})
        if not isinstance(data, dict): return {}
        return {key: data.get(source) for key, source in (
            ("accountUuid", "accountUuid"), ("organizationUuid", "organizationUuid"),
            ("email", "emailAddress"), ("organization", "organizationName")) if isinstance(data.get(source), str)}
    except (OSError, ValueError, AttributeError): return {}


def fetch_usage(token):
    connection = http.client.HTTPSConnection("api.anthropic.com", timeout=20)
    try:
        connection.request("GET", "/api/oauth/usage", headers={"Authorization": "Bearer " + token,
            "anthropic-beta": "oauth-2025-04-20", "Accept": "application/json", "User-Agent": "ClaudeAccountPanel/0.3.7"})
        response = connection.getresponse()
        body = response.read(1024 * 1024 + 1)
        if len(body) > 1024 * 1024: raise ValueError("Oversized usage response.")
        return response.status, dict(response.headers), json.loads(body) if response.status == 200 else None
    finally: connection.close()


class Runtime:
    def __init__(self, directory, claude, user_home=None, clock=time.time, usage_fetcher=fetch_usage, broker_factory=AuthBroker):
        self.directory = private_directory(directory)
        self.home = Path(user_home or Path.home())
        self.clock, self.claude, self.usage_fetcher = clock, claude, usage_fetcher
        self.settings = ConfigurationStore(self.directory, self.home)
        self.config = self.settings.snapshot()
        self.lock = threading.RLock()
        self.edits = threading.Lock()
        self.stopping = threading.Event()
        self.routes = SettingsRoutes(self.directory, self.home)
        self.statuslines = StatusLines(self.directory, self.home)
        self.statusline_error = False
        self.discovery_environment = {} if user_home is not None else None
        self.discovered_profiles = discover_profiles(self.home, self.discovery_environment)
        self.claims = WakeupClaims(self.directory)
        recovered = self.routes.recover_incomplete_transaction()
        persisted = read_json(self.directory / "runtime-state.json", {})
        self.rule_state = RuleState.from_dict(persisted.get("rules", {}))
        self.bindings = persisted.get("bindings", {})
        self.snapshots = persisted.get("snapshots", {})
        for account_id, snapshot in self.snapshots.items():
            snapshot.update(authStatus=snapshot.get("authCode") or "unknown", wakeupRunning=False, loginRunning=False, queryRunning=False)
            if account_id in self.bindings and not snapshot.get("authCode"): snapshot["verifyUntil"] = clock() + LOGIN_GRACE
        self.events = read_json(self.directory / "events.json", [])[-100:]
        self.generations = {a["id"]: 0 for a in self.config["accounts"]}
        self.jobs = JobPool(4, 12)
        self.wake_jobs = JobPool(4, 4)
        self.auth_jobs = JobPool(2, 4)
        self.wake_running = set()
        self.processes = set()
        self.port = self.relay_port = 0
        self.inflight = 0
        self.sessions = {}
        self.drain_started = self.drain_renewed = None
        self.drain_closed = False
        self.sequence = 0
        self.service_id = secrets.token_hex(12)
        self.restore_error = False
        self.last_decision = None
        self.broker = broker_factory(self.directory, claude, lambda: f"http://127.0.0.1:{self.port}",
                                     lambda a: local_metadata(a, self.home), clock=clock)
        if recovered:
            self.config = self.settings.update(lambda c: c.update(routingEnabled=False))
        self._decide_locked()

    def _persist_locked(self):
        safe = {}
        for account in self.config["accounts"]:
            raw = self.snapshots.get(account["id"], {})
            safe[account["id"]] = {key: copy.deepcopy(raw[key]) for key in (
                "usage", "lastUsageAt", "nextFetchAt", "queryFailures", "queryStatus", "querySpacing", "limitedAt", "lastWakeup", "authCode") if key in raw}
        atomic_json(self.directory / "runtime-state.json", {"rules": self.rule_state.as_dict(), "bindings": self.bindings, "snapshots": safe})

    def _event_locked(self, kind, message, account_id=None):
        self.sequence += 1
        self.events.append({"id": secrets.token_hex(8), "time": self.clock(), "kind": kind,
                            "message": message, "accountId": account_id})
        self.events = self.events[-100:]
        atomic_json(self.directory / "events.json", self.events)

    def _account_locked(self, account_id):
        for account in self.config["accounts"]:
            if account["id"] == account_id: return copy.deepcopy(account)
        raise ValueError("The account no longer exists.")

    def _capture(self, account_id):
        with self.lock: return self._account_locked(account_id), self.generations.get(account_id)

    def _current_locked(self, account, generation):
        return not self.stopping.is_set() and self.generations.get(account["id"]) == generation and any(
            a["id"] == account["id"] and a["configDir"] == account["configDir"] and a["enabled"] for a in self.config["accounts"])

    def _decide_locked(self):
        now = self.clock()
        observe(self.config, self.snapshots, self.rule_state, now)
        decision = decide(self.config, self.snapshots, self.rule_state, now)
        if apply_decision(self.rule_state, decision, now):
            self._event_locked("switch", decision.reason, decision.account_id)
            self._persist_locked()
        self.last_decision = decision
        try: self.statuslines.display(self.config, decision, self.route_url, now)
        except (OSError, ValueError): self.statusline_error = True
        self.sequence += 1
        return decision

    def acquire(self, account_id, force=False, refresh=False):
        account, generation = self._capture(account_id)
        if not account["enabled"]: raise AuthError("disabled", "This account is disabled.")
        try:
            session = self.broker.acquire(account, force=force, refresh=refresh)
            with self.lock:
                if not self._current_locked(account, generation): raise AuthError("profile-changed", "The profile changed while login was synchronizing.")
                snapshot = self.snapshots.setdefault(account_id, {})
                if self.bindings.get(account_id, session.principal) != session.principal:
                    snapshot.update(authStatus="identity-changed", authError="Review the changed account identity before routing conversations.",
                                    pendingPrincipal=session.principal, pendingEmail=session.email, pendingOrganization=session.organization)
                    self.broker.invalidate(account_id, pause=True)
                    raise AuthError("identity-changed", snapshot["authError"])
                self.bindings[account_id] = session.principal
                snapshot.update(principal=session.principal, email=session.email, organization=session.organization,
                                authStatus="ready", authError=None, authCode=None)
                for key in ("pendingPrincipal", "pendingEmail", "pendingOrganization"): snapshot.pop(key, None)
                self._persist_locked()
            return session
        except AuthError as error:
            with self.lock:
                if self._current_locked(account, generation):
                    snapshot = self.snapshots.setdefault(account_id, {})
                    changed = snapshot.get("authCode") != error.code
                    snapshot.update(authStatus=error.code, authCode=error.code, authError=str(error))
                    if error.code not in ("sync-busy", "profile-unavailable", "profile-cooldown"): snapshot.pop("verifyUntil", None)
                    if changed: self._event_locked("auth", error.code, account_id)
                    self._decide_locked()
                    self._persist_locked()
            raise

    def _routed(self, config):
        return [a for a in config["accounts"] if a["enabled"] and a["routeSessions"]] if config["routingEnabled"] else []

    def route_url(self, account):
        return f"http://127.0.0.1:{self.relay_port}/relay/{self.config['relayToken']}/{account['id']}"

    def configure_ports(self, control, relay):
        self.port, self.relay_port = control, relay
        try:
            desired = self._routed(self.config)
            wanted_paths = {str(self.routes.settings_path(a)) for a in desired}
            extras = [{"configDir":str(Path(path).parent)} for path in self.routes.records if path not in wanted_paths]
            # Also resolves a crash after profile writes but before the configuration commit.
            if desired: self.routes.apply(desired, self.route_url)
            self.routes.restore(extras)
        except (OSError, ValueError):
            self.config = self.settings.update(lambda c: c.update(routingEnabled=False))
            try: self.routes.restore()
            except (OSError, ValueError): self.restore_error = True
        try: self.statuslines.reconcile([a for a in self.config['accounts'] if a['statusLineEnabled']])
        except (OSError, ValueError): self.statusline_error = True
        self._decide_locked()
        atomic_json(self.directory / "connection.json", {"port": control, "relayPort": relay, "controlToken": self.config["controlToken"], "pid": os.getpid(), "serviceId":self.service_id})

    def _routes_before_commit(self, current, candidate):
        old, new = self._routed(current), self._routed(candidate)
        signature = lambda rows: {(a["id"], a["configDir"]) for a in rows}
        old_lines = [a for a in current['accounts'] if a['statusLineEnabled']]
        new_lines = [a for a in candidate['accounts'] if a['statusLineEnabled']]
        if signature(old) == signature(new) and signature(old_lines) == signature(new_lines): return None
        # Preflight the complete target before replacing any profile's gateway.
        for account in new: self.routes._plan(account, self.route_url(account))
        self.statuslines.preflight(new_lines)
        removed = [a for a in old if (a["id"], a["configDir"]) not in signature(new)]
        def undo():
            pending = False
            for operation in (lambda: self.statuslines.reconcile(old_lines),
                              lambda: self.routes.restore([a for a in new if (a['id'], a['configDir']) not in signature(old)]),
                              lambda: self.routes.apply(old, self.route_url)):
                try: operation()
                except (OSError, ValueError): pending = True
            if pending:
                self.restore_error = True
                raise StorageConflict('Some settings could not be restored. Keep the private app data and retry before uninstalling.')
        try:
            self.routes.apply(new, self.route_url)
            self.routes.restore(removed)
            self.statuslines.reconcile(new_lines)
            self.statusline_error = False
        except Exception:
            undo()
            raise
        return undo

    def _commit(self, mutate, revision):
        with self.edits:
            value = self.settings.update(mutate, revision, before_commit=self._routes_before_commit)
            with self.lock:
                previous = {a["id"]: a for a in self.config["accounts"]}
                for a in value["accounts"]:
                    old = previous.pop(a["id"], None)
                    if old is None or old["configDir"] != a["configDir"] or old["enabled"] != a["enabled"]:
                        self.generations[a["id"]] = self.generations.get(a["id"], -1) + 1
                        self.snapshots.pop(a["id"], None)
                        self.broker.invalidate(a["id"])
                        if old and old["configDir"] != a["configDir"]: self.bindings.pop(a["id"], None)
                for account_id in previous:
                    self.generations[account_id] = self.generations.get(account_id, 0) + 1
                    self.snapshots.pop(account_id, None)
                    self.bindings.pop(account_id, None)
                    self.broker.invalidate(account_id, pause=True)
                self.config = value
                self._decide_locked()
                self._persist_locked()

    def action(self, body):
        if not isinstance(body, dict) or not isinstance(body.get("action"), str): raise ValueError("Choose a valid action.")
        action = body["action"]
        account_id = body.get("accountId")
        if action == "drain": return self.drain()
        if action == 'discover-profiles':
            self.discovered_profiles = discover_profiles(self.home, self.discovery_environment)
            return self.public_state()
        if action in ("refresh", "authorize", "accept-identity", "wakeup", "login"):
            with self.lock:
                rows = [self._account_locked(account_id)] if account_id else copy.deepcopy(self.config["accounts"])
            if action != "refresh" and len(rows) != 1: raise ValueError("Choose one account.")
            if action == "accept-identity":
                with self.lock:
                    if self.snapshots.get(account_id, {}).get("authStatus") != "identity-changed": raise ValueError("There is no changed identity to accept.")
                    pending = self.snapshots[account_id].get("pendingPrincipal")
                    if not pending or body.get("expectedPrincipal") != pending: raise ValueError("The login changed again. Reload its identity before accepting it.")
                    self.bindings[account_id] = pending
                    self._persist_locked()
            for account in rows:
                if action == "wakeup": self.queue_wakeup(account["id"])
                elif action == "login": self.queue_login(account["id"])
                else:
                    force = action in ("authorize", "accept-identity")
                    self.jobs.submit("query:" + account["id"], lambda a=account, f=force: self.query(a["id"], force_auth=f))
            return self.public_state()
        revision = body.get("ifRevision")
        if type(revision) is not int: raise ValueError("A settings revision is required. Reload and retry.")
        def mutate(config):
            if action == "update-config":
                settings = body.get("settings")
                allowed = (set(config) - {"schemaVersion", "revision", "port", "controlToken", "relayToken"}) | {"accountOrder"}
                if not isinstance(settings, dict) or set(settings) - allowed: raise ValueError("Unsupported settings fields.")
                changes = copy.deepcopy(settings)
                order = changes.pop("accountOrder", None)
                if "accountOrder" in settings:
                    ids = {a["id"] for a in config["accounts"]}
                    if not isinstance(order, list) or any(not isinstance(i, str) for i in order) or len(order) != len(ids) or set(order) != ids:
                        raise ValueError("Account order must list every current account exactly once. Reload before retrying.")
                    if "accounts" in changes: raise ValueError("Save account edits separately from an account reorder.")
                    positions = {identity:index for index,identity in enumerate(order)}
                    for account in config["accounts"]: account["priority"] = positions[account["id"]]
                config.update(changes)
            elif action == "use":
                config.update(mode="manual", activeAccount=account_id)
            elif action == "auto": config["mode"] = "auto"
            elif action == "activate":
                if not any(a["routeSessions"] and a["enabled"] for a in config["accounts"]):
                    raise ValueError("Choose the profiles whose sessions may use the shared active account first.")
                config["routingEnabled"] = True
            elif action == "deactivate": config["routingEnabled"] = False
            elif action == "add-account":
                name = body.get("name")
                identity = "account-" + secrets.token_hex(5)
                directory = body.get("configDir", str(self.home / ".claude-account-panel/profiles" / identity))
                if config.get("returnPolicy") == "priority":
                    for index, row in enumerate(sorted(config["accounts"], key=lambda a:(a["priority"],a["id"]))): row["priority"] = index
                config["accounts"].append(new_account(identity, name if isinstance(name, str) else "", directory,
                                                     min(1000, max((a["priority"] for a in config["accounts"]), default=-1)+1)))
                if not config["preferredAccount"]: config["preferredAccount"] = identity
            elif action == "remove-account":
                if not any(a["id"] == account_id for a in config["accounts"]): raise ValueError("The account no longer exists.")
                config["accounts"] = [a for a in config["accounts"] if a["id"] != account_id]
                enabled = sorted((a for a in config["accounts"] if a["enabled"]), key=lambda a: (a["priority"], a["id"]))
                fallback = enabled[0]["id"] if enabled else (config["accounts"][0]["id"] if config["accounts"] else "")
                if config["preferredAccount"] == account_id: config["preferredAccount"] = fallback
                if config["activeAccount"] == account_id: config.update(mode="auto", activeAccount="")
                if not enabled: config.update(routingEnabled=False, mode="auto", activeAccount="")
            else: raise ValueError("Unsupported action.")
            if config.get("returnPolicy") == "priority":
                enabled = sorted((a for a in config["accounts"] if a["enabled"]), key=lambda a:(a["priority"],a["id"]))
                config["preferredAccount"] = enabled[0]["id"] if enabled else (config["accounts"][0]["id"] if config["accounts"] else "")
        self._commit(mutate, revision)
        return self.public_state()

    def query(self, account_id, force_auth=False):
        try: account, generation = self._capture(account_id)
        except ValueError: return
        with self.lock:
            snapshot = self.snapshots.setdefault(account_id, {})
            cooling = snapshot.get("nextFetchAt", 0) > self.clock()
            if not account["enabled"] or (not force_auth and cooling): return
            snapshot["queryRunning"] = True
        try:
            session = self.acquire(account_id, force=force_auth)
            if cooling: return  # Syncing a login never bypasses the separate usage-query backoff.
            started = self.clock()
            status, headers, data = self.usage_fetcher(session.token)
            if status == 401:
                self.broker.invalidate(account_id)
                session = self.acquire(account_id, force=True, refresh=True)
                status, headers, data = self.usage_fetcher(session.token)
            observations = normalize_usage(data, started) if status == 200 else None
            with self.lock:
                if not self._current_locked(account, generation): return
                snapshot = self.snapshots.setdefault(account_id, {})
                if status == 200:
                    usage, now, poll = merge_observations(snapshot.get("usage", {}), observations), self.clock(), self.config["pollSeconds"]
                    snapshot.update(usage=usage, lastUsageAt=started,
                                    nextFetchAt=next_query(usage, query_spacing(snapshot, poll, now), poll, now), queryFailures=0, queryStatus="current", usageError=None)
                elif status == 401:
                    self.broker.invalidate(account_id, pause=True)
                    snapshot.update(authStatus="login-required", authCode="login-required", queryStatus="login-required",
                                    usageError="Sign in or sync this profile again.", nextFetchAt=self.clock() + 300)
                else:
                    failures = snapshot.get("queryFailures", 0) + 1
                    delay = query_backoff(headers, failures, self.config["pollSeconds"], self.clock())
                    if status == 429:
                        spacing = query_spacing(snapshot, self.config["pollSeconds"], self.clock())
                        snapshot.update(querySpacing=max(spacing, min(MAX_SPACING, spacing * 2)), limitedAt=self.clock())
                    snapshot.update(queryFailures=failures, queryStatus="query-cooldown" if status == 429 else "query-unavailable",
                                    usageError="Usage lookup is temporarily rate limited." if status == 429 else "Usage lookup is temporarily unavailable.",
                                    nextFetchAt=self.clock() + delay)
                self._decide_locked()
                self._persist_locked()
        except AuthError as error:
            if error.code in ("profile-unavailable", "profile-cooldown", "sync-busy"):
                with self.lock:
                    if self._current_locked(account, generation):
                        self.snapshots.setdefault(account_id, {})["nextFetchAt"] = self.clock() + 60
        except (OSError, ValueError, http.client.HTTPException):
            with self.lock:
                if self._current_locked(account, generation):
                    snapshot = self.snapshots.setdefault(account_id, {})
                    failures = snapshot.get("queryFailures", 0) + 1
                    snapshot.update(queryStatus="query-unavailable", queryFailures=failures, usageError="Usage lookup failed; the last observation was kept.",
                                    nextFetchAt=self.clock() + query_backoff({}, failures, self.config["pollSeconds"], self.clock()))
        finally:
            with self.lock:
                if self._current_locked(account, generation): self.snapshots.setdefault(account_id, {})["queryRunning"] = False

    def ingest_headers(self, account_id, headers):
        observations = header_observations(headers, self.clock())
        with self.lock:
            if not any(a["id"] == account_id for a in self.config["accounts"]): return
            snapshot = self.snapshots.setdefault(account_id, {})
            if observations:
                snapshot.update(usage=merge_observations(snapshot.get("usage", {}), observations), lastUsageAt=self.clock())
                self._decide_locked()
                self._persist_locked()

    def reject(self, account_id, status, headers):
        with self.lock:
            snapshot = self.snapshots.setdefault(account_id, {})
            if status == 401:
                self.broker.invalidate(account_id, pause=True)
                snapshot.update(authStatus="login-required", authCode="login-required")
            elif status == 429:
                key = principal_key(account_id, snapshot)
                self.rule_state.provider_pauses[key] = self.clock() + max(30, retry_after_seconds(headers.get("Retry-After"), self.clock()) or 60)
            self._decide_locked()
            self._persist_locked()

    def select(self, excluded_profiles=(), excluded_principals=(), policy=None):
        with self.lock:
            if self.stopping.is_set() or not self.config["routingEnabled"]: raise ValueError("Shared routing is disabled.")
            if policy is not None and policy["revision"] != self.config["revision"]: raise ValueError("Routing settings changed during this request. Retry explicitly.")
            self._decide_locked()
            decision = decide(self.config, self.snapshots, self.rule_state, self.clock(), excluded_profiles, excluded_principals)
            if decision.blocked: raise ValueError(decision.reason)
            return self._account_locked(decision.account_id), copy.deepcopy(self.config)

    def drain(self):
        """Send new requests directly and report when nothing would be cut off by stopping.

        Restored routes move sessions away; a session still using the old route is served until
        the last reply ends. Closing happens under the same lock that admits requests, so no
        reply can start between the idle check and the stop.
        """
        with self.edits:
            if self.drain_started is None:
                self.routes.restore()
                with self.lock: self.drain_started = self.clock()
            with self.lock:
                now = self.drain_renewed = self.clock()
                if now - self.drain_started >= DRAIN_CLOSE_AFTER or not self._busy_locked(): self.drain_closed = True
                return {"busy": self._busy_locked(), "closed": self.drain_closed}

    def _busy_locked(self): return self.inflight + len(self.wake_running)

    def expire_drain(self):
        if self.drain_started is None: return  # Do not make every tick wait for a settings edit.
        with self.edits:
            with self.lock:
                if self.drain_started is None or self.stopping.is_set() or 0 <= self.clock() - self.drain_renewed <= DRAIN_LEASE: return
                self.drain_started = self.drain_renewed = None
                self.drain_closed = False
            try:
                desired = self._routed(self.config)
                if desired: self.routes.apply(desired, self.route_url)
            except (OSError, ValueError):
                # Another tool may have claimed a profile meanwhile. Keep its settings and show routing as off.
                value = self.settings.update(lambda c: c.update(routingEnabled=False))
                with self.lock: self.config = value

    @contextmanager
    def request_slot(self, session_id):
        with self.lock:
            if self.drain_closed: raise AuthError("stopped", "The account service is restarting. Retry shortly.")
            self.inflight += 1
            if session_id:
                self.sessions[hashlib.sha256(session_id.encode()).hexdigest()[:20]] = self.clock()
                self.sessions = dict(sorted(((k,v) for k,v in self.sessions.items() if self.clock()-v < 86400), key=lambda item: item[1])[-256:])
        try: yield
        finally:
            with self.lock: self.inflight -= 1

    def queue_login(self, account_id):
        account, generation = self._capture(account_id)
        if not account["enabled"]: raise ValueError("Enable this account before signing in.")
        def job():
            process = None
            try:
                if account["configDir"]: private_directory(account["configDir"])
                with self.lock:
                    if not self._current_locked(account, generation): return
                    self.snapshots.setdefault(account_id, {})["loginRunning"] = True
                    process = subprocess.Popen([self.claude, "auth", "login"], cwd=self.directory, env=clean_environment(account),
                        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
                    self.processes.add(process)
                if process.wait(timeout=180) == 0: self.query(account_id, force_auth=True)
            except (OSError, ValueError, subprocess.SubprocessError):
                with self.lock:
                    if self._current_locked(account, generation): self.snapshots.setdefault(account_id, {}).update(authStatus="login-required", authError="Sign in did not finish. Retry in official Claude Code.")
            finally:
                stop_process(process)
                with self.lock:
                    self.processes.discard(process)
                    if self._current_locked(account, generation): self.snapshots.setdefault(account_id, {})["loginRunning"] = False
        if not self.auth_jobs.submit("login:" + account_id, job): raise ValueError("This login is running or the login queue is full.")

    def queue_wakeup(self, account_id, slot=None):
        account, generation = self._capture(account_id)
        with self.lock:
            if not account["enabled"] or account_id in self.wake_running: return False
            if self.stopping.is_set(): return False
            if len(self.wake_running) >= self.config["maxConcurrentWakeups"]: return False
            if slot and not self.claims.claim(account_id, slot, self.clock()): return False
            self.wake_running.add(account_id)
            self.snapshots.setdefault(account_id, {})["wakeupRunning"] = True
        def job():
            process, filename, outcome = None, None, "failed"
            try:
                self.acquire(account_id)
                wake = account["wakeup"]
                with self.lock:
                    if not self._current_locked(account, generation): return
                    window = self.snapshots.get(account_id, {}).get("usage", {}).get("five_hour")
                    skip = wake["skipActiveWindow"] and window_state(window, self.config, self.clock()) == "fresh" and not window.get("notStarted")
                if skip: outcome = "skipped-active-window"; return
                # A settings-level key/helper/provider override must never turn a wakeup into API billing.
                self.routes._plan(account, self.route_url(account))
                descriptor, filename = tempfile.mkstemp(prefix="wakeup-", suffix=".json", dir=self.broker.directory)
                with os.fdopen(descriptor, "w") as stream: json.dump({"env":{"ANTHROPIC_BASE_URL":"https://api.anthropic.com"}}, stream)
                with self.lock:
                    if not self._current_locked(account, generation): return
                    process = subprocess.Popen([self.claude, "--safe-mode", "-p", "--model=" + wake["model"],
                        "--tools", "", "--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}', "--no-session-persistence", "--settings", filename, "--", wake["prompt"]],
                        cwd=self.directory, env=clean_environment(account), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
                    self.processes.add(process)
                outcome = "success" if process.wait(timeout=wake["timeoutSeconds"]) == 0 else "failed"
            except (OSError, ValueError, subprocess.SubprocessError): pass
            finally:
                stop_process(process)
                if filename: Path(filename).unlink(missing_ok=True)
                with self.lock:
                    self.processes.discard(process)
                    self.wake_running.discard(account_id)
                    if self._current_locked(account, generation):
                        self.snapshots.setdefault(account_id, {}).update(wakeupRunning=False, lastWakeup={"time":self.clock(), "success":outcome == "success", "status":outcome})
                        self._event_locked("wakeup", outcome, account_id)
                        self._persist_locked()
                if slot: self.claims.finish(account_id, slot, outcome, self.clock())
        if not self.wake_jobs.submit("wakeup:" + account_id, job):
            with self.lock:
                self.wake_running.discard(account_id)
                self.snapshots.setdefault(account_id, {})["wakeupRunning"] = False
            return False
        return True

    def public_state(self):
        with self.lock:
            decision = self._decide_locked()
            state = copy.deepcopy(self.config)
            for key in ("controlToken", "relayToken", "port"): state.pop(key, None)
            grouped = combined_usage(self.config, self.snapshots)
            for account in state["accounts"]:
                raw = self.snapshots.get(account["id"], {})
                account.update({"authStatus":"unknown", "usage":{}, "wakeupRunning":False, "loginRunning":False,
                                "queryRunning":False, **copy.deepcopy(raw)})
                key = principal_key(account["id"], raw)
                account["routeStatus"] = account_status(self.config, effective_account(self.config, account, self.snapshots), raw, grouped.get(key, {}), self.rule_state, self.clock())
                account["sharedQuotaWith"] = [a["id"] for a in self.config["accounts"] if a["id"] != account["id"] and raw.get("principal") and self.snapshots.get(a["id"], {}).get("principal") == raw["principal"]]
            state.update(activeAccount=decision.account_id, lastDecision=decision.reason, routingBlocked=decision.blocked,
                events=copy.deepcopy(self.events), inflight=self.inflight, observedSessions=len(self.sessions),
                updatedAt=self.clock(), sequence=self.sequence, serviceId=self.service_id, refreshing=any(s.get("queryRunning") for s in self.snapshots.values()),
                restorePending=self.restore_error, statusLineError=self.statusline_error,
                discoveredProfiles=[{**p, 'imported': any((a['configDir'] or str(self.home / '.claude')) == (p['configDir'] or str(self.home / '.claude')) for a in self.config['accounts'])} for p in self.discovered_profiles],
                warnings=[w.as_dict() for w in self.settings.warnings])
            return state

    def start(self):
        def sync_only(account_id):
            try: self.acquire(account_id)
            except (ValueError, OSError): pass
        def tick():
            while not self.stopping.is_set():
                self.expire_drain()
                with self.lock:
                    accounts = copy.deepcopy(self.config["accounts"])
                    scheduling = self.config["schedulingEnabled"] and self.drain_started is None
                    self._decide_locked()
                for account in accounts:
                    if not account["enabled"]: continue
                    with self.lock:
                        snapshot = self.snapshots.get(account["id"], {})
                        status = snapshot.get("authStatus", "unknown")
                        query_due = snapshot.get("nextFetchAt", 0) <= self.clock() and status in ("unknown", "ready", "profile-unavailable", "profile-cooldown", "sync-busy")
                    if query_due: self.jobs.submit("query:" + account["id"], lambda a=account: self.query(a["id"]))
                    elif status == "unknown": self.auth_jobs.submit("sync:" + account["id"], lambda a=account:sync_only(a["id"]))
                    slot = due_slot(account, self.clock()) if scheduling else None
                    if slot:
                        try: self.queue_wakeup(account["id"], slot)
                        except ValueError: pass
                self.stopping.wait(5)
        self.worker = threading.Thread(target=tick, name="cap-schedule", daemon=True)
        self.worker.start()

    def close(self, restore=True):
        self.stopping.set()
        try: self.statuslines.display(self.config, self.last_decision, self.route_url, self.clock(), online=False)
        except (OSError, ValueError): pass
        if hasattr(self.broker, "close"): self.broker.close()
        with self.lock: processes = list(self.processes)
        for process in processes: stop_process(process)
        if hasattr(self, "worker"): self.worker.join(timeout=6)
        for pool in (self.jobs, self.auth_jobs, self.wake_jobs): pool.close()
        if restore:
            try: self.routes.restore()
            except (OSError, ValueError):
                self.restore_error = True
                raise StorageConflict("Some profile settings could not be restored. Preserve the app data and retry restore.")
        with self.lock: self._persist_locked()
