#!/usr/bin/python3
"""One-time installation. Authorize credentials before taking over any live session."""
import json
import os
from pathlib import Path
import plistlib
import shlex
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request

from backend import atomic_json, default_config, read_json


def main():
    os.umask(0o077)
    staging = Path(__file__).resolve().parent
    home = Path.home()
    source = home / 'ClaudeAccountPanel'
    bundle = home / 'Applications/Claude Account Panel.app'
    data_dir = home / 'Library/Application Support/Claude Account Panel'
    launcher = home / '.local/bin/claude-account'
    agents = home / 'Library/LaunchAgents'
    service_label = 'local.example.claude-account-panel.service'
    ui_label = 'local.example.claude-account-panel.ui'
    domain = f'gui/{os.getuid()}'
    for path in (source, bundle, data_dir, launcher, agents / (service_label + '.plist'), agents / (ui_label + '.plist')):
        if os.path.lexists(path):
            raise SystemExit(f'Refusing to overwrite an existing installation: {path}')
    staged_bundle = staging / 'build/Claude Account Panel.app'
    if not staged_bundle.is_dir():
        raise SystemExit('Build the native app before installation.')
    source.mkdir(mode=0o700)
    for name in ('backend.py', 'main.swift', 'PanelPlacement.swift', 'panelctl.py', 'uninstall.py', 'test_backend.py', 'probe_reload.py', 'probe_delegated_auth.py', 'README.md', 'build.sh', 'install.py'):
        shutil.copyfile(staging / name, source / name)
        (source / name).chmod(0o700 if name.endswith('.sh') else 0o600)
    shutil.copytree(staging / 'tests', source / 'tests')
    bundle.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(staged_bundle, bundle)
    executable = bundle / 'Contents/MacOS/ClaudeAccountPanel'
    executable.chmod(0o755)
    data_dir.mkdir(mode=0o700, parents=True)
    backups = data_dir / 'backups'
    backups.mkdir(mode=0o700)
    config = default_config()
    original_agent = agents / 'com.team.claudewakeup.plist'
    if original_agent.exists():
        shutil.copyfile(original_agent, backups / original_agent.name)
        old = plistlib.loads(original_agent.read_bytes())
        schedule = old.get('StartCalendarInterval', [])
        if isinstance(schedule, dict):
            schedule = [schedule]
        times = sorted({f'{entry["Hour"]:02d}:{entry["Minute"]:02d}' for entry in schedule if 'Hour' in entry and 'Minute' in entry})
        if times:
            for account in config['accounts']:
                account['wakeup']['times'] = times
    for account in config['accounts']:
        path = (Path(account['configDir']) if account['configDir'] else home / '.claude') / 'settings.json'
        if path.exists():
            shutil.copyfile(path, backups / (account['id'] + '-settings.json'))
    atomic_json(data_dir / 'config.json', config)
    agents.mkdir(parents=True, exist_ok=True)
    for name in ('service.out.log', 'service.err.log', 'ui.out.log', 'ui.err.log'):
        path = data_dir / name
        path.touch(mode=0o600)

    service = {
        'Label': service_label,
        'ProgramArguments': ['/usr/bin/python3', str(source / 'backend.py'), '--data-dir', str(data_dir), '--app-executable', str(executable), '--claude-path', str(home / '.local/bin/claude')],
        'RunAtLoad': True, 'KeepAlive': True, 'ThrottleInterval': 10,
        'WorkingDirectory': str(source),
        'StandardOutPath': str(data_dir / 'service.out.log'), 'StandardErrorPath': str(data_dir / 'service.err.log'),
        'EnvironmentVariables': {'PYTHONDONTWRITEBYTECODE': '1', 'PATH': '/usr/bin:/bin:/usr/sbin:/sbin:/opt/homebrew/bin:/usr/local/bin'},
    }
    ui = {
        'Label': ui_label, 'ProgramArguments': [str(executable), '--show'], 'RunAtLoad': True,
        'StandardOutPath': str(data_dir / 'ui.out.log'), 'StandardErrorPath': str(data_dir / 'ui.err.log'),
    }
    for name, definition in ((service_label, service), (ui_label, ui)):
        path = agents / (name + '.plist')
        path.write_bytes(plistlib.dumps(definition))
        path.chmod(0o600)
    launcher.write_text('#!/bin/sh\nexec /usr/bin/python3 ' + shlex.quote(str(source / 'panelctl.py')) + ' "$@"\n')
    launcher.chmod(0o755)
    subprocess.run(['/bin/launchctl', 'bootstrap', domain, str(agents / (service_label + '.plist'))], check=True, capture_output=True)

    def control(action=None):
        connection = read_json(data_dir / 'connection.json')
        path = '/action' if action else '/state'
        request = urllib.request.Request(f'http://127.0.0.1:{connection["port"]}' + path, data=json.dumps(action).encode() if action else None, headers={'Authorization': 'Bearer ' + connection['controlToken'], 'Content-Type': 'application/json'})
        with urllib.request.urlopen(request, timeout=10) as response:
            return json.load(response)

    state = None
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        try:
            state = control()
            if all(a['authStatus'] == 'ready' and bool(a['usage']) for a in state['accounts']):
                break
        except (OSError, TypeError, ValueError):
            pass
        time.sleep(1)
    if state and all(a['authStatus'] == 'ready' and bool(a['usage']) for a in state['accounts']):
        state = control({'action': 'activate'})
    if state is None:
        raise SystemExit('Service did not start; original wakeup and account routes are unchanged.')
    if original_agent.exists():
        subprocess.run(['/bin/launchctl', 'bootout', domain + '/com.team.claudewakeup'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        # Archive the file too, preventing a duplicate job at the next login.
        original_agent.unlink()
    state = control({'action': 'enable-scheduling'})
    atomic_json(data_dir / 'install-receipt.json', {'version': '1.0.3', 'installedAt': time.time(), 'source': str(source), 'bundle': str(bundle), 'originalWakeupBackedUp': (backups / 'com.team.claudewakeup.plist').exists()})
    subprocess.run(['/bin/launchctl', 'bootstrap', domain, str(agents / (ui_label + '.plist'))], check=True, capture_output=True)
    print(json.dumps({'installed': True, 'routingEnabled': state['routingEnabled'], 'activeAccount': state['activeAccount'], 'mode': state['mode'], 'accounts': [{'id': a['id'], 'authStatus': a['authStatus'], 'usage': a['usage'], 'usageError': a['usageError']} for a in state['accounts']]}, ensure_ascii=False, indent=2), flush=True)


if __name__ == '__main__':
    main()
