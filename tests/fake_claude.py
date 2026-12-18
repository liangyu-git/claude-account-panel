"""Offline official-CLI stand-in; talks only to the test's private loopback endpoint."""
import json
import os
from pathlib import Path
import sys
import time
import urllib.error
import urllib.request


def main():
    args = sys.argv[1:]
    directory = Path(os.environ["CAP_FAKE_DIRECTORY"])
    mode = os.environ.get("CAP_FAKE_MODE", "success")
    with (directory / "commands.jsonl").open("a") as file:
        file.write(json.dumps(args) + "\n")
    if args[:2] == ["auth", "status"]:
        print(json.dumps({"loggedIn": mode != "no-login", "authMethod": "api_key" if mode == "api-key" else "claude.ai"}))
        return
    (directory / "child-pid").write_text(str(os.getpid()))
    if mode == "timeout":
        time.sleep(60)
        return
    filename = Path(args[args.index("--settings") + 1])
    endpoint = json.loads(filename.read_text())["env"]["ANTHROPIC_BASE_URL"]
    (directory / "settings-mode").write_text(str(filename.stat().st_mode & 0o777))
    token = os.environ.get("CAP_FAKE_TOKEN", "synthetic-only-oauth-token-0000001")
    for attempt in range(2):
        request = urllib.request.Request(endpoint + "/v1/messages", data=b'{"messages":[]}',
                                         headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"})
        try:
            with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(request) as response: response.read()
        except urllib.error.HTTPError as error:
            if error.code == 401 and attempt == 0:
                token = os.environ.get("CAP_FAKE_NEW_TOKEN", token)
                continue
            if error.code != 400: raise
            return


if __name__ == "__main__": main()
