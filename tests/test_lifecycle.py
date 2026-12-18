from cap import plists
from pathlib import Path
import subprocess
from unittest.mock import patch

from cap.lifecycle import LOGIN_LABEL,SERVICE_LABEL,agent_path,uninstall,start_service
from cap.storage import StorageConflict,read_json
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
