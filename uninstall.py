#!/usr/bin/python3
"""Restore only routing keys owned by this app. Preserve all logins and transcripts."""
import json
import os
from pathlib import Path
import subprocess

from backend import atomic_json, read_json


def main():
    home = Path.home()
    directory = home / 'Library/Application Support/Claude Account Panel'
    agents = home / 'Library/LaunchAgents'
    domain = f'gui/{os.getuid()}'
    for label in ('local.example.claude-account-panel.ui', 'local.example.claude-account-panel.service'):
        subprocess.run(['/bin/launchctl', 'bootout', domain + '/' + label], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        path = agents / (label + '.plist')
        if path.exists():
            destination = directory / 'backups' / (label + '.disabled.plist')
            destination.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            os.replace(path, destination)
    for path_string, backup in read_json(directory / 'route-backups.json', {}).items():
        path = Path(path_string)
        data = read_json(path, {})
        env = data.get('env', {})
        if env.get('ANTHROPIC_BASE_URL') == backup['managedBaseURL']:
            if backup['hadBaseURL']:
                env['ANTHROPIC_BASE_URL'] = backup['oldBaseURL']
            else:
                env.pop('ANTHROPIC_BASE_URL', None)
            atomic_json(path, data)
    config = read_json(directory / 'config.json', {})
    if config:
        config.update(routingEnabled=False, schedulingEnabled=False)
        atomic_json(directory / 'config.json', config)
    old_agent = directory / 'backups/com.team.claudewakeup.plist'
    original_path = agents / 'com.team.claudewakeup.plist'
    if old_agent.exists() and not original_path.exists():
        original_path.write_bytes(old_agent.read_bytes())
        original_path.chmod(0o600)
        subprocess.run(['/bin/launchctl', 'bootstrap', domain, str(original_path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print('已還原各帳號直接連線與原本 wakeup。登入、對話、設定、面板程式與紀錄均保留。')


if __name__ == '__main__':
    main()
