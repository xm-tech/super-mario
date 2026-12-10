#!/usr/bin/env bash
# Launch the game with the locally installed Godot 4.7 binary.
set -euo pipefail
cd "$(dirname "$0")"
GODOT_BIN="${GODOT_BIN:-/Applications/Godot.app/Contents/MacOS/Godot}"
exec "$GODOT_BIN" --path . "$@"
