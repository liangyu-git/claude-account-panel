#!/bin/bash
set -euo pipefail
PANEL_SOURCE_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PANEL_BUILD_DIR="${CLAUDE_PANEL_BUILD_DIR:-$PANEL_SOURCE_DIR/build}"
PANEL_BUNDLE="$PANEL_BUILD_DIR/Claude Account Panel.app"
mkdir -p "$PANEL_BUNDLE/Contents/MacOS" "$PANEL_BUNDLE/Contents/Resources" "$PANEL_BUILD_DIR/module-cache"
swiftc -swift-version 5 -O -target arm64-apple-macosx14.0 \
  -module-cache-path "$PANEL_BUILD_DIR/module-cache" \
  -framework AppKit -framework SwiftUI \
  "$PANEL_SOURCE_DIR/PanelPlacement.swift" "$PANEL_SOURCE_DIR/main.swift" -o "$PANEL_BUNDLE/Contents/MacOS/ClaudeAccountPanel"
python3 - "$PANEL_BUNDLE" <<'PY'
from pathlib import Path
import plistlib
import sys
bundle = Path(sys.argv[1])
data = {
 'CFBundleIdentifier': 'local.example.claude-account-panel',
 'CFBundleName': 'Claude Accounts', 'CFBundleDisplayName': 'Claude Account Panel',
 'CFBundleExecutable': 'ClaudeAccountPanel', 'CFBundlePackageType': 'APPL',
 'CFBundleShortVersionString': '1.0.2', 'CFBundleVersion': '3',
 'LSMinimumSystemVersion': '14.0', 'LSUIElement': True,
 'NSHighResolutionCapable': True,
}
(bundle / 'Contents/Info.plist').write_bytes(plistlib.dumps(data))
PY
/usr/bin/codesign --force --sign - --identifier local.example.claude-account-panel "$PANEL_BUNDLE"
printf 'Built %s\n' "$PANEL_BUNDLE"
