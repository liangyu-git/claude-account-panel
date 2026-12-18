"""Use macOS's native property-list codec; do not depend on Python's system Expat ABI."""
import json
import subprocess

from .storage import StorageConflict


def loads(data):
    result = subprocess.run(["/usr/bin/plutil", "-convert", "json", "-o", "-", "--", "-"],
                            input=data, capture_output=True)
    if result.returncode: raise StorageConflict("The LaunchAgent is not a valid property list.")
    return json.loads(result.stdout)


def dumps(value):
    result = subprocess.run(["/usr/bin/plutil", "-convert", "binary1", "-o", "-", "--", "-"],
                            input=json.dumps(value, allow_nan=False).encode(), capture_output=True)
    if result.returncode: raise StorageConflict("The LaunchAgent could not be encoded by macOS.")
    return result.stdout
