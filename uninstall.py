#!/usr/bin/env python3
"""Restore owned routes and remove only this application's LaunchAgents."""
import sys
sys.dont_write_bytecode = True

from cap.lifecycle import uninstall

if __name__ == "__main__":
    uninstall()
    print("Routes restored. Claude logins and conversations were preserved.")
