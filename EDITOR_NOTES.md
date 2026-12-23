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

That is what silently shifted the level maps three times in one day, and it is
what turns the indentation of a markdown code block or a table's column padding
into tabs. Keeping a `.md` or `.txt` file open in the Godot script editor is
enough: the file can be saved without you editing it (for example when the
project runs). It happened again during the level-baking refactor: `README.md`
and `ART_SPEC.md` were rewritten this way and had to be restored with
`git checkout`. It happened **again during the two-way sync + new elements
round**: leading spaces were turned into tabs in `README.md` (12 places) and
`ART_SPEC.md` (9 places), and `resources/ui_theme.tres` was re-saved; all were
restored. Any `.md` or `.txt` left open in the Godot script editor can be
rewritten.

Known upstream issue: <https://github.com/godotengine/godot/issues/86092>
("it will replace them in markdown files, where this is not wanted and can even
lead to syntax errors").

Turn the setting off for this project. The level maps are immune either way,
because they no longer contain any whitespace to convert.

## Checking for damage

```bash
git diff --stat -- '*.md' '*.txt'      # anything rewritten since the last commit
python3 - <<'PY'                       # tab characters in the docs (macOS grep has no -P)
for path in ["README.md", "EDITOR_NOTES.md", "LEVEL_DESIGN_ANALYSIS.md", "ART_SPEC.md"]:
    for n, line in enumerate(open(path, encoding="utf-8"), 1):
        if "\t" in line:
            print(f"{path}:{n}: tab character")
PY
```

Leading tabs are reversible: one tab was four spaces.
