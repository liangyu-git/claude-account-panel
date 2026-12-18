"""LaunchAgent ownership checks and restoration that preserves every login profile."""
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

from .service import data_directory
from .storage import SettingsRoutes, StorageConflict, atomic_json, file_lock, owned_regular_file, private_directory
from .config_store import ConfigurationStore
from .statusline import StatusLines
from . import plists

SERVICE_LABEL = "io.github.liangyu-git.claude-account-panel.service"
LOGIN_LABEL = "io.github.liangyu-git.claude-account-panel.login"


def launchctl(*args, check=False):
    return subprocess.run(["/bin/launchctl",*args],capture_output=True,check=check)


def claude_executable():
    for path in (Path.home()/".local/bin/claude",Path("/opt/homebrew/bin/claude"),Path("/usr/local/bin/claude")):
        if path.is_file() and os.access(path,os.X_OK): return str(path)
    path=shutil.which("claude")
    if path: return path
    raise ValueError("Install official Claude Code first: https://code.claude.com/docs/en/setup")


def agent_path(label):
    directory=Path.home()/"Library/LaunchAgents"
    directory.mkdir(mode=0o700,parents=True,exist_ok=True)
    path=directory/(label+".plist")
    owned_regular_file(path)
    if path.exists():
        current=plists.loads(path.read_bytes())
        if current.get("Label") != label: raise StorageConflict("An unrelated LaunchAgent occupies this path.")
    return path


def write_agent(label, definition):
    path=agent_path(label)
    temporary=path.with_suffix(".plist.cap-tmp")
    owned_regular_file(temporary)
    descriptor=os.open(str(temporary),os.O_CREAT|os.O_TRUNC|os.O_WRONLY,0o600)
    with os.fdopen(descriptor,"wb") as stream: stream.write(plists.dumps({"Label":label,**definition}))
    os.replace(temporary,path)
    return path


def set_login(enabled, bundle):
    with file_lock(private_directory(data_directory())/"lifecycle.lock"):
        _set_login(enabled,bundle)


def _set_login(enabled, bundle):
    path=agent_path(LOGIN_LABEL)
    domain=f"gui/{os.getuid()}"
    launchctl("bootout",domain+"/"+LOGIN_LABEL)
    if not enabled:
        path.unlink(missing_ok=True); return
    path=write_agent(LOGIN_LABEL,{"ProgramArguments":["/usr/bin/open","-a",str(bundle)],"RunAtLoad":True,"LimitLoadToSessionType":"Aqua"})
    launchctl("bootstrap",domain,str(path),check=True)


def start_service(bundle=None, claude=None):
    directory=private_directory(data_directory())
    with file_lock(directory/"lifecycle.lock"):
        _start_service(directory,bundle,claude)


def _start_service(directory,bundle,claude):
    agent_path(SERVICE_LABEL)
    domain=f"gui/{os.getuid()}"
    job=launchctl("print",domain+"/"+SERVICE_LABEL)
    if job.returncode == 0:
        if re.search(rb"\bpid = [0-9]+",job.stdout): return
        # Re-register the current bundle path if a loaded job exited or the app moved.
        launchctl("bootout",domain+"/"+SERVICE_LABEL)
    # The CLI is launched with the explicitly installed Homebrew Python, never Apple's Xcode stub.
    entry=Path(__file__).resolve().parents[1]/"backend.py"
    args=[sys.executable,str(entry),"--data-dir",str(directory),"--claude-path",claude or claude_executable()]
    for name in ("service.out.log","service.err.log"):
        path=directory/name; owned_regular_file(path)
        if not path.exists(): path.touch(mode=0o600)
    path=write_agent(SERVICE_LABEL,{"ProgramArguments":args,"RunAtLoad":True,"KeepAlive":False,
        "WorkingDirectory":str(directory),"StandardOutPath":str(directory/"service.out.log"),"StandardErrorPath":str(directory/"service.err.log"),
        "EnvironmentVariables":{"PYTHONDONTWRITEBYTECODE":"1","PATH":"/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"}})
    launchctl("bootstrap",domain,str(path),check=True)
    if bundle and ConfigurationStore(directory).snapshot()["preferences"]["launchAtLogin"]: _set_login(True,bundle)


def uninstall():
    """Do not remove app data until all owned routes have been restored successfully."""
    with file_lock(private_directory(data_directory())/"lifecycle.lock"):
        _uninstall()


def _uninstall():
    directory=data_directory()
    paths={label:agent_path(label) for label in (LOGIN_LABEL,SERVICE_LABEL)}
    domain=f"gui/{os.getuid()}"
    launchctl("bootout",domain+"/"+LOGIN_LABEL)
    launchctl("bootout",domain+"/"+SERVICE_LABEL)
    if directory.exists():
        deadline=time.monotonic()+25
        while True:
            try:
                with file_lock(directory/"service.lock",blocking=False):
                    routes=SettingsRoutes(directory)
                    routes.recover_incomplete_transaction()
                    routes.restore()
                    StatusLines(directory, Path.home()).reconcile([])
                    store=ConfigurationStore(directory)
                    store.update(lambda c:c.update(routingEnabled=False,schedulingEnabled=False))
                break
            except BlockingIOError:
                if time.monotonic()>=deadline: raise StorageConflict("The service is still draining. Retry uninstall shortly; keep the app data.")
                time.sleep(.1)
    for path in paths.values():path.unlink(missing_ok=True)
    # Managed profiles live outside data_directory(), and are deliberately never removed.
