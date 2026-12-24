#!/usr/bin/env python3
"""Fail when a tracked .md / .txt file contains tab characters.

Why this exists: Godot's script editor rewrites indentation in every file it
saves.  Editor Settings -> Text Editor -> Behavior -> Files -> "Convert
Indentation on Save" replaces each run of `indent_size` (4) leading spaces with
one tab, it applies to *any* file saved from that editor (not only scripts), and
"Save before running" saves every open file when the project is run - so a .md
or .txt that is merely left open in the script editor gets rewritten without
anybody editing it.  See EDITOR_NOTES.md and
https://github.com/godotengine/godot/issues/86092

The level gate runs this check (step 17) and .githooks/pre-commit blocks the
commit, so the damage can never be committed silently.

Usage:
    python3 tools/check_docs_indent.py                # every tracked .md / .txt
    python3 tools/check_docs_indent.py README.md ...  # explicit paths
    python3 tools/check_docs_indent.py --fix          # expand leading tabs back
                                                      # to 4 spaces, then re-check
"""
import os
import subprocess
import sys

MAX_REPORT_PER_FILE = 20


def tracked_docs():
    """Tracked .md / .txt paths, or a filesystem walk when git is unavailable."""
    try:
        out = subprocess.run(
            ["git", "ls-files", "--", "*.md", "*.txt"],
            capture_output=True, text=True, check=True,
        ).stdout
        paths = [p for p in out.split("\n") if p]
        if paths:
            return paths
    except (OSError, subprocess.CalledProcessError):
        pass
    paths = []
    for root, dirs, names in os.walk("."):
        dirs[:] = [d for d in dirs if d not in (".git", ".godot", ".tmp", "build")]
        for name in names:
            if name.endswith((".md", ".txt")):
                paths.append(os.path.join(root, name)[2:])
    return sorted(paths)


def read(path):
    with open(path, "rb") as fh:
        return fh.read().decode("utf-8", errors="surrogateescape")


def tab_lines(text):
    """(line number, is_leading) for every line that holds a tab."""
    hits = []
    for number, line in enumerate(text.split("\n"), 1):
        if "\t" in line:
            hits.append((number, line.startswith("\t")))
    return hits


def fix_leading_tabs(text):
    """Expand leading tabs to four spaces each (the conversion is reversible)."""
    lines = text.split("\n")
    changed = 0
    for i, line in enumerate(lines):
        stripped = line.lstrip("\t")
        tabs = len(line) - len(stripped)
        if tabs:
            lines[i] = "    " * tabs + stripped
            changed += 1
    return "\n".join(lines), changed


def main(argv):
    args = list(argv[1:])
    do_fix = "--fix" in args
    args = [a for a in args if a != "--fix"]
    paths = args or tracked_docs()
    if not paths:
        print("docs indent: no .md / .txt files to check")
        return 0

    total_bad = 0
    for path in paths:
        if not os.path.isfile(path):
            print("%s: missing file" % path)
            total_bad += 1
            continue
        text = read(path)
        if do_fix:
            text, changed = fix_leading_tabs(text)
            if changed:
                with open(path, "w", encoding="utf-8", newline="") as fh:
                    fh.write(text)
                print("%s: expanded leading tabs on %d line(s)" % (path, changed))
        hits = tab_lines(text)
        if not hits:
            continue
        total_bad += len(hits)
        leading = sum(1 for _n, lead in hits if lead)
        print("%s: %d line(s) with a tab character (%d at line start)"
              % (path, len(hits), leading))
        for number, lead in hits[:MAX_REPORT_PER_FILE]:
            print("  %s:%d: tab character%s" % (path, number, "" if lead else " (not at line start)"))
        if len(hits) > MAX_REPORT_PER_FILE:
            print("  ... %d more" % (len(hits) - MAX_REPORT_PER_FILE))

    if total_bad:
        print("")
        print("DOCS INDENT FAIL: %d line(s) with tabs in %d file(s)" % (total_bad, len(paths)))
        print("Godot's script editor turns leading spaces into tabs when it saves a file")
        print("(Convert Indentation on Save). Repair leading tabs with:")
        print("    python3 tools/check_docs_indent.py --fix")
        print("then re-check the diff before committing. See EDITOR_NOTES.md.")
        return 1
    print("docs indent OK (%d file(s), no tab characters)" % len(paths))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
