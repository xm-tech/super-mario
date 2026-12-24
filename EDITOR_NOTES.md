# Level map / editor notes

The level maps (`resources/levels/*.txt`) and the baked scenes
(`scenes/levels/level_*.tscn`) are now **two sides of the same level**, kept in
sync in either direction by `tools/sync_levels.gd`. Neither side is an export
artifact any more: editing the map and running the sync bakes the scene, editing
the scene and running the sync exports the map, and if both sides changed since
the last sync the tool reports a conflict and overwrites neither one until you
pick `--prefer map` or `--prefer scene`. The state file
`resources/levels/sync_state.json` records the sha256 of both files as of the
last sync and decides which side is treated as changed (no record yet means the
map wins), so it must be committed together with the maps and scenes.
`--verify` checks in memory that the scene exports to the map byte for byte and
writes nothing. The old `tools/gen_levels.py` generator is gone.

The maps are still character grids indexed by column and contain no whitespace
at all: an empty cell is `.`. The no-whitespace format and `.editorconfig`
still apply, and nothing in a map can be reformatted by an editor. See
`README.md` for the legend, the sync rules and the gate workflow.

## Godot's script editor rewrites indentation in every file it saves

Godot's **Editor Settings → Text Editor → Behavior → Files → Convert
Indentation on Save** is on by default, and it applies to *any* file saved from
the script editor, not only scripts. It replaces each run of `indent_size`
(4) leading spaces with one tab.

The full chain that keeps damaging this repo's docs:

1. `.md` / `.txt` files stay open in the Godot script editor. Which ones is
   recorded in `.godot/editor/editor_layout.cfg` (`open_scripts=...`); at the
   time of writing that list held `ART_SPEC.md`, `README.md`,
   `assets/audio/README.md` and `resources/levels/level_{1,2,3}.txt`.
2. **Save before running** (`run/auto_save/save_before_running`, also on by
   default) saves every open file when the project is run — so pressing F5
   rewrites those files although nobody edited them.
3. Convert Indentation on Save then turns every run of 4 leading spaces into a
   tab.

That is what silently shifted the level maps three times in one day, and what
turns the indentation of a markdown code block or a table's column padding into
tabs. It happened again during the level-baking refactor, again during the
two-way sync + new elements round, and again on 2026-12-24: minutes after a
commit, `ART_SPEC.md` (23 lines) and `README.md` (12 lines) were rewritten, and
the damaged versions had already been staged in the index.

Known upstream issue: <https://github.com/godotengine/godot/issues/86092>
("it will replace them in markdown files, where this is not wanted and can even
lead to syntax errors").

**Fix the cause (once, per machine).** These are *user-level* editor settings
(`~/Library/Application Support/Godot/editor_settings-4.8.tres` on macOS) — they
are not part of the project and stock Godot has no per-project override, so the
repo cannot lock them:

- turn **Convert Indentation on Save** off;
- close the `.md` / `.txt` tabs listed in `editor_layout.cfg` (a closed file is
  never saved, so it cannot be damaged);
- optionally turn **Save before running** off.

The level maps are immune either way, because they no longer contain any
whitespace to convert.

## Guard: the damage can no longer be committed

`tools/check_docs_indent.py` fails when any tracked `.md` / `.txt` file contains
a tab character and lists `file:line`. It runs in two places:

- `tools/check_levels.sh` step 17 (the level gate);
- `.githooks/pre-commit`, which needs `git config core.hooksPath .githooks`
  once per clone.

Repair already damaged files with `python3 tools/check_docs_indent.py --fix`
(leading tabs are reversible: one tab was four spaces). A tab that is *not* at
the start of a line is real content: it is reported, never rewritten.

## Checking for damage by hand

```bash
git status --porcelain -- '*.md' '*.txt'   # anything rewritten since the last commit
python3 tools/check_docs_indent.py         # or: --fix
```

`git checkout -- <file>` only restores the working tree; when the damaged
version has been staged as well, use
`git restore --source=HEAD --staged --worktree -- <file>`.
