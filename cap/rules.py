"""A deterministic routing state machine, independent of HTTP and wall-clock mutation."""
from dataclasses import dataclass, field
import copy

from .usage import BASE_WINDOWS, MODEL_WINDOWS, finite_number, merge_observations, window_state

# Lookups are rate limited, so a spare account's last reading is often a few minutes old.
RECENT_SECONDS = 1800


def threshold(config, account, key):
    field_name = "thresholdFiveHour" if key == "five_hour" else "thresholdSevenDay"
    value = account.get(field_name)
    return config[field_name] if value is None else value


def applicable_windows(config, usage):
    return BASE_WINDOWS + tuple(key for key in MODEL_WINDOWS if config.get("includeModelLimits", True) and key in usage)


def principal_key(account_id, snapshot):
    # The service sets principal only after the delegated login identity was verified.
    return "principal:" + snapshot["principal"] if snapshot.get("principal") else "profile:" + account_id


@dataclass
class RuleState:
    active_account: str = ""
    switched_at: float = 0
    blocks: dict = field(default_factory=dict)
    provider_pauses: dict = field(default_factory=dict)

    def as_dict(self):
        return {"activeAccount": self.active_account, "switchedAt": self.switched_at,
                "blocks": copy.deepcopy(self.blocks), "providerPauses": dict(self.provider_pauses)}

    @classmethod
    def from_dict(cls, raw):
        return cls(raw.get("activeAccount", ""), raw.get("switchedAt", 0),
                   copy.deepcopy(raw.get("blocks", {})), dict(raw.get("providerPauses", {})))


@dataclass(frozen=True)
class Decision:
    account_id: str
    reason: str
    blocked: bool = False
    candidates: tuple = ()


def combined_usage(config, snapshots):
    """Two logins to one verified account share quota, not two independent allowances."""
    usage = {}
    for account in config["accounts"]:
        snapshot = snapshots.get(account["id"], {})
        key = principal_key(account["id"], snapshot)
        usage[key] = merge_observations(usage.get(key, {}), snapshot.get("usage", {}))
    return usage


def effective_account(config, account, snapshots):
    key = principal_key(account["id"], snapshots.get(account["id"], {}))
    aliases = [a for a in config["accounts"] if a["enabled"] and principal_key(a["id"], snapshots.get(a["id"], {})) == key]
    result = dict(account)
    for name, field_name in (("five_hour", "thresholdFiveHour"), ("seven_day", "thresholdSevenDay")):
        result[field_name] = min((threshold(config, item, name) for item in aliases), default=threshold(config, account, name))
    return result


def observe(config, snapshots, state, now):
    grouped = combined_usage(config, snapshots)
    for account in config["accounts"]:
        if not account["enabled"]: continue
        account = effective_account(config, account, snapshots)
        snapshot = snapshots.get(account["id"], {})
        key = principal_key(account["id"], snapshot)
        usage = grouped.get(key, {})
        # Forget a block once a reading proves it over. Otherwise it returns as soon as that
        # reading goes stale, and an idle account switches away and back on every lookup.
        for name, block in list(state.blocks.get(key, {}).items()):
            if block_cleared(block, usage.get(name), config, account, name, now): del state.blocks[key][name]
        for name in applicable_windows(config, usage):
            window = usage.get(name)
            if window_state(window, config, now) != "fresh" or window["usedPercentage"] < threshold(config, account, name):
                continue
            blocks = state.blocks.setdefault(key, {})
            previous = blocks.get(name)
            # Retain this period's deadline, but roll forward if the NEXT period also breaches.
            until = window.get("resetsAt")
            if previous and previous.get("until") is not None:
                old_until = previous["until"]
                next_period = now >= old_until and window["observedAt"] >= old_until and until is not None and until > old_until
                if not next_period: until = old_until
            blocks[name] = {"until": until, "observedAt": window["observedAt"],
                            "percentage": window["usedPercentage"], "threshold": threshold(config, account, name)}


def block_cleared(block, window, config, account, name, now):
    if window_state(window, config, now) != "fresh":
        return False
    if window["usedPercentage"] >= threshold(config, account, name):
        return False
    if threshold(config, account, name) > block.get("threshold", threshold(config, account, name)):
        return True  # An explicit increase of the user's soft threshold takes effect immediately.
    # Usage only rises within a period, so a newer clear drop proves a reset. Provider reset
    # vouchers zero usage early while still advertising the original deadline.
    if window["observedAt"] > block.get("observedAt", 0) and window["usedPercentage"] <= threshold(config, account, name) - config.get("hysteresisPoints", 5):
        return True
    until = block.get("until")
    if until is None or now < until or window["observedAt"] < until:
        return False
    return bool(window.get("notStarted") or (window.get("resetsAt") and window["resetsAt"] > until))


def account_status(config, account, snapshot, usage, state, now):
    if not account["enabled"]:
        return "disabled"
    if snapshot.get("authStatus") != "ready":
        return "login-required"
    key = principal_key(account["id"], snapshot)
    if snapshot.get("blockedUntil", 0) > now or state.provider_pauses.get(key, 0) > now:
        return "provider-cooldown"
    for name, block in state.blocks.get(key, {}).items():
        if name not in applicable_windows(config, usage):
            continue
        if not block_cleared(block, usage.get(name), config, account, name, now):
            return "awaiting-reset"
    unknown = False
    for name in applicable_windows(config, usage):
        window = usage.get(name)
        if window_state(window, config, now) != "fresh":
            unknown = True
            continue
        if window["usedPercentage"] >= threshold(config, account, name):
            return "threshold-reached"
    return "usage-unknown" if unknown else "ready"


def recently_available(config, account, usage, now):
    """The last reading left room in every window. A passed reset can only have added quota."""
    for name in applicable_windows(config, usage):
        window = usage.get(name) or {}
        used, observed = window.get("usedPercentage"), window.get("observedAt")
        if not finite_number(used) or not finite_number(observed): return False
        if not -5 <= now - observed <= RECENT_SECONDS or not 0 <= used < threshold(config, account, name): return False
    return True


def login_pending(snapshot, now):
    """The service just started and is still confirming a login it had verified before."""
    return snapshot.get("authStatus") != "ready" and now < snapshot.get("verifyUntil", 0)


def decide(config, snapshots, state, now, excluded_profiles=(), excluded_principals=()):
    accounts = {account["id"]: account for account in config["accounts"]}
    current = state.active_account or config.get("activeAccount") or config.get("preferredAccount", "")
    enabled = [a for a in accounts.values() if a["enabled"]]
    if not enabled:
        return Decision("", "no-enabled-accounts", True)
    if config["mode"] == "manual":
        pinned = config.get("activeAccount", "")
        account = accounts.get(pinned)
        snapshot = snapshots.get(pinned, {})
        if account is None or not account["enabled"] or (snapshot.get("authStatus") != "ready" and not login_pending(snapshot, now)):
            return Decision(pinned, "manual-login-required", True)
        if snapshot.get("blockedUntil", 0) > now or state.provider_pauses.get(principal_key(pinned, snapshot), 0) > now:
            return Decision(pinned, "manual-provider-cooldown", True)
        # A manual pin overrides local soft thresholds, never a provider cooldown or invalid login.
        return Decision(pinned, "manual", False, (pinned,))

    grouped = combined_usage(config, snapshots)
    statuses, candidates, recent, seen_principals = {}, [], [], set()
    ranked = config.get("returnPolicy", "preferred") == "priority"
    order_key = (lambda a: (a["priority"], a["id"])) if ranked else (lambda a: (a["id"] != config["preferredAccount"], a["priority"], a["id"]))
    ordered = sorted(enabled, key=order_key)
    for account in ordered:
        account = effective_account(config, account, snapshots)
        account_id = account["id"]
        snapshot = snapshots.get(account_id, {})
        key = principal_key(account_id, snapshot)
        status = account_status(config, account, snapshot, grouped.get(key, {}), state, now)
        statuses[account_id] = status
        if account_id == current and account_id not in excluded_profiles and login_pending(snapshot, now):
            # Otherwise whichever account signs in first would take over after every restart.
            held = account_status(config, account, {**snapshot, "authStatus": "ready"}, grouped.get(key, {}), state, now)
            if held in ("ready", "usage-unknown"): return Decision(current, "login-syncing")
        if status == "usage-unknown" and config.get("unknownUsagePolicy") == "hold-current" and account_id not in excluded_profiles \
                and key not in excluded_principals and recently_available(config, account, grouped.get(key, {}), now): recent.append(account_id)
        if status != "ready" or account_id in excluded_profiles or key in excluded_principals or key in seen_principals:
            continue
        seen_principals.add(key)
        candidates.append(account_id)
    preferred = config["preferredAccount"]
    if not ranked and config.get("fallbackPolicy") == "most-headroom":
        def score(account_id):
            account = effective_account(config, accounts[account_id], snapshots)
            usage = grouped[principal_key(account_id, snapshots.get(account_id, {}))]
            pressure = max((usage[key]["usedPercentage"] / threshold(config, account, key) for key in applicable_windows(config, usage)), default=1)
            return (account_id != preferred, pressure, account["priority"], account_id)
        candidates.sort(key=score)
    choices = tuple(candidates)
    current_status = statuses.get(current)
    # Every recovered higher rank may preempt, not only the single preferred login.
    # Eligibility above already proves fresh quota/reset, valid identity and no provider pause.
    recovery = candidates[0] if ranked and candidates else preferred if preferred in candidates else None
    better = recovery is not None and recovery != current and (not ranked or current not in accounts or order_key(accounts[recovery]) < order_key(accounts[current]))
    if current_status == "ready" and current not in excluded_profiles and principal_key(current, snapshots.get(current, {})) not in excluded_principals:
        if better and config["returnAfterReset"]:
            if now - state.switched_at >= config.get("switchCooldownSeconds", 30):
                return Decision(recovery, "higher-priority-ready" if ranked else "preferred-ready", False, choices)
            return Decision(current, "switch-cooldown", False, choices)
        return Decision(current, "keep-current", False, choices)
    if current_status == "usage-unknown" and config.get("unknownUsagePolicy") == "hold-current" and current not in excluded_profiles and principal_key(current, snapshots.get(current, {})) not in excluded_principals:
        if better and config["returnAfterReset"] and now - state.switched_at >= config.get("switchCooldownSeconds", 30):
            return Decision(recovery, "higher-priority-ready" if ranked else "preferred-ready", False, choices)
        return Decision(current, "keep-current-usage-unknown", False, choices)
    if candidates:
        candidate = candidates[0]
        return Decision(candidate, "preferred-ready" if candidate == preferred else "automatic-failover", False, choices)
    # Better than refusing the request. If the quota is gone after all, the provider's 429 fails over again.
    if recent: return Decision(recent[0], "automatic-failover", False, tuple(recent))
    values = set(statuses.values())
    reason = "all-at-threshold" if values & {"awaiting-reset", "threshold-reached"} else "no-valid-login" if values <= {"login-required", "disabled"} else "usage-unavailable"
    return Decision(current if current in accounts else preferred, reason, True)


def apply_decision(state, decision, now):
    if not decision.blocked and decision.account_id != state.active_account:
        state.active_account = decision.account_id
        state.switched_at = now
        return True
    return False
