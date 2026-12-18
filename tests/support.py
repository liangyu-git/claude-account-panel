from pathlib import Path
import copy

from cap.configuration import default_config, new_account


def config_with_accounts(count=3, directory="/private/tmp/cap-synthetic"):
    config = default_config()
    for index in range(count):
        account_id = ("personal", "work", "research")[index] if index < 3 else f"account-{index:02d}"
        config["accounts"].append(new_account(account_id, account_id.title(), str(Path(directory) / account_id), index))
    if count:
        config.update(activeAccount="personal", preferredAccount="personal")
    return config


def window(used=20, now=1000, reset=2000):
    return {"usedPercentage": used, "resetsAt": reset, "observedAt": now, "notStarted": reset is None and used == 0}


def snapshot(used=20, weekly=20, now=1000, reset=2000, principal=None):
    return {"authStatus": "ready", "principal": principal,
            "usage": {"five_hour": window(used, now, reset), "seven_day": window(weekly, now, now + 10000)},
            "lastUsageAt": now}


def all_snapshots(config, now=1000):
    return {a["id"]: snapshot(now=now, reset=now+1000) for a in config["accounts"]}
