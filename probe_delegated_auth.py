"""Verify official-CLI login delegation without reading Keychain or invoking a real model."""
import http.client
import json
from pathlib import Path
import tempfile
import threading

from backend import Controller, Server, Handler


def main():
    with tempfile.TemporaryDirectory(prefix='claude-delegated-auth-', dir='/private/tmp') as directory:
        controller = Controller(directory, '', str(Path.home() / '.local/bin/claude'))
        server = Server(('127.0.0.1', 0), Handler)
        server.controller = controller
        controller.port = server.server_port
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            for account in controller.config['accounts']:
                credential = controller.get_credential(account['id'])
                connection = http.client.HTTPSConnection('api.anthropic.com', timeout=20)
                try:
                    connection.request('GET', '/api/oauth/profile', headers={'Authorization': 'Bearer ' + credential['accessToken'], 'anthropic-beta': 'oauth-2025-04-20', 'Accept': 'application/json', 'User-Agent': 'ClaudeAccountPanel/1.0.1'})
                    response = connection.getresponse()
                    payload = json.loads(response.read(1024 * 1024))
                    actual = payload.get('account', {}).get('uuid')
                    expected = controller.account_info(account).get('accountUuid')
                    print(json.dumps({'account': account['id'], 'officialCLISynchronized': True, 'profileHTTPStatus': response.status, 'profileIdentityMatches': bool(actual and actual == expected)}, ensure_ascii=False), flush=True)
                    if response.status != 200 or not actual or actual != expected:
                        raise SystemExit('Delegated account identity was not verified.')
                finally:
                    connection.close()
        finally:
            controller.stopping.set()
            server.shutdown()
            server.server_close()
            thread.join()


if __name__ == '__main__':
    main()
