#!/usr/bin/env python3
"""Idempotently insert OR REPLACE the toolkit "Preferred Tooling" section in a
CLAUDE.md. Unlike a plain append-if-absent, this re-applies snippet updates:

- If the marker block is present, replace between the markers.
- Else if a legacy unmarked "## Preferred Tooling" section exists, migrate it
  (replace from that header to the next H2 / EOF) and wrap it in markers.
- Else append the marked block.

Usage: merge-claudemd.py <CLAUDE.md path> <snippet file>
"""
import os, sys

START = "<!-- reflex:preferred-tooling START -->"
END = "<!-- reflex:preferred-tooling END -->"

def main():
    md_path, snippet_path = sys.argv[1], sys.argv[2]
    body = open(snippet_path).read().strip("\n")
    block = f"{START}\n{body}\n{END}"
    text = open(md_path).read() if os.path.exists(md_path) else ""

    if START in text and END in text:
        new = text.split(START)[0] + block + text.split(END, 1)[1]
        action = "updated (markers)"
    elif "## Preferred Tooling" in text:
        lines = text.splitlines(keepends=True)
        s = next(i for i, l in enumerate(lines) if l.startswith("## Preferred Tooling"))
        e = next((i for i in range(s + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
        new = "".join(lines[:s]) + block + "\n\n" + "".join(lines[e:])
        action = "migrated legacy section"
    else:
        sep = "" if text == "" or text.endswith("\n\n") else ("\n" if text.endswith("\n") else "\n\n")
        new = text + sep + block + "\n"
        action = "appended"

    os.makedirs(os.path.dirname(md_path) or ".", exist_ok=True)
    if os.path.exists(md_path):
        import shutil
        shutil.copy(md_path, md_path + ".bak")
    open(md_path, "w").write(new)
    print(f"{action}: Preferred Tooling section in {md_path}")

if __name__ == "__main__":
    main()
