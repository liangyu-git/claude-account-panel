from cap import plists
from pathlib import Path
import subprocess
import urllib.error
from unittest.mock import patch

from cap.cli import main
from cap.config_store import ConfigurationStore
from cap.lifecycle import LOGIN_LABEL,RESUME_FILE,SERVICE_LABEL,agent_path,drain,uninstall,start_service
from cap.runtime import Runtime
from cap.storage import StorageConflict,atomic_json,read_json
from tests.test_runtime import RuntimeFixture


class LifecycleTests(RuntimeFixture):
    def agents(self):
        directory=self.root/"Library/LaunchAgents";directory.mkdir(parents=True,exist_ok=True)
        for label in (LOGIN_LABEL,SERVICE_LABEL):
            (directory/(label+".plist")).write_bytes(plists.dumps({"Label":label}))
        return directory

    def test_uninstall_restores_routes_preserves_profiles_and_removes_only_owned_jobs(self):
        self.activate()
        agents=self.agents()
        transcript=Path(self.config["accounts"][0]["configDir"])/"keep.jsonl";transcript.write_text("conversation")
        unrelated=agents/"another-app.plist";unrelated.write_text("keep")
        with patch("cap.lifecycle.data_directory",return_value=self.directory), patch("cap.lifecycle.Path.home",return_value=self.root), patch("cap.lifecycle.launchctl",return_value=subprocess.CompletedProcess([],0,b"",b"")):
            uninstall()
        self.assertEqual(transcript.read_text(),"conversation")
        self.assertTrue(unrelated.exists())
        self.assertTrue((self.directory/"route-backups.json").exists())
        self.assertFalse((agents/(SERVICE_LABEL+".plist")).exists())
        for account in self.config["accounts"]:
            self.assertNotIn("ANTHROPIC_BASE_URL",read_json(Path(account["configDir"])/"settings.json").get("env",{}))

    def test_failed_restore_keeps_restoration_records_and_installed_jobs(self):
        self.activate();agents=self.agents()
        settings=Path(self.config["accounts"][0]["configDir"])/"settings.json";before=settings.read_bytes();settings.write_text('[]')
        try:
            with patch("cap.lifecycle.data_directory",return_value=self.directory), patch("cap.lifecycle.Path.home",return_value=self.root), patch("cap.lifecycle.launchctl",return_value=subprocess.CompletedProcess([],0,b"",b"")), self.assertRaises(StorageConflict):uninstall()
            self.assertTrue((agents/(SERVICE_LABEL+".plist")).exists())
            self.assertTrue((self.directory/"route-backups.json").exists())
        finally:settings.write_bytes(before)

    def test_unrelated_agent_at_reserved_path_is_not_overwritten(self):
        directory=self.agents();path=directory/(SERVICE_LABEL+".plist")
        path.write_bytes(plists.dumps({"Label":"unrelated-label"}))
        with patch("cap.lifecycle.Path.home",return_value=self.root),self.assertRaises(StorageConflict):agent_path(SERVICE_LABEL)
        self.assertEqual(plists.loads(path.read_bytes())["Label"],"unrelated-label")
        with patch("cap.lifecycle.data_directory",return_value=self.directory),patch("cap.lifecycle.Path.home",return_value=self.root),patch("cap.lifecycle.launchctl") as launch,self.assertRaises(StorageConflict):uninstall()
        launch.assert_not_called()

    def test_loaded_but_exited_service_is_registered_from_current_source_path(self):
        agents=self.agents()
        def outcome(*args,**kwargs):
            return subprocess.CompletedProcess([],0,b"state = exited\n",b"")
        with patch("cap.lifecycle.data_directory",return_value=self.directory),patch("cap.lifecycle.Path.home",return_value=self.root),patch("cap.lifecycle.launchctl",side_effect=outcome) as launch:
            start_service(claude="/usr/bin/false")
        saved=plists.loads((agents/(SERVICE_LABEL+".plist")).read_bytes())
        self.assertTrue(saved["ProgramArguments"][1].endswith("/backend.py"))
        self.assertEqual(saved["ProgramArguments"][-1],"/usr/bin/false")
        commands=[call.args[0] for call in launch.call_args_list]
        self.assertEqual(commands,["print","bootout","bootstrap"])


class UpgradeResumeTests(RuntimeFixture):
    def setUp(self):
        super().setUp()
        self.clock=5000
        absent=subprocess.CompletedProcess([],113,b"",b"")
        for item in (patch("cap.lifecycle.data_directory",return_value=self.directory),patch("cap.lifecycle.Path.home",return_value=self.root),
                     patch("cap.lifecycle.launchctl",return_value=absent),patch("cap.lifecycle.time.time",side_effect=lambda:self.clock)):
            item.start();self.addCleanup(item.stop)
        self.marker=self.directory/RESUME_FILE

    def enable(self,routing=True,scheduling=True):
        ConfigurationStore(self.directory,self.root).update(lambda c:c.update(routingEnabled=routing,schedulingEnabled=scheduling))
    def switches(self):
        value=read_json(self.directory/"config.json");return value["routingEnabled"],value["schedulingEnabled"]
    def reopen(self):start_service(claude="/usr/bin/false")

    def test_upgrade_waits_for_replies_but_a_manual_uninstall_does_not(self):
        order=[]
        with patch("cap.lifecycle.drain",side_effect=lambda directory:order.append("drain")),patch("cap.lifecycle.launchctl",side_effect=lambda *a,**k:order.append(a[0])):
            uninstall(resume=True);self.assertEqual(order[:2],["drain","bootout"])
            order.clear();uninstall();self.assertNotIn("drain",order)

    def test_drain_waits_until_closed_and_gives_up_safely(self):
        states=[{"busy":2,"closed":False},TimeoutError(),{"busy":1,"closed":True},{"busy":0,"closed":True}]
        with patch("cap.lifecycle.time.sleep"),patch("cap.cli.request",side_effect=states) as call:
            self.assertTrue(drain(self.directory));self.assertEqual(call.call_count,4)
        for failure,calls in ((urllib.error.URLError(ConnectionRefusedError()),1),(ValueError("no service"),1),(TimeoutError(),5)):
            with self.subTest(failure=failure),patch("cap.lifecycle.time.sleep"),patch("cap.cli.request",side_effect=failure) as call:
                self.assertFalse(drain(self.directory));self.assertEqual(call.call_count,calls)
        with patch("cap.cli.request",return_value={"busy":1,"closed":True}):self.assertFalse(drain(self.directory,limit=0.6))

    def test_homebrew_upgrade_restores_only_the_switches_that_were_on_and_only_once(self):
        for state in ((True,True),(True,False),(False,True),(False,False)):
            with self.subTest(state=state):
                self.enable(*state)
                self.assertEqual(main(["uninstall","--resume-on-reopen"]),0)
                self.assertEqual(self.switches(),(False,False))
                self.reopen()
                self.assertEqual(self.switches(),state);self.assertFalse(self.marker.exists())
        self.enable();uninstall(resume=True);self.reopen();self.enable(False,False);self.reopen()
        self.assertEqual(self.switches(),(False,False))

    def test_restored_routing_is_applied_by_the_next_service(self):
        settings=Path(self.config["accounts"][0]["configDir"])/"settings.json"
        self.activate();uninstall(resume=True)
        self.assertNotIn("ANTHROPIC_BASE_URL",read_json(settings).get("env",{}))
        self.reopen()
        service=Runtime(self.directory,"fake-claude",user_home=self.root,clock=lambda:self.now,broker_factory=lambda *args,**kwargs:self.runtime.broker)
        try:
            service.configure_ports(54330,54331)
            self.assertIn(":54331/relay/",read_json(settings)["env"]["ANTHROPIC_BASE_URL"])
        finally:service.close()

    def test_manual_uninstall_never_resumes_and_clears_an_earlier_record(self):
        self.enable();uninstall(resume=True);self.assertTrue(self.marker.exists())
        self.assertEqual(main(["uninstall"]),0)
        self.assertFalse(self.marker.exists())
        self.reopen();self.assertEqual(self.switches(),(False,False))

    def test_consecutive_upgrades_before_reopening_keep_the_original_choice(self):
        self.enable();uninstall(resume=True);self.clock+=3600;uninstall(resume=True);self.reopen()
        self.assertEqual(self.switches(),(True,True))

    def test_expired_future_or_damaged_records_leave_everything_off(self):
        self.enable();uninstall(resume=True)
        for content in ({"routingEnabled":True,"savedAt":5000-86401},{"routingEnabled":True,"savedAt":5001},{"routingEnabled":True},{"routingEnabled":"yes","savedAt":5000},[],None):
            with self.subTest(content=content):
                if content is None:self.marker.write_text("{damaged")
                else:atomic_json(self.marker,content)
                self.reopen()
                self.assertEqual(self.switches(),(False,False));self.assertFalse(self.marker.exists())

    def test_choice_that_is_no_longer_valid_does_not_block_startup_or_the_other_switch(self):
        self.enable();uninstall(resume=True)
        def withdraw(config):
            for account in config["accounts"]:account["routeSessions"]=False
        ConfigurationStore(self.directory,self.root).update(withdraw)
        self.reopen()
        self.assertEqual(self.switches(),(False,True));self.assertFalse(self.marker.exists())

    def test_failed_restore_records_nothing(self):
        self.activate()
        settings=Path(self.config["accounts"][0]["configDir"])/"settings.json";before=settings.read_bytes();settings.write_text("[]")
        try:
            with self.assertRaises(StorageConflict):uninstall(resume=True)
            self.assertFalse(self.marker.exists());self.assertEqual(self.switches()[0],True)
        finally:settings.write_bytes(before)
