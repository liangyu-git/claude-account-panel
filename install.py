#!/usr/bin/env python3
"""Optional source-install helper. Opens no account and changes no Claude routing."""
import sys
sys.dont_write_bytecode = True

from cap.lifecycle import start_service

if __name__ == "__main__":
    start_service()
    print("Service installed. Add profiles with panelctl.py add; routing stays disabled.")
