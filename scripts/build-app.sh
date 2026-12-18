#!/bin/bash
set -euo pipefail
cap_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$cap_root"
cap_build="${CLAUDE_PANEL_BUILD_DIR:-$cap_root/build}"
mkdir -p "$cap_build"
cap_stage="$(mktemp -d "$cap_build/.app.XXXXXX")"
trap 'rm -rf "$cap_stage"' EXIT
cap_app="$cap_stage/Claude Account Panel.app"
mkdir -p "$cap_app/Contents/MacOS" "$cap_app/Contents/Resources/cap" "$cap_build/module-cache"
swiftc -swift-version 5 -O -target arm64-apple-macosx14.0 -module-cache-path "$cap_build/module-cache" \
  -framework AppKit -framework SwiftUI -framework UserNotifications -framework ScreenCaptureKit \
  PanelPlacement.swift Sources/*.swift main.swift -o "$cap_app/Contents/MacOS/ClaudeAccountPanel"
cp packaging/Info.plist "$cap_app/Contents/Info.plist"
cp backend.py panelctl.py LICENSE README.md README.zh-Hant.md "$cap_app/Contents/Resources/"
cp cap/*.py "$cap_app/Contents/Resources/cap/"
cp packaging/demo-state.json packaging/claude-account "$cap_app/Contents/Resources/"
ditto docs "$cap_app/Contents/Resources/docs"
chmod 755 "$cap_app/Contents/Resources/claude-account"
swift scripts/make-icon.swift "$cap_app/Contents/Resources/AppIcon.icns"
codesign --force --sign - --identifier io.github.liangyu-git.claude-account-panel "$cap_app"
codesign --verify --deep --strict "$cap_app"
rm -rf "$cap_build/Claude Account Panel.app"
mv "$cap_app" "$cap_build/Claude Account Panel.app"
echo "Built ad hoc signed preview: $cap_build/Claude Account Panel.app"
