"""Strict, transactional configuration validation. No runtime credentials belong here."""
from dataclasses import dataclass
import copy
import json
import math
from pathlib import Path
import re
import secrets
import unicodedata
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


# Faster lookups exhaust the provider's small lookup budget, which Claude Code shares.
POLL_CHOICES = (120, 180, 300, 600, 900, 1800)


@dataclass(frozen=True)
class Issue:
    field: str
    code: str
    message: str

    def as_dict(self):
        return {"field": self.field, "code": self.code, "message": self.message}


class ConfigurationError(ValueError):
    def __init__(self, issues):
        self.issues = issues
        super().__init__("; ".join(item.message for item in issues))


def default_preferences():
    return {
        "appearance": "system", "accent": "mint", "activeHighlight": "orange", "language": "system",
        "density": "comfortable", "usageDisplay": "used", "statusLabel": "short",
        "statusMetrics": ["five_hour"], "showStatusIcon": True, "showResetCountdown": False,
        "panelWidth": 500, "panelMaxHeight": 720, "reducedMotion": False,
        "launchAtLogin": False,
        "notifications": {"switch": False, "authFailure": False, "wakeupFailure": False},
    }


def default_wakeup():
    return {"enabled": False, "times": ["05:00", "10:00", "15:00"],
            "weekdays": list(range(7)), "timeZone": "local", "skipActiveWindow": True,
            "model": "haiku", "prompt": "Reply only OK.", "timeoutSeconds": 60}


def new_account(account_id, name, config_dir, priority=0):
    return {"id": account_id, "name": name, "shortLabel": name[:4].upper(), "color": "mint",
            "configDir": str(config_dir) if config_dir is not None else None,
            "enabled": True, "routeSessions": False, "statusLineEnabled": False, "priority": priority, "thresholdFiveHour": None,
            "thresholdSevenDay": None, "wakeup": default_wakeup()}


def default_config():
    # A public install starts empty. Importing a profile and enabling routing are explicit actions.
    return {"schemaVersion": 2, "revision": 0, "port": 0,
            "controlToken": secrets.token_urlsafe(36), "relayToken": secrets.token_urlsafe(36),
            "mode": "auto", "activeAccount": "", "preferredAccount": "", "accounts": [],
            "routingEnabled": False, "schedulingEnabled": False, "onboardingCompleted": False, "onboardingStep": 0,
            "thresholdFiveHour": 90, "thresholdSevenDay": 90, "returnAfterReset": True, "returnPolicy": "preferred",
            "includeModelLimits": True, "pollSeconds": 120, "usageFreshSeconds": 0,
            "switchCooldownSeconds": 30, "hysteresisPoints": 5,
            "fallbackPolicy": "priority", "unknownUsagePolicy": "hold-current",
            "maxFailoverAttempts": 2, "maxConcurrentWakeups": 2,
            "preferences": default_preferences()}


def migrate_config(raw):
    if not isinstance(raw, dict):
        raise ConfigurationError([Issue("config", "type", "Configuration must be an object.")])
    source = copy.deepcopy(raw)
    version = source.get("schemaVersion", 1)
    if type(version) is not int or version not in (1, 2):
        raise ConfigurationError([Issue("schemaVersion", "unsupported", "Unsupported configuration version.")])
    result = default_config()
    if version == 1:
        launch = source.pop("launchAtLogin", True)
        result["preferences"]["launchAtLogin"] = launch
    result.update(source)
    if 'onboardingCompleted' not in source and source.get('accounts'): result['onboardingCompleted'] = True
    result["schemaVersion"] = 2
    poll = result["pollSeconds"]
    # Earlier versions accepted any 30-1800 seconds. Keep the closest interval that is not faster.
    if type(poll) is int and 30 <= poll <= 1800: result["pollSeconds"] = next(option for option in POLL_CHOICES if option >= poll)
    result["preferences"] = {**default_preferences(), **source.get("preferences", {})} if isinstance(source.get("preferences", {}), dict) else source["preferences"]
    if isinstance(result["preferences"], dict) and isinstance(result["preferences"].get("notifications"), dict):
        result["preferences"]["notifications"] = {**default_preferences()["notifications"], **result["preferences"]["notifications"]}
    for account in result.get("accounts", []) if isinstance(result.get("accounts"), list) else []:
        if isinstance(account, dict):
            account.setdefault("shortLabel", str(account.get("name", ""))[:4].upper())
            account.setdefault("color", "mint")
            account.setdefault("routeSessions", False)
            account.setdefault("statusLineEnabled", False)
            wake = account.get("wakeup", {})
            if isinstance(wake, dict):
                account["wakeup"] = {**default_wakeup(), **wake}
    return result


def validate_config(raw, user_home=None):
    """Return a normalized COPY and non-fatal warnings, or raise without modifying raw."""
    config = migrate_config(raw)
    issues, warnings = [], []
    allowed = set(default_config())
    for key in config.keys() - allowed:
        issues.append(Issue(str(key), "unknown", "Unknown configuration field: " + str(key)))

    def integer(value, low, high, field):
        if type(value) is not int or not low <= value <= high:
            issues.append(Issue(field, "range", f"{field} must be an integer from {low} to {high}."))
            return False
        return True

    def boolean(value, field):
        if type(value) is not bool:
            issues.append(Issue(field, "type", field + " must be a boolean."))

    def choice(value, choices, field):
        if value not in choices:
            issues.append(Issue(field, "choice", field + " has an unsupported value."))

    integer(config.get("revision"), 0, 2**53 - 1, "revision")
    integer(config.get('onboardingStep'), 0, 4, 'onboardingStep')
    integer(config.get("port"), 0, 65535, "port")
    for field in ("thresholdFiveHour", "thresholdSevenDay"):
        integer(config.get(field), 1, 100, field)
    if type(config.get("pollSeconds")) is not int or config["pollSeconds"] not in POLL_CHOICES:
        issues.append(Issue("pollSeconds", "choice", "Choose a usage lookup interval of 2, 3, 5, 10, 15, or 30 minutes."))
    freshness = config.get("usageFreshSeconds")
    if type(freshness) is not int or freshness != 0:
        integer(freshness, 30, 7200, "usageFreshSeconds")
    integer(config.get("switchCooldownSeconds"), 0, 3600, "switchCooldownSeconds")
    integer(config.get("hysteresisPoints"), 0, 49, "hysteresisPoints")
    integer(config.get("maxFailoverAttempts"), 0, 4, "maxFailoverAttempts")
    integer(config.get("maxConcurrentWakeups"), 1, 4, "maxConcurrentWakeups")
    for field in ("routingEnabled", "schedulingEnabled", "onboardingCompleted", "returnAfterReset", "includeModelLimits"):
        boolean(config.get(field), field)
    choice(config.get("mode"), ("auto", "manual"), "mode")
    choice(config.get("fallbackPolicy"), ("priority", "most-headroom"), "fallbackPolicy")
    choice(config.get("returnPolicy"), ("preferred", "priority"), "returnPolicy")
    if config.get("returnPolicy") == "priority" and config.get("fallbackPolicy") != "priority":
        issues.append(Issue("fallbackPolicy", "conflict", "Ranked return requires fixed priority fallback order."))
    if config.get("returnPolicy") == "priority" and config.get("returnAfterReset") is not True:
        issues.append(Issue("returnAfterReset", "conflict", "Ranked return requires automatic return to be enabled."))
    choice(config.get("unknownUsagePolicy"), ("hold-current", "pause"), "unknownUsagePolicy")
    for field in ("controlToken", "relayToken"):
        token = config.get(field)
        if not isinstance(token, str) or not re.fullmatch(r"[A-Za-z0-9_-]{32,128}", token):
            issues.append(Issue(field, "invalid", "Local service identifiers must be generated by the app."))
    if config.get("controlToken") == config.get("relayToken"):
        issues.append(Issue("controlToken", "conflict", "Control and relay identifiers must be different."))

    accounts = config.get("accounts")
    if not isinstance(accounts, list) or len(accounts) > 100:
        raise ConfigurationError(issues + [Issue("accounts", "size", "Use a list of at most 100 accounts.")])
    ids, names, paths, priorities = set(), set(), set(), {}
    account_fields = set(new_account("sample", "Sample", None))
    user_home = Path(user_home or Path.home())
    for index, account in enumerate(accounts):
        prefix = f"accounts[{index}]"
        if not isinstance(account, dict):
            issues.append(Issue(prefix, "type", "Each account must be an object.")); continue
        for key in account.keys() - account_fields:
            issues.append(Issue(prefix + "." + str(key), "unknown", "Unknown account setting."))
        account_id = account.get("id")
        if not isinstance(account_id, str) or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", account_id):
            issues.append(Issue(prefix + ".id", "invalid", "Account IDs must use lowercase letters, digits, hyphens, or underscores."))
        elif account_id in ids:
            issues.append(Issue(prefix + ".id", "duplicate", "Account IDs must be unique."))
        else: ids.add(account_id)
        name = account.get("name")
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 80 or any(ord(c) < 32 for c in name):
            issues.append(Issue(prefix + ".name", "invalid", "Account names must contain 1–80 printable characters."))
        else:
            name = unicodedata.normalize("NFC", name.strip())
            account["name"] = name
            if name.casefold() in names:
                issues.append(Issue(prefix + ".name", "duplicate", "Give each account a distinct display name."))
            names.add(name.casefold())
        short = account.get("shortLabel")
        if not isinstance(short, str) or not 1 <= len(short.strip()) <= 8 or any(ord(c) < 32 for c in short):
            issues.append(Issue(prefix + ".shortLabel", "invalid", "Menu-bar labels must contain 1–8 printable characters."))
        else: account["shortLabel"] = short.strip()
        choice(account.get("color"), ("mint", "blue", "violet", "amber", "rose", "slate"), prefix + ".color")
        boolean(account.get("enabled"), prefix + ".enabled")
        boolean(account.get("routeSessions"), prefix + ".routeSessions")
        boolean(account.get("statusLineEnabled"), prefix + ".statusLineEnabled")
        if integer(account.get("priority"), 0, 1000, prefix + ".priority"):
            priorities.setdefault(account["priority"], []).append(account_id)
        if "configDir" not in account:
            issues.append(Issue(prefix + ".configDir", "required", "Explicitly choose the default profile or a separate directory."))
        profile = account.get("configDir")
        if profile is not None and (not isinstance(profile, str) or not Path(profile).is_absolute() or ".." in Path(profile).parts or Path(profile) == Path("/")):
            issues.append(Issue(prefix + ".configDir", "path", "Choose an absolute Claude profile directory without parent traversal."))
        else:
            path = Path(profile) if profile else user_home / ".claude"
            canonical = str(path.resolve()).casefold()
            if canonical in paths:
                issues.append(Issue(prefix + ".configDir", "duplicate", "Two accounts cannot share the same Claude settings directory."))
            paths.add(canonical)
        for field in ("thresholdFiveHour", "thresholdSevenDay"):
            value = account.get(field)
            if value is not None: integer(value, 1, 100, prefix + "." + field)
        wake = account.get("wakeup")
        if not isinstance(wake, dict):
            issues.append(Issue(prefix + ".wakeup", "type", "Wakeup settings must be an object.")); continue
        for key in wake.keys() - set(default_wakeup()):
            issues.append(Issue(prefix + ".wakeup." + str(key), "unknown", "Unknown wakeup setting."))
        for field in ("enabled", "skipActiveWindow"):
            boolean(wake.get(field), prefix + ".wakeup." + field)
        times = wake.get("times")
        if not isinstance(times, list) or len(times) > 24 or any(not isinstance(t, str) or not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", t) for t in times):
            issues.append(Issue(prefix + ".wakeup.times", "time", "Use up to 24 wakeup times in HH:mm format."))
        else:
            if len(set(times)) != len(times): warnings.append(Issue(prefix + ".wakeup.times", "deduplicated", "Repeated wakeup times were combined."))
            wake["times"] = sorted(set(times))
            if wake.get("enabled") is True and not times:
                issues.append(Issue(prefix + ".wakeup.times", "empty", "An enabled wakeup schedule needs a time."))
        days = wake.get("weekdays")
        if not isinstance(days, list) or any(type(day) is not int or not 0 <= day <= 6 for day in days):
            issues.append(Issue(prefix + ".wakeup.weekdays", "day", "Weekdays use integers from Monday=0 to Sunday=6."))
        else:
            wake["weekdays"] = sorted(set(days))
            if wake.get("enabled") is True and not days:
                issues.append(Issue(prefix + ".wakeup.weekdays", "empty", "An enabled wakeup schedule needs a weekday."))
        zone = wake.get("timeZone")
        if zone != "local":
            try:
                if not isinstance(zone, str): raise ValueError()
                ZoneInfo(zone)
            except (ZoneInfoNotFoundError, ValueError, TypeError):
                issues.append(Issue(prefix + ".wakeup.timeZone", "zone", "Choose local time or a valid IANA time zone."))
        for field, limit in (("model", 100), ("prompt", 2000)):
            value = wake.get(field)
            if not isinstance(value, str) or not 1 <= len(value.strip()) <= limit or "\x00" in value:
                issues.append(Issue(prefix + ".wakeup." + field, "length", f"Wakeup {field} must contain 1–{limit} characters."))
        integer(wake.get("timeoutSeconds"), 5, 120, prefix + ".wakeup.timeoutSeconds")

    for field in ("preferredAccount", "activeAccount"):
        value = config.get(field)
        if not isinstance(value, str) or (value and value not in ids):
            issues.append(Issue(field, "reference", field + " must reference an existing account."))
    if accounts and not config.get("preferredAccount"):
        issues.append(Issue("preferredAccount", "required", "Choose a preferred account."))
    enabled_ids = {a.get("id") for a in accounts if isinstance(a, dict) and isinstance(a.get("id"), str) and a.get("enabled") is True}
    if isinstance(config.get("preferredAccount"), str) and config["preferredAccount"] and config["preferredAccount"] not in enabled_ids and (enabled_ids or config.get("routingEnabled")):
        issues.append(Issue("preferredAccount", "disabled", "The preferred account must be enabled."))
    if config.get("mode") == "manual" and (not isinstance(config.get("activeAccount"), str) or config["activeAccount"] not in enabled_ids):
        issues.append(Issue("activeAccount", "disabled", "A manually pinned account must be enabled."))
    if config.get("routingEnabled") is True and not enabled_ids:
        issues.append(Issue("routingEnabled", "empty", "Import and enable an account before routing requests."))
    if config.get("routingEnabled") is True and not any(a.get("enabled") is True and a.get("routeSessions") is True for a in accounts if isinstance(a, dict)):
        issues.append(Issue("routingEnabled", "consent", "Choose at least one profile whose sessions may use shared account routing."))
    for priority, items in priorities.items():
        if len(items) > 1:
            warnings.append(Issue("accounts.priority", "tie", "Equal priorities are ordered deterministically by account ID."))
    hysteresis = config.get("hysteresisPoints")
    if type(hysteresis) is int:
        thresholds = [config.get(k) for k in ("thresholdFiveHour", "thresholdSevenDay")]
        thresholds += [a.get(k) for a in accounts if isinstance(a, dict) for k in ("thresholdFiveHour", "thresholdSevenDay") if a.get(k) is not None]
        if any(type(t) is int and hysteresis >= t for t in thresholds):
            issues.append(Issue("hysteresisPoints", "conflict", "The re-entry margin must be smaller than every switch threshold."))

    preferences = config.get("preferences")
    if not isinstance(preferences, dict):
        issues.append(Issue("preferences", "type", "Preferences must be an object."))
    else:
        for key in preferences.keys() - set(default_preferences()):
            issues.append(Issue("preferences." + str(key), "unknown", "Unknown appearance preference."))
        for field, options in {
            "appearance": ("system", "light", "dark"), "accent": ("mint", "blue", "violet", "amber", "rose", "slate"),
            "activeHighlight": ("orange", "accent", "neutral"),
            "language": ("system", "en", "zh-Hant"), "density": ("comfortable", "compact"),
            "usageDisplay": ("used", "remaining"), "statusLabel": ("short", "name", "none"),
        }.items(): choice(preferences.get(field), options, "preferences." + field)
        for field in ("showStatusIcon", "showResetCountdown", "reducedMotion", "launchAtLogin"):
            boolean(preferences.get(field), "preferences." + field)
        integer(preferences.get("panelWidth"), 360, 640, "preferences.panelWidth")
        integer(preferences.get("panelMaxHeight"), 480, 900, "preferences.panelMaxHeight")
        metrics = preferences.get("statusMetrics")
        if not isinstance(metrics, list) or len(metrics) > 2 or any(m not in ("five_hour", "seven_day") for m in metrics) or len(metrics) != len(set(metrics)):
            issues.append(Issue("preferences.statusMetrics", "choice", "Choose distinct 5-hour and/or 7-day menu-bar metrics."))
        notifications = preferences.get("notifications")
        if not isinstance(notifications, dict) or set(notifications) != {"switch", "authFailure", "wakeupFailure"}:
            issues.append(Issue("preferences.notifications", "type", "Notification preferences require switch, authFailure, and wakeupFailure flags."))
        else:
            for key, value in notifications.items(): boolean(value, "preferences.notifications." + key)
    if issues: raise ConfigurationError(issues)
    return config, warnings
