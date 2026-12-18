#!/usr/bin/env python3
"""Check the real Swift models against offline Python runtime states."""
import json
from pathlib import Path
import subprocess
import tempfile
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from cap.auth import AuthError,AuthSession
from cap.configuration import new_account
from cap.runtime import Runtime
from tests.test_runtime import FakeBroker

ROOT=Path(__file__).resolve().parents[1]


def main():
    with tempfile.TemporaryDirectory(prefix='cap-contract-') as d:
        root=Path(d)
        runtime=Runtime(root/'state','fake',user_home=root,clock=lambda:1000,broker_factory=FakeBroker,
            usage_fetcher=lambda token:(200,{}, {'five_hour':{'utilization':20,'resets_at':2000},'seven_day':None}))
        try:
            states=[runtime.public_state()]
            for i,name in enumerate(('personal','work','research')):
                runtime.action({'action':'add-account','name':name,'configDir':str(root/name),'ifRevision':runtime.config['revision']})
            for account in runtime.config['accounts']:runtime.query(account['id'])
            states.append(runtime.public_state())
            identity=runtime.config['accounts'][0]['id']
            runtime.action({'action':'use','accountId':identity,'ifRevision':runtime.config['revision']})
            states.append(runtime.public_state())
            runtime.broker.sessions[identity]=AuthSession('changed-synthetic-token-value',999999,str(root/'personal'),'changed-account','changed-org')
            try:runtime.acquire(identity,force=True)
            except AuthError:pass
            states.append(runtime.public_state())
            fixture=root/'states.json';fixture.write_text(json.dumps(states))
        finally:runtime.close()
        binary=root/'contract-tests'
        subprocess.run(['swiftc','-parse-as-library','-swift-version','5','-framework','AppKit','-framework','SwiftUI',str(ROOT/'PanelPlacement.swift'),str(ROOT/'Sources/Models.swift'),str(ROOT/'tests/StateContractTests.swift'),'-o',str(binary)],check=True)
        subprocess.run([str(binary),str(fixture)],check=True)
        surface=root/'surface-tests'
        subprocess.run(['swiftc','-parse-as-library','-swift-version','5','-framework','AppKit','-framework','SwiftUI',str(ROOT/'Sources/PopoverContent.swift'),str(ROOT/'tests/PopoverSurfaceTests.swift'),'-o',str(surface)],check=True)
        subprocess.run([str(surface)],check=True)


if __name__=='__main__':main()
