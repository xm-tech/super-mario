# Level map / editor notes

The level maps (`resources/levels/*.txt`) are character grids indexed by column
and contain no whitespace at all: an empty cell is `.`. Nothing in them can be
reformatted by an editor. See `README.md` for the format.

## Godot's script editor rewrites indentation in every file it saves

Godot's **Editor Settings → Text Editor → Behavior → Files → Convert
Indentation on Save** is on by default, and it applies to *any* file saved from
the script editor, not only scripts. It replaces each run of `indent_size`
(4) leading spaces with one tab.

That is what silently shifted the level maps three times in one day, and it is
what turns the indentation of a markdown code block or a table's column padding
into tabs. Keeping a `.md` or `.txt` file open in the Godot script editor is
enough: the file can be saved without you editing it (for example when the
project runs).

Known upstream issue: <https://github.com/godotengine/godot/issues/86092>
("it will replace them in markdown files, where this is not wanted and can even
lead to syntax errors").

Turn the setting off for this project. The level maps are immune either way,
because they no longer contain any whitespace to convert.

## Checking for damage

```bash
git diff --stat -- '*.md' '*.txt'      # anything rewritten since the last commit
grep -nP '^\t' *.md                    # leading tabs in the docs
```

Leading tabs are reversible: one tab was four spaces.
