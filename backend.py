#!/usr/bin/env python3
"""Packaged service entry point; requires Python 3.11 or newer."""
import sys
sys.dont_write_bytecode = True

from cap.service import entry

if __name__ == "__main__":
    raise SystemExit(entry())
