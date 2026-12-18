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
            arguments=[sys.executable,str(Path(__file__).resolve().parents[1]/"backend.py"),"--data-dir",d,"--claude-path","/usr/bin/false"]
            process=subprocess.Popen(arguments,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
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
                duplicate=subprocess.run(arguments,capture_output=True,timeout=5)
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
