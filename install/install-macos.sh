#!/bin/bash
# One-time setup on the lab Mac: installs RackReader and makes it start by itself at login.
set -e
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
LABEL=edu.jensenlab.rackreader
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
BREW=$(command -v brew || echo /opt/homebrew/bin/brew)
PY=$(command -v python3.12 || command -v python3.11 || command -v python3)

[ -x "$BREW" ] && "$BREW" list libdmtx >/dev/null 2>&1 || "$BREW" install libdmtx
LIB=$("$BREW" --prefix)/lib

"$PY" -m venv "$ROOT/.venv"
"$ROOT/.venv/bin/pip" install -q -r "$ROOT/requirements.txt"
mkdir -p "$HOME/RackReaderData"

cat > "$PLIST" <<PL
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key><array><string>$ROOT/.venv/bin/python</string><string>-m</string><string>rackreader</string></array>
  <key>WorkingDirectory</key><string>$ROOT</string>
  <key>EnvironmentVariables</key><dict>
    <key>DYLD_LIBRARY_PATH</key><string>$LIB</string>
    <key>RACKREADER_DATA</key><string>$HOME/RackReaderData</string>
  </dict>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>StandardOutPath</key><string>$HOME/RackReaderData/service.log</string>
  <key>StandardErrorPath</key><string>$HOME/RackReaderData/service.log</string>
</dict></plist>
PL
launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$PLIST"
echo "RackReader is running and will start at every login."
echo "Open https://jensenlab.github.io/RackReader/  (or http://127.0.0.1:8000)"
