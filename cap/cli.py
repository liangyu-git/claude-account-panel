"""Native UI's local helper and the public claude-account command."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import urllib.error
import urllib.request

from . import __version__
from .service import data_directory
from .storage import read_json


def request(action=None, directory=None, endpoint=None):
    connection=read_json(Path(directory or data_directory())/"connection.json")
    if not isinstance(connection,dict): raise ValueError("Open Claude Account Panel to start the local service.")
    port=connection.get("port")
    if type(port) is not int or not 1<=port<=65535: raise ValueError("Invalid local service connection.")
    data=json.dumps(action).encode() if action is not None else None
    query=urllib.request.Request(f"http://127.0.0.1:{port}/"+(endpoint or ("action" if action is not None else "state")),data=data,
        headers={"Authorization":"Bearer "+connection["controlToken"],"Content-Type":"application/json"})
    # Explicitly disable environment HTTP proxies for the local capability-bearing request.
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(query,timeout=10) as response: return json.load(response)
    except urllib.error.HTTPError as error:
        payload=json.loads(error.read(256*1024))
        message=payload.get("error","Local action failed.")
        raise ValueError(message if isinstance(message,str) else message.get("message","Local action failed."))


def main(argv=None):
    parser=argparse.ArgumentParser(description="Claude Code subscription profile routing and usage")
    parser.add_argument("--version",action="version",version=__version__)
    sub=parser.add_subparsers(dest="command",required=True)
    status=sub.add_parser("status"); status.add_argument("--json",action="store_true")
    for command in ("use","wake","login","sync","remove"):
        sub.add_parser(command).add_argument("account")
    add=sub.add_parser("add"); add.add_argument("name")
    profile=add.add_mutually_exclusive_group(); profile.add_argument("--profile",type=Path); profile.add_argument("--default-profile",action="store_true")
    for command in ("auto","refresh","enable","disable","export","open"): sub.add_parser(command)
    remove=sub.add_parser("uninstall"); remove.add_argument("--resume-on-reopen",action="store_true",help="restore switching and wakeups if the app is reopened within 24 hours; used by Homebrew upgrades")
    start=sub.add_parser("start"); start.add_argument("--app-bundle",type=Path); start.add_argument("--claude-path")
    login=sub.add_parser("login-item"); login.add_argument("enabled",choices=("true","false")); login.add_argument("--app-bundle",type=Path,required=True)
    args=parser.parse_args(argv)
    if args.command in ("start","uninstall","login-item"):
        from .lifecycle import start_service,uninstall,set_login
        if args.command=="start": start_service(args.app_bundle,args.claude_path)
        elif args.command=="uninstall": uninstall(args.resume_on_reopen); print("Routes restored. Logins and conversations were preserved.")
        else: set_login(args.enabled=="true",args.app_bundle)
        return 0
    if args.command=="open":
        subprocess.run(["/usr/bin/open","-a","Claude Account Panel"],check=True); return 0
    if args.command=="export": print(json.dumps(request(endpoint="export"),ensure_ascii=False,indent=2)); return 0
    state=request()
    if args.command=="status":
        if args.json: print(json.dumps(state,ensure_ascii=False,indent=2))
        else:
            print(f"{state['mode']} · routing {'on' if state['routingEnabled'] else 'off'} · {state['lastDecision']}")
            for account in state["accounts"]:
                quota=" · ".join(label+": "+(str(round(account.get("usage",{}).get(key,{}).get("usedPercentage",0),1))+"%" if key in account.get("usage",{}) else "—") for key,label in (("five_hour","5h"),("seven_day","7d")))
                print(("→ " if account["id"]==state["activeAccount"] else "  ")+account["name"]+" · "+quota+" · "+account["authStatus"])
        return 0
    action={"action":{"use":"use","wake":"wakeup","sync":"authorize","remove":"remove-account","enable":"activate","disable":"deactivate","add":"add-account"}.get(args.command,args.command),"ifRevision":state["revision"]}
    if hasattr(args,"account"):
        matches=[a for a in state["accounts"] if args.account in (a["id"],a["name"])]
        if len(matches)!=1: raise ValueError("Choose an unambiguous account ID or name from status.")
        action["accountId"]=matches[0]["id"]
    if args.command=="add":
        action["name"]=args.name
        if args.default_profile: action["configDir"]=None
        elif args.profile: action["configDir"]=str(args.profile.expanduser().resolve())
    request(action); print("Done.")
    return 0


def entry():
    try: return main()
    except (OSError,ValueError,urllib.error.URLError,subprocess.SubprocessError) as error:
        print(str(error) if isinstance(error,ValueError) else "The local action failed. Open Claude Account Panel for status.",file=sys.stderr)
        return 1
