import copy
import hashlib
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from cap.statusline import StatusLines
from cap.statusline_runner import render
from cap.storage import StorageConflict, atomic_json, read_json
from tests.test_runtime import RuntimeFixture


class StatusLineTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name); self.directory = self.root / 'state'
        self.profile = self.root / 'profile with spaces'; self.profile.mkdir()
        self.account = {'id': 'personal', 'configDir': str(self.profile), 'name': 'personal'}
        self.lines = StatusLines(self.directory, self.root)
        self.base = 'http://127.0.0.1:54321/relay/synthetic-local-capability/personal'

    def snapshot(self, name='personal'):
        return {'routingEnabled': True, 'blocked': False, 'activeProfileName': name, 'updatedAt': time.time(),
                'targets': {hashlib.sha256(self.base.encode()).hexdigest(): True}}

    def install(self, original=None):
        value = {'env': {'ANTHROPIC_BASE_URL': self.base, 'KEEP': 'yes'}, 'model': 'keep-model'}
        if original is not None: value['statusLine'] = original
        atomic_json(self.profile / 'settings.json', value)
        self.lines.reconcile([self.account])
        atomic_json(self.lines.directory / 'display.json', self.snapshot())
        return value

    def run_line(self, payload=b'{"model":{"display_name":"test"}}', **environment):
        command = read_json(self.profile / 'settings.json')['statusLine']['command']
        env = dict(os.environ, **environment)
        if 'ANTHROPIC_BASE_URL' not in environment: env.pop('ANTHROPIC_BASE_URL', None)
        return subprocess.run(shlex.split(command), input=payload, capture_output=True, cwd=self.root, env=env, timeout=6)

    def test_preserves_original_command_stdin_cwd_and_styling_and_restores_exact_object(self):
        script = self.root / 'original.py'
        script.write_text("import sys,json,os\nx=json.load(sys.stdin)\nassert os.getcwd()==x['cwd']\nprint('\\033[36m'+x['model']+'\\033[0m · ctx 42% · 直連 127.0.0.1:54321 · $1.23')\n")
        original = {'type': 'command', 'command': shlex.join([sys.executable, str(script)]), 'padding': 2, 'refreshInterval': 5}
        before = self.install(original); script_before = script.read_bytes()
        result = self.run_line(json.dumps({'model': 'Sonnet', 'cwd': str(self.root.resolve())}).encode())
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.decode(), '\033[36mSonnet\033[0m · ctx 42% · profile:personal · $1.23\n')
        self.assertEqual(script.read_bytes(), script_before)
        self.lines.reconcile([])
        self.assertEqual(read_json(self.profile / 'settings.json'), before)
        self.assertTrue((self.lines.directory / 'records.json').exists())

    def test_no_status_line_requires_install_and_disabling_removes_only_owned_field(self):
        self.assertFalse((self.profile / 'settings.json').exists())
        before = self.install()
        self.assertEqual(self.run_line().stdout, b'profile:personal\n')
        self.lines.reconcile([])
        self.assertEqual(read_json(self.profile / 'settings.json'), before)

    def test_hidden_lines_remain_hidden_and_non_route_content_gets_only_a_label(self):
        self.install({'type': 'command', 'command': 'printf ""'})
        self.assertEqual(self.run_line().stdout, b'')
        self.lines.reconcile([])
        self.install({'type': 'command', 'command': 'printf "model only\\n"'})
        self.assertEqual(self.run_line().stdout, b'model only \xc2\xb7 profile:personal\n')
        self.assertEqual(render(b'\x1b[0m\n', self.base, self.snapshot()), b'\x1b[0m\n')
        self.lines.reconcile([])
        self.install({'type': 'command', 'command': ''})
        self.assertEqual(self.run_line().stdout, b'')

    def test_switching_is_local_no_network_and_honors_environment_override_and_service_staleness(self):
        self.install()
        atomic_json(self.lines.directory / 'display.json', self.snapshot('work'))
        self.assertEqual(self.run_line().stdout, b'profile:work\n')
        self.assertEqual(self.run_line(ANTHROPIC_BASE_URL='https://another-provider.invalid').stdout, b'')
        value = self.snapshot(); value['updatedAt'] -= 60
        atomic_json(self.lines.directory / 'display.json', value)
        self.assertEqual(self.run_line().stdout, b'')

    def test_other_tool_changes_are_never_overwritten(self):
        self.install({'type': 'command', 'command': 'printf original'})
        settings = read_json(self.profile / 'settings.json')
        settings['statusLine'] = {'type': 'command', 'command': 'printf another-tool'}
        atomic_json(self.profile / 'settings.json', settings)
        with self.assertRaises(StorageConflict): self.lines.reconcile([self.account])
        self.lines.reconcile([])
        self.assertEqual(read_json(self.profile / 'settings.json'), settings)

    def test_later_padding_edits_survive_without_leaving_a_wrapper_command(self):
        self.install({'type': 'command', 'command': 'printf original', 'padding': 2})
        settings = read_json(self.profile / 'settings.json'); settings['statusLine']['padding'] = 5
        settings['statusLine']['futureField'] = 'keep'
        atomic_json(self.profile / 'settings.json', settings)
        self.lines.reconcile([self.account])
        self.assertEqual(read_json(self.profile / 'settings.json')['statusLine']['padding'], 5)
        self.lines.reconcile([])
        self.assertEqual(read_json(self.profile / 'settings.json')['statusLine'], {'type': 'command', 'command': 'printf original', 'padding': 5, 'futureField': 'keep'})

    def test_whole_batch_preflight_and_rollback_preserve_originals(self):
        original = self.install()
        self.lines.reconcile([])
        second = self.root / 'second'; second.mkdir(); path = second / 'settings.json'
        atomic_json(path, {'statusLine': {'type': 'command', 'command': 'printf second'}})
        real_write = atomic_json
        def fail(pathname, data):
            if Path(pathname) == path and 'helper.py' in data.get('statusLine', {}).get('command', ''): raise OSError('simulated write failure')
            return real_write(pathname, data)
        with patch('cap.statusline.atomic_json', side_effect=fail), self.assertRaises(OSError):
            self.lines.reconcile([self.account, {'configDir': str(second)}])
        self.assertEqual(read_json(self.profile / 'settings.json'), original)
        self.assertEqual(read_json(path)['statusLine']['command'], 'printf second')

    def test_only_owned_endpoint_is_rewritten_and_labels_cannot_inject_terminal_controls(self):
        snapshot = self.snapshot('work\x1b\n\u202e')
        self.assertEqual(render(b'direct http://127.0.0.1:54321/relay/synthetic-local-capability/personal', self.base, snapshot), b'profile:work')
        self.assertEqual(render(b'other 127.0.0.1:54322', 'https://unmanaged.invalid', snapshot), b'other 127.0.0.1:54322')
        colored = '直連 \x1b[33m127.0.0.1:54321\x1b[0m · ctx 42%'.encode()
        self.assertEqual(render(colored, self.base, self.snapshot()), '\x1b[33mprofile:personal\x1b[0m · ctx 42%'.encode())
        self.assertEqual(render(b'abc127.0.0.1:54321', self.base, self.snapshot()), b'abc127.0.0.1:54321 \xc2\xb7 profile:personal')

    def test_corrupt_restoration_records_block_changes_and_keep_settings(self):
        before = self.install()
        settings = (self.profile / 'settings.json').read_bytes()
        atomic_json(self.lines.directory / 'records.json', {'bad': {'installed': True}})
        with self.assertRaises(StorageConflict): self.lines.reconcile([])
        self.assertEqual((self.profile / 'settings.json').read_bytes(), settings)

    def test_slow_original_command_is_bounded(self):
        self.install({'type': 'command', 'command': 'sleep 30'})
        started = time.monotonic()
        result = self.run_line()
        self.assertNotEqual(result.returncode, 0)
        self.assertLess(time.monotonic() - started, 6)


class RuntimeOnboardingTests(RuntimeFixture):
    def test_failed_config_commit_rolls_back_terminal_and_route_changes_together(self):
        configs = copy.deepcopy(self.runtime.config['accounts'])
        configs[0]['statusLineEnabled'] = True
        real_write = atomic_json
        def fail(path, value):
            if Path(path) == self.directory / 'config.json': raise OSError('simulated config failure')
            return real_write(path, value)
        with patch('cap.config_store.atomic_json', side_effect=fail), self.assertRaises(OSError):
            self.action('update-config', settings={'accounts': configs, 'routingEnabled': True})
        settings = read_json(Path(configs[0]['configDir']) / 'settings.json')
        self.assertNotIn('statusLine', settings)
        self.assertNotIn('ANTHROPIC_BASE_URL', settings.get('env', {}))
        self.assertFalse(self.runtime.config['routingEnabled'])

    def test_uninstall_restores_statusline_before_removing_owned_jobs(self):
        import cap.lifecycle as lifecycle
        configs = copy.deepcopy(self.runtime.config['accounts'])
        configs[0]['statusLineEnabled'] = True
        self.action('update-config', settings={'accounts': configs})
        with patch.object(lifecycle, 'data_directory', return_value=self.directory), patch.object(lifecycle.Path, 'home', return_value=self.root), patch.object(lifecycle, 'launchctl'):
            lifecycle.uninstall()
        self.assertNotIn('statusLine', read_json(Path(configs[0]['configDir']) / 'settings.json'))
        self.assertTrue((self.directory / 'statusline/records.json').exists())

    def test_tour_resumes_without_enabling_integrations_and_completion_is_persisted(self):
        self.action('update-config', settings={'onboardingStep': 2, 'onboardingCompleted': False})
        self.assertFalse(self.runtime.config['routingEnabled'])
        self.assertFalse(self.runtime.config['schedulingEnabled'])
        self.assertEqual(read_json(self.directory / 'config.json')['onboardingStep'], 2)
        self.action('update-config', settings={'onboardingCompleted': True})
        self.assertTrue(read_json(self.directory / 'config.json')['onboardingCompleted'])
        self.assertFalse((self.directory / 'statusline').exists())

    def test_opt_in_labels_follow_switch_and_account_removal_restores_original(self):
        configs = copy.deepcopy(self.runtime.config['accounts'])
        for a in configs: a['statusLineEnabled'] = True
        self.action('update-config', settings={'accounts': configs, 'onboardingStep': 3})
        self.activate()
        self.action('use', accountId='work')
        snapshot = read_json(self.directory / 'statusline/display.json')
        self.assertEqual(snapshot['activeProfileName'], 'Work')
        self.assertTrue(snapshot['routingEnabled'])
        self.action('remove-account', accountId='personal')
        self.assertNotIn('statusLine', read_json(Path(configs[0]['configDir']) / 'settings.json'))
        self.assertEqual(self.runtime.public_state()['onboardingStep'], 3)

    def test_import_does_not_copy_credentials_or_enable_optional_integrations(self):
        profile = self.root / '.claude-imported'; profile.mkdir()
        credentials = profile / '.credentials.json'; credentials.write_text('synthetic-do-not-open')
        self.action('add-account', name='Imported', configDir=str(profile))
        added = next(a for a in self.runtime.config['accounts'] if a['name'] == 'Imported')
        self.assertFalse(added['routeSessions'] or added['statusLineEnabled'] or added['wakeup']['enabled'])
        self.assertEqual(credentials.read_text(), 'synthetic-do-not-open')
        self.assertFalse((self.directory / 'statusline').exists())
