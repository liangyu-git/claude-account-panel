#!/usr/bin/python3
"""Local control CLI; never reads or prints Claude OAuth credentials."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import urllib.error
import urllib.request

DIRECTORY = Path.home() / 'Library/Application Support/Claude Account Panel'


def request(action=None):
    connection = json.loads((DIRECTORY / 'connection.json').read_text())
    url = f'http://127.0.0.1:{connection["port"]}/' + ('state' if action is None else 'action')
    body = json.dumps(action).encode() if action is not None else None
    message = urllib.request.Request(url, data=body, headers={'Authorization': 'Bearer ' + connection['controlToken'], 'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(message, timeout=15) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        payload = json.loads(error.read())
        raise ValueError(payload.get('error', '操作未完成'))


def find_account(state, name):
    matches = [a for a in state['accounts'] if name in (a['id'], a['name'])]
    if len(matches) != 1:
        raise ValueError('找不到帳號，請先執行 claude-account status')
    return matches[0]['id']


def main():
    parser = argparse.ArgumentParser(description='Claude Accounts：全域帳號、用量與喚醒控制')
    commands = parser.add_subparsers(dest='command', required=True)
    status = commands.add_parser('status', help='顯示帳號與用量')
    status.add_argument('--json', action='store_true')
    use = commands.add_parser('use', help='手動指定全部受管理 session 的帳號')
    use.add_argument('account')
    commands.add_parser('auto', help='恢復自動切換')
    commands.add_parser('refresh', help='更新所有帳號用量')
    wake = commands.add_parser('wake', help='立即喚醒指定帳號')
    wake.add_argument('account')
    login = commands.add_parser('login', help='開啟指定帳號的官方登入頁')
    login.add_argument('account')
    commands.add_parser('open', help='開啟選單列面板')
    commands.add_parser('enable', help='啟用全域帳號轉送')
    commands.add_parser('disable', help='停用全域轉送並還原直接連線')
    commands.add_parser('uninstall', help='停止新服務，還原連線與原本 wakeup；保留帳號、對話及原始碼')
    args = parser.parse_args()
    if args.command == 'open':
        subprocess.run(['/usr/bin/open', '-a', str(Path.home() / 'Applications/Claude Account Panel.app')], check=True)
        return
    if args.command == 'uninstall':
        subprocess.run([sys.executable, str(Path(__file__).resolve().with_name('uninstall.py'))], check=True)
        return
    state = request()
    if args.command == 'status':
        if args.json:
            print(json.dumps(state, ensure_ascii=False, indent=2))
            return
        print('模式：' + ('自動' if state['mode'] == 'auto' else '手動') + ' · 全域切換：' + ('啟用' if state['routingEnabled'] else '停用'))
        for account in state['accounts']:
            windows = account.get('usage', {})
            values = []
            for key, label in (('five_hour', '5h'), ('seven_day', '7d')):
                value = windows.get(key)
                values.append(label + ': ' + (f'{value["usedPercentage"]:.1f}%' if value else '—'))
            print(('→ ' if account['id'] == state['activeAccount'] else '  ') + account['name'] + ' · ' + ' · '.join(values) + ' · ' + account['authStatus'])
        return
    actions = {'auto': 'auto', 'refresh': 'refresh', 'wake': 'wakeup', 'use': 'select', 'login': 'login', 'enable': 'activate', 'disable': 'deactivate'}
    body = {'action': actions[args.command]}
    if hasattr(args, 'account'):
        body['accountId'] = find_account(state, args.account)
    updated = request(body)
    print('已完成。' if args.command not in ('wake', 'login', 'refresh') else '已開始，結果請查看選單列面板。')


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, urllib.error.URLError) as error:
        print(str(error) if isinstance(error, ValueError) else '無法連接本機帳號服務，請開啟 Claude Account Panel。', file=sys.stderr)
        raise SystemExit(1)
