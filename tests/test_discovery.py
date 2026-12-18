import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from cap.discovery import discover_profiles


class DiscoveryTests(unittest.TestCase):
    def test_discovery_is_read_only_deduplicates_current_and_keeps_statusline_presence(self):
        with tempfile.TemporaryDirectory() as d:
            home = Path(d); profile = home / '.claude'; profile.mkdir()
            metadata = home / '.claude.json'; metadata.write_text(json.dumps({'oauthAccount': {'emailAddress': 'person@example.invalid'}}))
            settings = profile / 'settings.json'; settings.write_text(json.dumps({'statusLine': {'type': 'command', 'command': 'printf keep'}}))
            credentials = profile / '.credentials.json'; credentials.write_text('MUST NEVER BE READ')
            before = {p: p.read_bytes() for p in (metadata, settings, credentials)}
            original = Path.read_text
            def guarded(path, *args, **kwargs):
                if path.name == '.credentials.json': raise AssertionError('Credentials must not be opened')
                return original(path, *args, **kwargs)
            with patch.object(Path, 'read_text', guarded):
                found = discover_profiles(home, {'CLAUDE_CONFIG_DIR': str(profile)})
            self.assertEqual(len(found), 1)
            self.assertEqual((found[0]['source'], found[0]['configDir'], found[0]['hasStatusLine']), ('current', None, True))
            self.assertEqual(before, {p: p.read_bytes() for p in before})

    def test_bad_metadata_does_not_hide_profile_and_links_are_skipped(self):
        with tempfile.TemporaryDirectory() as d:
            home = Path(d); profile = home / '.claude-personal'; profile.mkdir()
            (profile / '.claude.json').write_text('not json')
            (home / '.claude-linked').symlink_to(profile, target_is_directory=True)
            found = discover_profiles(home, {})
            self.assertEqual([p['name'] for p in found], ['claude-personal'])
            self.assertIsNone(found[0]['email'])
            self.assertFalse(found[0]['hasStatusLine'])

    def test_no_profile_is_a_valid_first_run(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(discover_profiles(Path(d), {}), [])
