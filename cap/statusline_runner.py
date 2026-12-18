"""Standalone status-line adapter, copied to private state; standard library only."""
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import tempfile
import time
import unicodedata
from urllib.parse import urlsplit

LIMIT = 1024 * 1024
ANSI = re.compile(r'\x1b\[[0-?]*[ -/]*[@-~]')


def load(path):
    path = Path(path)
    if path.is_symlink() or path.stat().st_uid != os.getuid() or path.stat().st_size > 4 * LIMIT:
        raise ValueError('Invalid private display record.')
    return json.loads(path.read_text())


def profile_label(base, snapshot):
    target = snapshot.get('targets', {}).get(hashlib.sha256(base.encode()).hexdigest())
    if not target or not snapshot.get('routingEnabled'): return None
    name = ''.join(c for c in snapshot.get('activeProfileName', '') if not unicodedata.category(c).startswith('C'))[:80]
    if not name: return None
    return 'profile:' + name + (' (paused)' if snapshot.get('blocked') else '')


def render(output, base, snapshot):
    label = profile_label(base, snapshot)
    if not label: return output
    text = output.decode('utf-8', 'surrogateescape')
    positions, cursor = [], 0
    for control in ANSI.finditer(text):
        positions.extend(range(cursor, control.start())); cursor = control.end()
    positions.extend(range(cursor, len(text)))
    visible = ''.join(text[i] for i in positions)
    if not visible.strip(): return output
    endpoint = urlsplit(base)
    # Only exact owned URLs/authorities; leave other services, numbers and styling alone.
    choices = sorted({endpoint.scheme + '://' + endpoint.netloc, endpoint.netloc}, key=len, reverse=True)
    pattern = r'(?:(?:直連|(?<!\w)direct(?: connection)?)\s+)?(?<![\w.:/\-])(?:' + re.escape(base) + '|' + '(?:' + '|'.join(re.escape(v) for v in choices) + r')(?![\w.:/\-]))'
    matches = list(re.finditer(pattern, visible, flags=re.IGNORECASE))
    changed = text
    for match in reversed(matches):
        start, end = positions[match.start()], positions[match.end() - 1] + 1
        controls = ''.join(ANSI.findall(text[start:end]))
        changed = changed[:start] + controls + label + changed[end:]
    if not matches:
        ending = '\n' if text.endswith('\n') else ''
        changed = text[:-1] + ' · ' + label + ending if ending else text + ' · ' + label
    return changed.encode('utf-8', 'surrogateescape')


def delegate(command, payload):
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        process = subprocess.Popen(['/bin/sh', '-c', command], stdin=subprocess.PIPE, stdout=out, stderr=err, start_new_session=True)
        try: process.communicate(payload, timeout=3)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL); process.wait()
        out.seek(0); err.seek(0)
        return out.read(LIMIT), err.read(16384), process.returncode


def main():
    directory, key = Path(sys.argv[1]), sys.argv[2]
    payload = sys.stdin.buffer.read(LIMIT + 1)
    record = load(directory / 'records.json')[key]
    original = record.get('originalStatusLine')
    command = original.get('command') if isinstance(original, dict) else None
    has_command = isinstance(command, str)
    output, errors, code = delegate(command, payload) if has_command else (b'', b'', 0)
    if errors: sys.stderr.buffer.write(errors)
    try:
        settings = load(record['settingsPath'])
        base = os.environ.get('ANTHROPIC_BASE_URL', settings.get('env', {}).get('ANTHROPIC_BASE_URL', ''))
        snapshot = load(directory / 'display.json')
        # A crashed service's last selection expires with its local heartbeat.
        heartbeat = snapshot.get('updatedAt', 0)
        active = 0 <= time.time() - heartbeat <= 20
        if active and len(payload) <= LIMIT and isinstance(base, str):
            if not has_command:
                label = profile_label(base, snapshot)
                if label: output = (label + '\n').encode()
            else: output = render(output, base, snapshot)
    except (OSError, ValueError, TypeError, KeyError): pass
    sys.stdout.buffer.write(output)
    return code if 0 <= code <= 255 else 1


if __name__ == '__main__':
    try: raise SystemExit(main())
    except (OSError, ValueError, KeyError, IndexError): raise SystemExit(1)
