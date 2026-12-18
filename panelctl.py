#!/usr/bin/env python3
"""The claude-account local control command."""
import sys
sys.dont_write_bytecode = True

from cap.cli import entry

if __name__ == "__main__":
    raise SystemExit(entry())
