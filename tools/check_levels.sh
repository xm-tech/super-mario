#!/usr/bin/env bash
# One-shot level gate: verify every ASCII map matches its baked scene in memory
# (read-only: never writes a file), run the static analyser, run the
# physics / gameplay tests headless, and finally check that no tracked .md /
# .txt file was damaged by Godot's "convert indentation on save". Levels are
# discovered by the tools themselves; nothing here hardcodes level numbers.
# Usage: tools/check_levels.sh
# Override the Godot binary with GODOT_BIN=/path/to/godot.
set -euo pipefail
cd "$(dirname "$0")/.."

GODOT_BIN="${GODOT_BIN:-/Applications/Godot.app/Contents/MacOS/Godot}"
if [ ! -x "$GODOT_BIN" ]; then
  echo "error: Godot executable not found: $GODOT_BIN (set GODOT_BIN to override)" >&2
  exit 1
fi

run_step() {
  local num="$1" name="$2"
  shift 2
  echo "== step ${num}: ${name}"
  local rc=0
  "$@" || rc=$?
  if [ "$rc" -ne 0 ]; then
    echo "FAILED step ${num}: ${name} (exit ${rc})" >&2
    exit "$rc"
  fi
}

run_step 1 "verify level maps and scenes are in sync" "$GODOT_BIN" --headless --path . --script res://tools/sync_levels.gd -- --verify
run_step 2 "analyze levels" python3 tools/analyze_level.py
run_step 3 "level_data_test" "$GODOT_BIN" --headless --path . tests/level_data_test.tscn
run_step 4 "level_jump_test" "$GODOT_BIN" --headless --fixed-fps 60 --path . tests/level_jump_test.tscn
run_step 5 "smoke_test" "$GODOT_BIN" --headless --fixed-fps 60 --path . tests/smoke_test.tscn
run_step 6 "item_test" "$GODOT_BIN" --headless --fixed-fps 60 --path . tests/item_test.tscn
run_step 7 "enemy_test" "$GODOT_BIN" --headless --fixed-fps 60 --path . tests/enemy_test.tscn
run_step 8 "respawn_test" "$GODOT_BIN" --headless --fixed-fps 60 --path . tests/respawn_test.tscn
run_step 9 "mushroom_move_test" "$GODOT_BIN" --headless --fixed-fps 60 --path . tests/mushroom_move_test.tscn
run_step 10 "respawn_form_test" "$GODOT_BIN" --headless --fixed-fps 60 --path . tests/respawn_form_test.tscn
run_step 11 "enemy_anim_test" "$GODOT_BIN" --headless --fixed-fps 60 --path . tests/enemy_anim_test.tscn
run_step 12 "death_flow_test" "$GODOT_BIN" --headless --fixed-fps 60 --path . tests/death_flow_test.tscn
run_step 13 "pause_test" "$GODOT_BIN" --headless --fixed-fps 60 --path . tests/pause_test.tscn
if [ -f tests/elements_test.tscn ]; then
  run_step 14 "elements_test" "$GODOT_BIN" --headless --fixed-fps 60 --path . tests/elements_test.tscn
else
  echo "== step 14: elements_test SKIP (tests/elements_test.tscn not present)"
fi
run_step 15 "powerup_test" "$GODOT_BIN" --headless --fixed-fps 60 --path . tests/powerup_test.tscn
run_step 16 "run_anim_test" "$GODOT_BIN" --headless --fixed-fps 60 --path . tests/run_anim_test.tscn
run_step 17 "docs indentation (no tabs in .md/.txt)" python3 tools/check_docs_indent.py

echo "LEVEL GATE OK"
