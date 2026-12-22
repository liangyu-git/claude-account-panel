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
        wakeup=root/'wakeup-time-tests'
        subprocess.run(['swiftc','-swift-version','5',str(ROOT/'Sources/WakeupTime.swift'),str(ROOT/'tests/WakeupTimeTests.swift'),'-o',str(wakeup)],check=True)
        subprocess.run([str(wakeup)],check=True)
        ordering=root/'account-ordering-tests'
        subprocess.run(['swiftc','-parse-as-library','-swift-version','5','-framework','AppKit','-framework','SwiftUI',str(ROOT/'Sources/AccountOrder.swift'),str(ROOT/'tests/AccountOrderingTests.swift'),'-o',str(ordering)],check=True)
        subprocess.run([str(ordering)],check=True)
        drafts=root/'settings-draft-tests'
        subprocess.run(['swiftc','-parse-as-library','-swift-version','5','-framework','SwiftUI',str(ROOT/'Sources/RuleEditing.swift'),str(ROOT/'tests/SettingsDraftTests.swift'),'-o',str(drafts)],check=True)
        subprocess.run([str(drafts)],check=True)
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
        subprocess.run(['swiftc','-parse-as-library','-swift-version','5','-framework','AppKit','-framework','SwiftUI',str(ROOT/'PanelPlacement.swift'),str(ROOT/'Sources/PopoverContent.swift'),str(ROOT/'tests/PopoverSurfaceTests.swift'),'-o',str(surface)],check=True)
        subprocess.run([str(surface)],check=True)
        native=root/'native-popover-tests'
        subprocess.run(['swiftc','-parse-as-library','-swift-version','5','-framework','AppKit','-framework','SwiftUI',str(ROOT/'PanelPlacement.swift'),str(ROOT/'Sources/PopoverContent.swift'),str(ROOT/'tests/NativePopoverTests.swift'),'-o',str(native)],check=True)
        subprocess.run([str(native)],check=True)
        viewport=root/'panel-viewport-tests'
        subprocess.run(['swiftc','-parse-as-library','-swift-version','5','-framework','AppKit','-framework','SwiftUI','-framework','UserNotifications','-framework','ScreenCaptureKit',str(ROOT/'PanelPlacement.swift'),*map(str,sorted((ROOT/'Sources').glob('*.swift'))),str(ROOT/'tests/PanelViewportTests.swift'),'-o',str(viewport)],check=True)
        subprocess.run([str(viewport),str(ROOT/'packaging/demo-state.json')],check=True)


if __name__=='__main__':main()
