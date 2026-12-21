#!/usr/bin/env python3
"""Scan public sources, every Git blob, and decoded ZIP entries without printing secrets."""
import argparse
import os
import json
from pathlib import Path
import re
import subprocess
import sys
import zipfile

ROOT=Path(__file__).resolve().parents[1]
RULES={
    'private-workstation-path':rb'/Users/(?!example(?:/|\b))[A-Za-z0-9_.-]+(?:/|\b)',
    'private-profile-alias':rb'claude-(?:company|corporate)-[A-Za-z0-9_-]+',
    'oauth-or-api-token':rb'sk-ant-(?:oat\d*|api\d*)-[A-Za-z0-9_-]{16,}',
    'github-token':rb'(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,})',
    'private-key':rb'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----',
}
for index,fragment in enumerate(json.loads(os.environ.get('CAP_AUDIT_FORBIDDEN','[]'))):
    RULES['additional-private-term-'+str(index)]=re.escape(str(fragment).encode())
PRIVATE_FILES={'.credentials.json','config.json','connection.json','runtime-state.json','route-backups.json','events.json'}
EMAIL=re.compile(rb'[A-Za-z0-9_.+%-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}')


def scan(label,data,findings):
    for name,pattern in RULES.items():
        if re.search(pattern,data): findings.add((label,name))
    for email in EMAIL.findall(data):
        domain=email.decode(errors='replace').rsplit('@',1)[-1].lower()
        # GitHub writes this public service identity on synthetic PR merges.
        # Only that exact address is exempt; other github.com mail is still flagged.
        if not (email.lower() == b'noreply@github.com' or domain in ('example.com','example.org','example.net','users.noreply.github.com') or domain.endswith(('.example','.test','.invalid'))):
            findings.add((label,'non-example-email'))


def command(*args):return subprocess.check_output(['git',*args],cwd=ROOT)


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--history',action='store_true');args=parser.parse_args()
    findings=set();count=0
    paths=command('ls-files','--cached','--others','--exclude-standard','-z').split(b'\0')
    for raw in paths:
        if not raw:continue
        relative=os.fsdecode(raw)
        path=ROOT/relative
        if path.is_file():scan(relative,path.read_bytes(),findings);count+=1
        if path.name in PRIVATE_FILES:findings.add((relative,'private-state-file'))
    if args.history:
        for line in command('rev-list','--objects','--all').splitlines():
            oid,_,name=line.partition(b' ')
            if subprocess.check_output(['git','cat-file','-t',oid],cwd=ROOT).strip()!=b'blob':continue
            label='history:'+oid[:10].decode()+':'+os.fsdecode(name)
            scan(label,command('cat-file','blob',oid.decode()),findings);count+=1
        scan('commit-metadata',command('log','--all','--format=%an%n%ae%n%cn%n%ce%n%B'),findings)
    app=ROOT/'build/Claude Account Panel.app'
    if app.exists():
        for path in app.rglob('*'):
            if path.is_symlink():findings.add((str(path.relative_to(ROOT)),'unexpected-bundle-symlink'))
            elif path.is_file():scan(str(path.relative_to(ROOT)),path.read_bytes(),findings);count+=1
            if path.name in PRIVATE_FILES:findings.add((str(path.relative_to(ROOT)),'private-state-file'))
    for archive in (ROOT/'dist').glob('*.zip'):
        with zipfile.ZipFile(archive) as package:
            for entry in package.infolist():
                if not entry.is_dir():scan(archive.name+':'+entry.filename,package.read(entry),findings);count+=1
    if findings:
        for label,rule in sorted(findings):print(rule+': '+label)
        return 1
    print(f'Public-data scan passed: {count} source/history/package items; matching values never printed.')
    return 0


if __name__=='__main__':raise SystemExit(main())
