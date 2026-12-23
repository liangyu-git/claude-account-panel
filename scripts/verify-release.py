#!/usr/bin/env python3
"""Verify actual local signed assets, including the read-only DMG contents."""
import hashlib
import os
from pathlib import Path,PurePosixPath
import json
import re
import subprocess
import tempfile
import sys
import zipfile

ROOT=Path(__file__).resolve().parents[1]


def run(*args):return subprocess.run(args,check=True,capture_output=True)


def main():
    app=ROOT/'build/Claude Account Panel.app';dist=ROOT/'dist'
    info=json.loads(run('/usr/bin/plutil','-convert','json','-o','-',str(app/'Contents/Info.plist')).stdout);version=info['CFBundleShortVersionString']
    assert info['CFBundleIdentifier']=='io.github.liangyu-git.claude-account-panel'
    assert info['LSMinimumSystemVersion']=='14.0' and info['LSUIElement'] is True
    run('/usr/bin/codesign','--verify','--deep','--strict',str(app))
    assert b'Signature=adhoc' in run('/usr/bin/codesign','-d','--verbose=4',str(app)).stderr
    required=['panelctl.py','backend.py','cap/runtime.py','cap/transport.py','cap/auth.py','cap/cli.py','cap/lifecycle.py','cap/discovery.py','cap/statusline.py','cap/statusline_runner.py','LICENSE','README.md','README.zh-Hant.md','AppIcon.icns','claude-account']
    for path in required:assert (app/'Contents/Resources'/path).is_file(),path
    environment=dict(os.environ)
    for key in ('PYTHONDONTWRITEBYTECODE','PYTHONPYCACHEPREFIX'):environment.pop(key,None)
    version_result=subprocess.run([sys.executable,str(app/'Contents/Resources/panelctl.py'),'--version'],check=True,capture_output=True,env=environment)
    assert version_result.stdout.strip().decode()==version
    subprocess.run([sys.executable,str(app/'Contents/Resources/backend.py'),'--help'],check=True,capture_output=True,env=environment)
    run('/usr/bin/codesign','--verify','--deep','--strict',str(app))
    for path in app.rglob('*'):assert path.name not in ('__pycache__','.credentials.json','config.json','connection.json','runtime-state.json','route-backups.json','events.json'),str(path)
    sha=lambda path:hashlib.sha256(path.read_bytes()).hexdigest()
    for line in (dist/'SHA256SUMS').read_text().splitlines():
        expected,name=line.split('  ',1);assert Path(name).name==name;assert sha(dist/name)==expected,name
    image=dist/f'claude-account-panel-{version}-macos-arm64.dmg'
    archive=dist/f'claude-account-panel-{version}-macos-arm64.zip'
    with zipfile.ZipFile(archive) as package:
        for item in package.infolist():
            path=PurePosixPath(item.filename);assert not path.is_absolute() and '..' not in path.parts
        assert 'Claude Account Panel.app/Contents/Resources/cap/runtime.py' in package.namelist()
    cask=(dist/'claude-account-panel.rb').read_text()
    assert f'version "{version}"' in cask and f'sha256 "{sha(image)}"' in cask
    assert 'python@3.13' in cask and 'panelctl.py' in cask and '"uninstall"' in cask and '"--resume-on-reopen"' in cask
    run('/usr/bin/ruby','-c',str(dist/'claude-account-panel.rb'))
    run('/usr/bin/hdiutil','verify',str(image))
    with tempfile.TemporaryDirectory(prefix='cap-verify-') as d:
        mount=Path(d)/'mount';mount.mkdir()
        run('/usr/bin/hdiutil','attach','-readonly','-nobrowse','-mountpoint',str(mount),str(image))
        try:
            installed=mount/app.name
            run('/usr/bin/codesign','--verify','--deep','--strict',str(installed))
            for path in app.rglob('*'):
                if path.is_file():assert sha(path)==sha(installed/path.relative_to(app)),str(path.relative_to(app))
            assert (mount/'Applications').is_symlink()
        finally:run('/usr/bin/hdiutil','detach',str(mount))
    print('Verified ad hoc signature, resources, ZIP paths, SHA256 sums, cask syntax/hash, and read-only DMG contents.')


if __name__=='__main__':main()
