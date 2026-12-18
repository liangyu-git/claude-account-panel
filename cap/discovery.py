"""Bounded local profile suggestions. Never open credentials or invoke login."""
import hashlib
import json
import os
from pathlib import Path


def discover_profiles(home, environment=None):
    home = Path(home)
    environment = os.environ if environment is None else environment
    candidates = [(home / '.claude', 'default')]
    explicit = environment.get('CLAUDE_CONFIG_DIR')
    if explicit and Path(explicit).is_absolute(): candidates.insert(0, (Path(explicit), 'current'))
    try:
        with os.scandir(home) as entries:
            for index, entry in enumerate(entries):
                if index >= 4096: break
                if entry.name.startswith('.claude-') and entry.is_dir(follow_symlinks=False):
                    candidates.append((Path(entry.path), 'found'))
    except OSError: pass
    managed = home / '.claude-account-panel/profiles'
    if not managed.is_symlink():
        try:
            with os.scandir(managed) as entries:
                for index, entry in enumerate(entries):
                    if index >= 100: break
                    if entry.is_dir(follow_symlinks=False): candidates.append((Path(entry.path), 'found'))
        except OSError: pass
    result, seen = [], set()
    default = (home / '.claude').resolve()
    for path, source in candidates:
        try:
            if path.is_symlink() or not path.is_dir() or path.stat().st_uid != os.getuid(): continue
            canonical = path.resolve()
            if str(canonical).casefold() in seen: continue
            seen.add(str(canonical).casefold())
            is_default = canonical == default
            metadata = home / '.claude.json' if is_default else path / '.claude.json'
            if not any(p.is_file() for p in (metadata, path / 'settings.json', path / '.credentials.json')): continue
            email = None
            try:
                if not metadata.is_symlink() and metadata.is_file() and metadata.stat().st_size <= 1024 * 1024:
                    data = json.loads(metadata.read_text()).get('oauthAccount', {})
                    if isinstance(data, dict) and isinstance(data.get('emailAddress'), str): email = data['emailAddress'][:254]
            except (OSError, ValueError, AttributeError): pass
            has_line = False
            try:
                settings = path / 'settings.json'
                if not settings.is_symlink() and settings.is_file() and settings.stat().st_size <= 1024 * 1024:
                    has_line = bool(json.loads(settings.read_text()).get('statusLine'))
            except (OSError, ValueError, AttributeError): pass
            key = hashlib.sha256(str(canonical).encode()).hexdigest()[:20]
            result.append({'id': key, 'name': 'Claude (default)' if is_default else path.name.lstrip('.'),
                           'configDir': None if is_default else str(canonical), 'email': email, 'source': source,
                           'hasStatusLine': has_line})
        except (OSError, ValueError, AttributeError): pass
        if len(result) >= 100: break
    return sorted(result, key=lambda item: (item['source'] != 'current', item['configDir'] is not None, item['name'].casefold()))
