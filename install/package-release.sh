#!/bin/bash
# Builds the web app and zips everything the lab PC needs (no Node, no git there): dist/RackReader.zip
# Copy the zip over, unzip it, then on Windows:  powershell -ExecutionPolicy Bypass -File install\install-windows.ps1
set -euo pipefail
cd "$(dirname "$0")/.."
(cd frontend && npm ci && npm run build)
rm -rf build/RackReader release && mkdir -p build/RackReader release
cp -R rackreader install requirements.txt README.md INSTALL-WINDOWS.md build/RackReader/
mkdir -p build/RackReader/frontend && cp -R frontend/dist build/RackReader/frontend/dist
find build/RackReader -name __pycache__ -type d -prune -exec rm -rf {} +
rm -f build/RackReader/rackreader/scanner/native/macos_scan 2>/dev/null || true
(cd build && zip -qr ../release/RackReader.zip RackReader)
echo "Built release/RackReader.zip"
