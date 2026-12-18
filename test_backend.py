import copy
import gzip
import http.client
from http import HTTPStatus
from email.message import Message
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import backend


def snapshot(used=20, weekly=20, now=1000, reset=2000):
    return {'authStatus': 'ready', 'lastUsageAt': now, 'usage': {
        'five_hour': {'usedPercentage': used, 'resetsAt': reset, 'observedAt': now, 'notStarted': False},
        'seven_day': {'usedPercentage': weekly, 'resetsAt': now + 8000, 'observedAt': now, 'notStarted': False},
    }}


class RuleTests(unittest.TestCase):
    def setUp(self):
        self.config = backend.default_config()
        self.snapshots = {'personal': snapshot(), 'work': snapshot()}

    def choose(self, blocks=None, now=1000):
        return backend.choose_account(self.config, self.snapshots, blocks or {}, now)[0]

    def test_prefers_personal(self):
        self.config['activeAccount'] = 'work'
        self.assertEqual(self.choose(), 'personal')

    def test_exactly_ninety_switches(self):
        self.snapshots['personal'] = snapshot(90)
        self.assertEqual(self.choose(), 'work')

    def test_weekly_limit_also_switches(self):
        self.snapshots['personal'] = snapshot(10, 90)
        self.assertEqual(self.choose(), 'work')

    def test_model_weekly_limit_can_be_included_or_ignored(self):
        self.snapshots['personal']['usage']['seven_day_opus'] = {'usedPercentage': 90, 'resetsAt': 2000, 'observedAt': 1000}
        self.assertEqual(self.choose(), 'work')
        self.config['includeModelLimits'] = False
        self.assertEqual(self.choose(), 'personal')

    def test_individual_threshold(self):
        self.config['accounts'][0]['thresholdFiveHour'] = 75
        self.snapshots['personal'] = snapshot(75)
        self.assertEqual(self.choose(), 'work')

    def test_manual_is_pinned_even_after_reset(self):
        self.config.update(mode='manual', activeAccount='work')
        self.assertEqual(self.choose(), 'work')

    def test_stale_fallback_is_not_capacity(self):
        self.snapshots['personal'] = snapshot(90)
        self.snapshots['work'] = snapshot(now=100)
        self.assertEqual(self.choose(), 'personal')

    def test_monitoring_outage_does_not_force_account_switch(self):
        self.snapshots['personal'] = snapshot(10, now=100)
        self.assertEqual(self.choose(), 'personal')

    def test_unknown_fallback_is_not_capacity(self):
        self.snapshots['personal'] = snapshot(90)
        self.snapshots['work'] = {}
        self.assertEqual(self.choose(), 'personal')

    def test_expired_window_is_not_assumed_zero(self):
        self.config['activeAccount'] = 'work'
        self.snapshots['personal'] = snapshot(90, reset=999)
        self.assertEqual(self.choose(), 'work')

    def test_waits_for_actual_reset_not_small_usage_correction(self):
        self.config['activeAccount'] = 'work'
        self.snapshots['personal'] = snapshot(88)
        self.assertEqual(self.choose({'personal': {'five_hour': 2000}}), 'work')

    def test_returns_after_fresh_reset(self):
        self.config['activeAccount'] = 'work'
        self.snapshots['personal'] = snapshot(1, now=2001, reset=3800)
        self.snapshots['work'] = snapshot(20, now=2001, reset=4000)
        self.assertEqual(self.choose({'personal': {'five_hour': 2000}}, now=2001), 'personal')

    def test_weekly_block_is_not_cleared_by_five_hour_reset(self):
        self.config['activeAccount'] = 'work'
        self.snapshots['personal'] = snapshot(0, 88, now=2001, reset=3800)
        self.snapshots['work'] = snapshot(20, now=2001, reset=4000)
        self.assertEqual(self.choose({'personal': {'five_hour': 2000, 'seven_day': 9000}}, now=2001), 'work')

    def test_optional_return_rule(self):
        self.config.update(activeAccount='work', returnAfterReset=False)
        self.assertEqual(self.choose(), 'work')

    def test_null_window_is_explicitly_not_started(self):
        result = backend.normalize_usage({'five_hour': None, 'seven_day': {'utilization': 25, 'resets_at': '2026-12-20T00:00:00Z'}}, 1000)
        self.assertTrue(result['five_hour']['notStarted'])
        self.assertEqual(result['seven_day']['usedPercentage'], 25)

    def test_empty_or_invalid_response_is_not_zero_usage(self):
        for body in ({}, {'error': 'error'}, {'five_hour': {'utilization': True}}, {'five_hour': {'utilization': -1}}, {'five_hour': {'utilization': 101}}):
            with self.subTest(body=body), self.assertRaises(ValueError):
                backend.normalize_usage(body)

    def test_metadata_only_does_not_rewrite_conversation(self):
        original = {'metadata': {'user_id': json.dumps({'account_uuid': 'source-account', 'session_id': 'session-1'})}, 'messages': [{'role': 'user', 'content': 'source-account'}], 'system': [{'type': 'text', 'text': 'source-account'}]}
        result = json.loads(backend.rewrite_metadata(json.dumps(original).encode(), {}, {'accountUuid': 'target-account'}, [{'accountUuid': 'source-account'}]))
        self.assertEqual(json.loads(result['metadata']['user_id'])['account_uuid'], 'target-account')
        self.assertEqual(result['messages'], original['messages'])
        self.assertEqual(result['system'], original['system'])

    def test_gzip_requests_preserve_encoding(self):
        source = gzip.compress(b'{"metadata":{"user_id":"source-account"}}')
        result = backend.rewrite_metadata(source, {'Content-Encoding': 'gzip'}, {'accountUuid': 'target-account'}, [{'accountUuid': 'source-account'}])
        self.assertEqual(json.loads(gzip.decompress(result))['metadata']['user_id'], 'target-account')


class CredentialCircuitBreakerTests(unittest.TestCase):
    def test_failed_cli_sync_does_not_retry_until_requested(self):
        with tempfile.TemporaryDirectory(dir='/private/tmp') as directory:
            controller = backend.Controller(directory, '/fake/helper', '/fake/claude')
            with patch.object(controller, 'sync_login', side_effect=ValueError('CLI unavailable')) as run:
                for _ in range(50):
                    with self.assertRaises(ValueError):
                        controller.get_credential('personal')
                self.assertEqual(run.call_count, 1)
                with self.assertRaises(ValueError):
                    controller.get_credential('personal', allow_ui=True)
                self.assertEqual(run.call_count, 2)

    def test_timed_out_cli_sync_also_stops_retrying(self):
        with tempfile.TemporaryDirectory(dir='/private/tmp') as directory:
            controller = backend.Controller(directory, '/fake/helper', '/fake/claude')
            with patch.object(controller, 'sync_login', side_effect=backend.subprocess.TimeoutExpired('claude', 25)) as run:
                for _ in range(50):
                    with self.assertRaises(ValueError):
                        controller.get_credential('personal')
                self.assertEqual(run.call_count, 1)

    def test_cached_token_avoids_repeated_cli_processes(self):
        with tempfile.TemporaryDirectory(dir='/private/tmp') as directory:
            controller = backend.Controller(directory, '/fake/helper', '/fake/claude')
            controller.credentials['personal'] = {'readAt': time.time() - 120, 'expiresAt': time.time() + 3600, 'accessToken': 'test-only'}
            with patch.object(controller, 'sync_login') as run:
                for _ in range(50):
                    self.assertEqual(controller.get_credential('personal')['accessToken'], 'test-only')
                self.assertEqual(run.call_count, 0)


class FakeResponse:
    def __init__(self, status=200, percentage=None, pause=0):
        self.status = status
        self.headers = Message()
        self.headers['Content-Type'] = 'text/event-stream'
        if percentage is not None:
            self.headers['anthropic-ratelimit-unified-5h-utilization'] = str(percentage / 100)
            self.headers['anthropic-ratelimit-unified-5h-reset'] = str(int(time.time() + 3600))
        self.parts = [b'data: first\n\n', b'data: last\n\n']
        self.pause = pause
        self.reads = 0

    def getheaders(self):
        return list(self.headers.items())

    def read(self, count):
        return b'error'

    def read1(self, count):
        if self.reads == 1 and self.pause:
            time.sleep(self.pause)
        self.reads += 1
        return self.parts.pop(0) if self.parts else b''


class RelayTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix='claude-panel-tests-', dir='/private/tmp')
        self.controller = backend.Controller(self.directory.name, '/unused/helper', '/unused/claude')
        now = time.time()
        self.controller.snapshots = {'personal': snapshot(now=now, reset=now+3600), 'work': snapshot(now=now, reset=now+3600)}
        self.controller.get_credential = lambda account_id, **kwargs: {'accessToken': 'secret-' + account_id}
        self.controller.account_info = lambda account: {'accountUuid': account['id'] + '-uuid'}
        self.server = backend.Server(('127.0.0.1', 0), backend.Handler)
        self.server.controller = self.controller
        self.controller.port = self.server.server_port
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.outbound = []
        self.responses = []
        outer = self

        class Connection:
            def __init__(self, *args, **kwargs):
                pass
            def request(self, method, path, body=None, headers=None):
                outer.outbound.append({'method': method, 'path': path, 'body': body, 'headers': headers})
            def getresponse(self):
                return outer.responses.pop(0) if outer.responses else FakeResponse()
            def close(self):
                pass
        self.patcher = patch('backend.http.client.HTTPSConnection', Connection)
        self.patcher.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        self.patcher.stop()
        self.directory.cleanup()

    def connection(self):
        return http.client.HTTPConnection('127.0.0.1', self.server.server_port, timeout=5)

    def send(self):
        connection = self.connection()
        connection.request('POST', '/relay/' + self.controller.config['relayToken'] + '/v1/messages?beta=true', body=b'{"metadata":{"user_id":"personal-uuid"},"messages":[]}', headers={'Content-Type': 'application/json', 'Authorization': 'Bearer source-secret', 'anthropic-beta': 'existing-beta'})
        return connection, connection.getresponse()

    def test_switch_applies_to_next_request_and_preserves_inflight_stream(self):
        self.responses = [FakeResponse(percentage=90), FakeResponse()]
        connection, response = self.send()
        self.assertEqual(response.read(), b'data: first\n\ndata: last\n\n')
        connection.close()
        self.assertEqual(self.controller.config['activeAccount'], 'work')
        connection, response = self.send()
        response.read(); connection.close()
        self.assertEqual([r['headers']['Authorization'] for r in self.outbound], ['Bearer secret-personal', 'Bearer secret-work'])
        self.assertEqual(json.loads(self.outbound[1]['body'])['metadata']['user_id'], 'work-uuid')
        self.assertIn('existing-beta', self.outbound[1]['headers']['anthropic-beta'])
        self.assertNotIn('secret-personal', json.dumps(self.controller.public_state()))

    def test_sse_arrives_before_stream_finishes(self):
        self.responses = [FakeResponse(pause=1.2)]
        started = time.monotonic()
        connection, response = self.send()
        self.assertEqual(response.readline(), b'data: first\n')
        self.assertLess(time.monotonic() - started, 0.9)
        self.assertIn(b'data: last', response.read())
        connection.close()

    def test_rejected_429_retries_once_on_other_account(self):
        self.responses = [FakeResponse(status=429), FakeResponse()]
        connection, response = self.send()
        self.assertEqual(response.status, 200)
        response.read(); connection.close()
        self.assertEqual([r['headers']['Authorization'] for r in self.outbound], ['Bearer secret-personal', 'Bearer secret-work'])

    def test_all_accounts_at_threshold_do_not_make_model_request(self):
        now = time.time()
        for key in self.controller.snapshots:
            self.controller.snapshots[key] = snapshot(90, now=now, reset=now+3600)
        connection, response = self.send()
        self.assertEqual(response.status, 429)
        response.read(); connection.close()
        self.assertEqual(self.outbound, [])

    def test_control_endpoint_rejects_browser_origin(self):
        connection = self.connection()
        connection.request('POST', '/action', body=b'{"action":"auto"}', headers={'Authorization': 'Bearer ' + self.controller.config['controlToken'], 'Origin': 'http://evil.invalid'})
        response = connection.getresponse()
        self.assertEqual(response.status, 403)
        response.read(); connection.close()

    def test_control_state_requires_secret(self):
        connection = self.connection()
        connection.request('GET', '/state')
        response = connection.getresponse()
        self.assertEqual(response.status, 404)
        response.read(); connection.close()

    def test_invalid_rule_update_is_transactional(self):
        before = copy.deepcopy(self.controller.config)
        with self.assertRaises(ValueError):
            self.controller.action({'action': 'rules', 'preferredAccount': 'personal', 'thresholdFiveHour': 70, 'thresholdSevenDay': 120, 'pollSeconds': 60, 'returnAfterReset': True})
        self.assertEqual(self.controller.config, before)

    def test_cli_bootstrap_is_local_and_never_fakes_model_success(self):
        event = threading.Event()
        pending = {'event': event, 'refresh': False, 'challenged': False, 'credential': None}
        self.controller.pending_captures['personal'] = pending
        connection = self.connection()
        connection.request('POST', '/capture/' + self.controller.config['relayToken'] + '/personal/v1/messages?beta=true', body=b'{"messages":[]}', headers={'Authorization': 'Bearer bootstrap-test-only-token'})
        response = connection.getresponse()
        self.assertEqual(response.status, 400)
        response.read(); connection.close()
        self.assertTrue(event.is_set())
        self.assertEqual(pending['credential']['accessToken'], 'bootstrap-test-only-token')
        self.assertEqual(self.outbound, [])
        self.assertNotIn('bootstrap-test-only-token', json.dumps(self.controller.public_state()))


if __name__ == '__main__':
    unittest.main(verbosity=2)
