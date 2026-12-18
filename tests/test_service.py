import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import unittest

from cap.cli import request
from cap.storage import read_json


class ServiceProcessTests(unittest.TestCase):
    def test_empty_service_process_control_single_instance_and_shutdown(self):
        with tempfile.TemporaryDirectory(prefix="cap-service-") as d:
            root=Path(d)
            isolated_entry = '''import runpy,sys
from pathlib import Path
from unittest.mock import patch
entry=sys.argv.pop(1)
profile_home=Path(sys.argv[sys.argv.index('--data-dir')+1])/'synthetic-home'
profile_home.mkdir(exist_ok=True)
with patch.object(Path,'home',return_value=profile_home):
    runpy.run_path(entry,run_name='__main__')
'''
            arguments=[sys.executable,'-c',isolated_entry,str(Path(__file__).resolve().parents[1]/"backend.py"),"--data-dir",d,"--claude-path","/usr/bin/false"]
            environment=dict(os.environ); environment.pop('CLAUDE_CONFIG_DIR',None)
            process=subprocess.Popen(arguments,stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=environment)
            try:
                deadline=time.monotonic()+20
                state=None
                while time.monotonic()<deadline:
                    if process.poll() is not None: self.fail("The isolated service exited before readiness.")
                    try: state=request(directory=root); break
                    except (OSError,ValueError):time.sleep(.05)
                self.assertIsNotNone(state,"The isolated service did not become ready; connection file present="+str((root/"connection.json").exists()))
                self.assertEqual(state["accounts"],[])
                self.assertFalse(state["routingEnabled"])
                self.assertEqual(state['discoveredProfiles'],[])
                duplicate=subprocess.run(arguments,capture_output=True,timeout=5,env=environment)
                self.assertNotEqual(duplicate.returncode,0)
                connection=read_json(root/"connection.json")
                self.assertNotIn(connection["controlToken"],duplicate.stderr.decode())
                self.assertEqual((root/"connection.json").stat().st_mode&0o777,0o600)
                self.assertNotEqual(connection["port"],connection["relayPort"])
                process.send_signal(signal.SIGTERM)
                process.communicate(timeout=8)
                self.assertEqual(process.returncode,0)
            finally:
                if process.poll() is None: process.kill();process.communicate(timeout=3)
