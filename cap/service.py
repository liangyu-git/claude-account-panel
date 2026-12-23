"""Portable service entry point. Installation and profile imports are separate actions."""
import argparse
from contextlib import ExitStack
import os
from pathlib import Path
import signal
import socket
import sys
import threading
import time

from .runtime import Runtime
from .storage import StorageConflict, file_lock, private_directory, read_json
from .transport import RELAY_CAPACITY, BoundedServer, raise_descriptor_limit


def data_directory():
    return Path.home() / "Library/Application Support/ClaudeAccountPanel"


def previous_ports(directory):
    """Reuse the last ports so sessions retrying across a restart still reach the service."""
    try: record = read_json(directory / "connection.json", {})
    except (OSError, ValueError): record = {}
    if not isinstance(record, dict): record = {}
    ports = [record.get(key) for key in ("port", "relayPort")]
    ports = [port if type(port) is int and 1024 <= port <= 65535 else 0 for port in ports]
    return ports if ports[0] != ports[1] else [0, 0]


def listen(runtime, role, capacity, port=0):
    # macOS lets a loopback bind shadow another program's wildcard listener, so ask first.
    if port:
        with socket.socket() as probe:
            probe.settimeout(.5)
            if probe.connect_ex(("127.0.0.1", port)) == 0: port = 0
    try: return BoundedServer(("127.0.0.1", port), runtime, role, capacity=capacity)
    except OSError:
        if not port: raise
        return BoundedServer(("127.0.0.1", 0), runtime, role, capacity=capacity)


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
        control_port, relay_port = previous_ports(directory)
        control = listen(runtime, "control", 8, control_port)
        relay = listen(runtime, "relay", RELAY_CAPACITY, relay_port)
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
