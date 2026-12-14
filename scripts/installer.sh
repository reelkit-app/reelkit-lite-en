#!/usr/bin/env bash
# Installs ReelKit's dependencies (Mac or Linux). Safe to run again.
set -euo pipefail
ICI="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VENV="$HOME/.reelkit/venv"

echo "→ Checking ffmpeg"
if ! command -v ffmpeg >/dev/null 2>&1; then
  if command -v brew >/dev/null 2>&1; then brew install ffmpeg
  elif command -v apt-get >/dev/null 2>&1; then sudo apt-get install -y ffmpeg
  else echo "Install ffmpeg (https://ffmpeg.org) then run again."; exit 1; fi
fi
ffmpeg -hide_banner -filters 2>/dev/null | grep -q " ass " || {
  echo "Your ffmpeg has no libass (animated text). Mac: brew reinstall ffmpeg"; exit 1; }

echo "→ Drawing library (cairo)"
if [ "$(uname)" = "Darwin" ] && command -v brew >/dev/null 2>&1; then brew list cairo >/dev/null 2>&1 || brew install cairo
elif command -v apt-get >/dev/null 2>&1; then dpkg -s libcairo2 >/dev/null 2>&1 || sudo apt-get install -y libcairo2; fi

echo "→ Python environment ($VENV)"
PY="$(command -v python3)"
"$PY" -c 'import sys; assert sys.version_info >= (3, 10), "Python 3.10+ required"'
[ -x "$VENV/bin/python" ] || "$PY" -m venv "$VENV"
"$VENV/bin/python" -m pip install --upgrade pip >/dev/null
"$VENV/bin/python" -m pip install -r "$ICI/requirements.txt"

chmod +x "$ICI/bin/reelkit"
"$ICI/bin/reelkit" check
echo "✓ ReelKit Lite is ready."
