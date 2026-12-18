"""Per-profile, DST-aware, at-most-once wakeup slots without catch-up bursts."""
import datetime as dt
from zoneinfo import ZoneInfo

from .storage import atomic_json, file_lock, read_json


def local_moment(wakeup, timestamp):
    instant = dt.datetime.fromtimestamp(timestamp, dt.timezone.utc)
    zone = wakeup.get("timeZone", "local")
    return instant.astimezone() if zone == "local" else instant.astimezone(ZoneInfo(zone))


def due_slot(account, timestamp):
    wake = account["wakeup"]
    if not account["enabled"] or not wake["enabled"]:
        return None
    moment = local_moment(wake, timestamp)
    slot = moment.strftime("%H:%M")
    if moment.weekday() not in wake["weekdays"] or slot not in wake["times"]:
        return None
    # Do not include the DST fold or UTC offset: a repeated local minute runs only once.
    return moment.strftime("%Y-%m-%d ") + slot + " " + wake.get("timeZone", "local")


class WakeupClaims:
    def __init__(self, directory):
        self.path = directory / "wakeup-claims.json"
        self.lock_path = directory / "wakeup-claims.lock"

    def claim(self, account_id, slot, timestamp):
        with file_lock(self.lock_path):
            claims = read_json(self.path, {})
            # Retain enough history for clock rollbacks and the repeated DST hour.
            claims = {key: record for key, record in claims.items() if timestamp - record["claimedAt"] <= 8 * 86400}
            key = account_id + ":" + slot
            if key in claims: return False
            claims[key] = {"claimedAt": timestamp, "status": "claimed"}
            atomic_json(self.path, claims)
            return True

    def finish(self, account_id, slot, status, timestamp):
        with file_lock(self.lock_path):
            claims = read_json(self.path, {})
            key = account_id + ":" + slot
            if key in claims:
                claims[key].update(status=status, finishedAt=timestamp)
                atomic_json(self.path, claims)
