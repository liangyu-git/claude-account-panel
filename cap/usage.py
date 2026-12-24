"""Authoritative usage observations and independent query backoff."""
import copy
import datetime as dt
from email.utils import parsedate_to_datetime
import math
import time

BASE_WINDOWS = ("five_hour", "seven_day")
MODEL_WINDOWS = ("seven_day_opus", "seven_day_sonnet", "seven_day_fable", "seven_day_haiku")


def finite_number(value):
    return type(value) in (int, float) and math.isfinite(value)


def epoch(value, now=None):
    now = time.time() if now is None else now
    if isinstance(value, str):
        try:
            value = dt.datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
        except (ValueError, OverflowError):
            return None
    if not finite_number(value) or value < 0 or value > now + 370 * 86400:
        return None
    return float(value)


def normalize_usage(raw, now=None):
    now = time.time() if now is None else now
    if not isinstance(raw, dict) or not any(key in raw for key in BASE_WINDOWS):
        raise ValueError("Usage response has no recognized quota windows.")
    result = {}
    for key, value in raw.items():
        if not isinstance(key, str): continue
        if not (key == "five_hour" or key.startswith("seven_day")):
            continue
        if value is None:
            if key in BASE_WINDOWS:
                result[key] = {"usedPercentage": 0.0, "resetsAt": None, "observedAt": now, "notStarted": True}
            continue
        if not isinstance(value, dict) or not finite_number(value.get("utilization")):
            continue
        used = value["utilization"]
        if not 0 <= used <= 100:
            continue
        reset = epoch(value.get("resets_at"), now)
        # Missing is not zero. An explicit zero observation with no active period is known idle.
        result[key] = {"usedPercentage": float(used), "resetsAt": reset, "observedAt": now,
                       "notStarted": used == 0 and reset is None}
    if not result:
        raise ValueError("Usage response has no valid quota values.")
    return result


def header_observations(headers, now=None):
    now = time.time() if now is None else now
    result = {}
    for key, suffix in (("five_hour", "5h"), ("seven_day", "7d")):
        raw = headers.get("anthropic-ratelimit-unified-" + suffix + "-utilization")
        if raw is None:
            continue
        try:
            fraction = float(raw)
            raw_reset = headers.get("anthropic-ratelimit-unified-" + suffix + "-reset")
            reset = epoch(float(raw_reset), now) if raw_reset else None
        except (TypeError, ValueError, OverflowError):
            continue
        if not math.isfinite(fraction) or not 0 <= fraction <= 1:
            continue
        result[key] = {"usedPercentage": fraction * 100, "resetsAt": reset,
                       "observedAt": now, "notStarted": fraction == 0 and reset is None}
    return result


def merge_observations(current, incoming):
    result = copy.deepcopy(current)
    for key, value in incoming.items():
        previous = result.get(key)
        if previous is None or value["observedAt"] > previous["observedAt"]:
            result[key] = copy.deepcopy(value)
        elif value["observedAt"] == previous["observedAt"] and value["usedPercentage"] > previous["usedPercentage"]:
            result[key] = copy.deepcopy(value)
    return result


def freshness_seconds(config):
    return config.get("usageFreshSeconds") or max(180, config["pollSeconds"] * 3)


def window_state(window, config, now):
    if not isinstance(window, dict) or not finite_number(window.get("usedPercentage")) or not 0 <= window["usedPercentage"] <= 100:
        return "unknown"
    observed = window.get("observedAt")
    if not finite_number(observed) or observed > now + 5 or now - observed > freshness_seconds(config):
        return "stale"
    reset = window.get("resetsAt")
    if reset is not None and (not finite_number(reset) or reset <= now):
        return "reset-due"
    return "fresh"


def retry_after_seconds(value, now=None):
    now = time.time() if now is None else now
    if value is None:
        return None
    try:
        seconds = float(str(value).strip())
    except ValueError:
        try:
            moment = parsedate_to_datetime(str(value))
            if moment.tzinfo is None: moment = moment.replace(tzinfo=dt.timezone.utc)
            seconds = moment.timestamp() - now
        except (ValueError, TypeError, OverflowError):
            return None
    # A week is already well beyond a normal query throttle. Reject malformed unbounded dates.
    if not math.isfinite(seconds) or seconds < 0 or seconds > 7 * 86400:
        return None
    return math.ceil(seconds)


def query_backoff(headers, failures, poll_seconds, now=None):
    advertised = retry_after_seconds(headers.get("Retry-After", headers.get("retry-after")), now)
    local = min(1800, 300 * (2 ** min(max(0, failures - 1), 3)))
    return max(poll_seconds, local, advertised or 0)


# The provider allows a handful of lookups, then refuses for five minutes. Claude Code shares that budget.
MAX_SPACING = 300
SPACING_MEMORY = 6 * 3600


def query_spacing(snapshot, poll_seconds, now):
    """Seconds between lookups: the configured interval, slower for a while after a refusal."""
    if now - snapshot.get("limitedAt", 0) > SPACING_MEMORY: return poll_seconds
    return max(poll_seconds, snapshot.get("querySpacing", 0))


def next_query(usage, spacing, poll_seconds, now):
    """Look again just after a reset instead of waiting out a longer interval."""
    due = now + spacing
    for name in BASE_WINDOWS:
        reset = (usage.get(name) or {}).get("resetsAt")
        if finite_number(reset) and reset > now: due = min(due, max(now + poll_seconds, reset + 5))
    return due
