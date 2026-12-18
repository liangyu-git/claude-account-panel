"""Local-only Claude Code settings reload compatibility check; no real credentials."""
import json
import os
from pathlib import Path
import queue
import subprocess
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


hits = []


class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, *args):
        pass

    def do_GET(self):
        body = b'{}'
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    do_HEAD = do_GET

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get('Content-Length', '0')))
        if not self.path.startswith('/v1/messages'):
            self.do_GET()
            return
        request = json.loads(body)
        if self.path.startswith('/v1/messages/count_tokens'):
            data = b'{"input_tokens":1}'
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        hits.append(self.server.label)
        events = [
            {'type': 'message_start', 'message': {'id': 'msg_local_probe', 'type': 'message', 'role': 'assistant', 'content': [], 'model': request['model'], 'stop_reason': None, 'stop_sequence': None, 'usage': {'input_tokens': 1, 'output_tokens': 0}}},
            {'type': 'content_block_start', 'index': 0, 'content_block': {'type': 'text', 'text': ''}},
            {'type': 'content_block_delta', 'index': 0, 'delta': {'type': 'text_delta', 'text': 'OK'}},
            {'type': 'content_block_stop', 'index': 0},
            {'type': 'message_delta', 'delta': {'stop_reason': 'end_turn', 'stop_sequence': None}, 'usage': {'output_tokens': 1}},
            {'type': 'message_stop'},
        ]
        data = ''.join('event: ' + e['type'] + '\ndata: ' + json.dumps(e) + '\n\n' for e in events).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'text/event-stream')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)
        self.wfile.flush()


def main():
    servers = []
    process = None
    try:
        for label in ('before', 'after'):
            server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
            server.daemon_threads = True
            server.label = label
            servers.append(server)
            threading.Thread(target=server.serve_forever, daemon=True).start()
        with tempfile.TemporaryDirectory(prefix='claude-local-reload-', dir='/private/tmp') as directory:
            profile = Path(directory) / 'profile'
            profile.mkdir()
            settings = profile / 'settings.json'

            def point_to(server):
                settings.write_text(json.dumps({'env': {'ANTHROPIC_BASE_URL': f'http://127.0.0.1:{server.server_port}'}}))

            point_to(servers[0])
            env = dict(os.environ)
            for name in ('CLAUDE_CODE_OAUTH_TOKEN', 'ANTHROPIC_AUTH_TOKEN', 'ANTHROPIC_BASE_URL', 'ANTHROPIC_PROFILE'):
                env.pop(name, None)
            env.update(CLAUDE_CONFIG_DIR=str(profile), ANTHROPIC_API_KEY='sk-ant-local-only-probe', CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC='1', DISABLE_TELEMETRY='1', DISABLE_ERROR_REPORTING='1')
            process = subprocess.Popen([str(Path.home() / '.local/bin/claude'), '-p', '--input-format', 'stream-json', '--output-format', 'stream-json', '--verbose', '--model', 'claude-sonnet-4-6', '--system-prompt', 'Reply OK.', '--tools', '', '--strict-mcp-config', '--mcp-config', '{"mcpServers":{}}', '--no-session-persistence'], cwd=directory, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
            output = queue.Queue()

            def read_output():
                for line in process.stdout:
                    try:
                        output.put(json.loads(line))
                    except ValueError:
                        pass

            threading.Thread(target=read_output, daemon=True).start()

            def send_and_wait():
                process.stdin.write(json.dumps({'type': 'user', 'message': {'role': 'user', 'content': 'Reply OK.'}}) + '\n')
                process.stdin.flush()
                deadline = time.monotonic() + 40
                while time.monotonic() < deadline:
                    if process.poll() is not None:
                        raise RuntimeError(f'CLI exited: {process.returncode}')
                    try:
                        message = output.get(timeout=1)
                    except queue.Empty:
                        continue
                    if message.get('type') == 'result':
                        if message.get('is_error'):
                            raise RuntimeError('CLI reported an error in the isolated probe')
                        return
                raise TimeoutError('Timed out waiting for local mock response')

            send_and_wait()
            point_to(servers[1])
            time.sleep(3)
            send_and_wait()
            print(json.dumps({'local_mock_routes': hits, 'live_base_url_reload': hits == ['before', 'after']}))
    finally:
        if process is not None and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
        for server in servers:
            server.shutdown()
            server.server_close()


if __name__ == '__main__':
    main()
