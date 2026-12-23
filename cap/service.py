"""Portable service entry point. Installation and profile imports are separate actions."""
import argparse
from contextlib import ExitStack
import os
from pathlib import Path
import signal
import sys
import threading
import time

from .runtime import Runtime
from .storage import StorageConflict, file_lock, private_directory
from .transport import RELAY_CAPACITY, BoundedServer, raise_descriptor_limit


def data_directory():
    return Path.home() / "Library/Application Support/ClaudeAccountPanel"


def main(argv=None):
    parser = argparse.ArgumentParser(description="Claude Account Panel local service")
    parser.add_argument("--data-dir", type=Path, default=data_directory())
    parser.add_argument("--claude-path", required=True)
    args = parser.parse_args(argv)
    os.umask(0o077)
    directory = private_directory(args.data_dir)
    stopping = threading.Event()
    for event in (signal.SIGINT, signal.SIGTERM): signal.signal(event, lambda *_:stopping.set())
    raise_descriptor_limit()
    with file_lock(directory / "service.lock", blocking=False):
        runtime = Runtime(directory, args.claude_path)
        control = BoundedServer(("127.0.0.1",0),runtime,"control",capacity=8)
        relay = BoundedServer(("127.0.0.1",0),runtime,"relay",capacity=RELAY_CAPACITY)
        for server in (control,relay): threading.Thread(target=server.serve_forever, kwargs={"poll_interval":.1},daemon=True).start()
        try:
            runtime.configure_ports(control.server_port, relay.server_port)
            runtime.start()
            while not stopping.wait(.5): pass
        finally:
            runtime.stopping.set()
            for server in (control,relay): server.shutdown()
            deadline = time.monotonic()+15
            while runtime.inflight and time.monotonic()<deadline: time.sleep(.1)
            for server in (control,relay): server.abort_active(); server.server_close()
            runtime.close(restore=True)
    return 0


def entry():
    try: return main()
    except (OSError, ValueError):
        print("The service stopped. Keep its private state directory and use restore before uninstalling.",file=sys.stderr)
        return 1


if __name__ == "__main__": raise SystemExit(entry())
