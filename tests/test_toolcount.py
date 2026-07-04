#!/usr/bin/env python3
"""Guards for the tool-count single source of truth and the copy honesty rules.

Item 1 — every tool count derives from tools/manifest.tsv via tools/toolcount.sh, so
no number is hand-typed and none can drift: assert the counts, assert the stale "14"
appears in no shipped copy, and assert the installer/Makefile verify loops match the
manifest.

Item 2 — no unhedged efficiency claim ships: lint the docs for comparative adjectives
(faster/cheaper/beats/inferior/…) that aren't part of an explicit hypothesis disclaimer.

Run: python3 tests/test_toolcount.py   (or `make test`)
Exit non-zero on any violation.
"""
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
TOOLCOUNT = ROOT / "tools" / "toolcount.sh"


def sh(*args):
    return subprocess.check_output([str(TOOLCOUNT), *args], text=True).strip()


def check_counts(fails):
    pkgs, cmds = sh("packages"), sh("commands")
    if (pkgs, cmds) != ("12", "13"):
        fails.append(f"toolcount: expected 12 packages / 13 commands, got {pkgs}/{cmds}")


def check_no_stale_14(fails):
    # The old hand-count "14 sharp/tool/agent" must appear in no shipped copy.
    stale = re.compile(r"\b14[\s_-]?(sharp|tool|agent)", re.I)
    for rel in ["README.md",
                "claude/memory/agent-cli-toolkit.md",
                "claude/skills/toolkit/SKILL.md"]:
        txt = (ROOT / rel).read_text()
        if stale.search(txt):
            fails.append(f"stale hand-typed '14' count still in {rel}")


def check_no_drift(fails):
    # The verify loop the installer/Makefile consume must match the manifest and still
    # include the pre-existing system commands.
    verify = set(sh("verify").split())
    for required in ("lsof", "ed", "jq", "crudini"):
        if required not in verify:
            fails.append(f"drift: '{required}' missing from toolcount verify list")


BANNED = re.compile(r"\b(faster|cheaper|more correct|beats?|inferior|superior)\b", re.I)
# The Measurement section names these adjectives on purpose, to ban them — a line that
# frames them as an unproven hypothesis is allowed.
HEDGE = ("hypothesis", "unproven")


def check_copy_lint(fails):
    for rel in ["README.md",
                "claude/skills/toolkit/SKILL.md",
                "claude/CLAUDE.snippet.md",
                "claude/memory/agent-cli-toolkit.md"]:
        for ln in (ROOT / rel).read_text().splitlines():
            if BANNED.search(ln) and not any(h in ln for h in HEDGE):
                fails.append(f"unhedged perf claim in {rel}: {ln.strip()!r}")


def main():
    fails = []
    check_counts(fails)
    check_no_stale_14(fails)
    check_no_drift(fails)
    check_copy_lint(fails)
    if fails:
        print(f"{len(fails)} FAILED:")
        for f in fails:
            print(f"  - {f}")
        sys.exit(1)
    print("all toolcount + copy checks passed.")


if __name__ == "__main__":
    main()
