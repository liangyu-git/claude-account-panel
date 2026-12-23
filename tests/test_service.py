import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import tempfile
import time
import unittest

from cap.cli import request
from cap.service import previous_ports
from cap.storage import atomic_json, read_json


# Runs the real entry point with a synthetic home directory.
ISOLATED_ENTRY = '''import runpy,sys
from pathlib import Path
from unittest.mock import patch
entry=sys.argv.pop(1)
home=Path(sys.argv[sys.argv.index('--data-dir')+1])/'synthetic-home'
home.mkdir(exist_ok=True)
with patch.object(Path,'home',return_value=home): runpy.run_path(entry,run_name='__main__')
'''


class ServiceProcessTests(unittest.TestCase):
    def test_empty_service_process_control_single_instance_and_shutdown(self):
        with tempfile.TemporaryDirectory(prefix="cap-service-") as d:
            root=Path(d)
            arguments=[sys.executable,"-c",ISOLATED_ENTRY,str(Path(__file__).resolve().parents[1]/"backend.py"),"--data-dir",d,"--claude-path","/usr/bin/false"]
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


class StablePortTests(unittest.TestCase):
    def setUp(self):
        temporary=tempfile.TemporaryDirectory(prefix="cap-ports-");self.addCleanup(temporary.cleanup)
        self.root=Path(temporary.name)

    def run_once(self, term=signal.SIGTERM):
        """Start the real service, return its connection record, then stop it."""
        environment=dict(os.environ);environment.pop("CLAUDE_CONFIG_DIR",None)
        process=subprocess.Popen([sys.executable,"-c",ISOLATED_ENTRY,str(Path(__file__).resolve().parents[1]/"backend.py"),"--data-dir",str(self.root),"--claude-path","/usr/bin/false"],
            stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,env=environment)
        try:
            deadline=time.monotonic()+20
            while time.monotonic()<deadline:
                self.assertIsNone(process.poll(),"The service exited before readiness.")
                try: record=read_json(self.root/"connection.json",{})
                except ValueError: record={}
                if record.get("pid")==process.pid:
                    request(directory=self.root);return record
                time.sleep(.03)
            self.fail("The service did not become ready.")
        finally:
            process.send_signal(term);process.wait(timeout=8)

    def ports(self, record): return record["port"],record["relayPort"]

    def test_ports_survive_a_restart_and_a_crash(self):
        first=self.run_once()
        self.assertEqual(self.ports(self.run_once(signal.SIGKILL)),self.ports(first))
        self.assertEqual(self.ports(self.run_once()),self.ports(first))

    def test_occupied_port_is_left_to_its_owner(self):
        first=self.run_once()
        for host in ("127.0.0.1","0.0.0.0"):
            with self.subTest(host=host),socket.socket() as other:
                other.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
                atomic_json(self.root/"connection.json",first)
                other.bind((host,first["relayPort"]));other.listen()
                moved=self.run_once()
                self.assertNotEqual(moved["relayPort"],first["relayPort"]);self.assertEqual(moved["port"],first["port"])

    def test_unusable_records_fall_back_to_new_ports(self):
        path=self.root/"connection.json"
        self.assertEqual(previous_ports(self.root),[0,0])
        for value,expected in (({"port":50001,"relayPort":50002},[50001,50002]),({"port":50001,"relayPort":50001},[0,0]),({"port":True,"relayPort":80},[0,0]),
                               ({"port":"50001","relayPort":70000},[0,0]),({"port":50001},[50001,0]),([],[0,0])):
            with self.subTest(value=value):
                atomic_json(path,value);self.assertEqual(previous_ports(self.root),expected)
        path.write_text("{damaged");self.assertEqual(previous_ports(self.root),[0,0])
