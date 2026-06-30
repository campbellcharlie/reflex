#!/usr/bin/env python3
"""Idempotently add the toolkit PreToolUse(Bash) hook to a Claude Code
settings.json, MERGING with any existing hooks. Safe to run repeatedly.

Usage: merge-settings.py [path-to-settings.json] [path-to-hook.py]

The hook path defaults to ~/.claude/hooks/toolkit-nudge.py but MUST be passed
when wiring a non-default CLAUDE_HOME, so settings.json points at the hook that
install-claude.sh actually copied there (not the ~/.claude one).
"""
import json, os, shutil, sys

def hook_obj(hook_path):
    return {
        "type": "command",
        "command": f"python3 {hook_path} 2>/dev/null || true",
        "timeout": 5,
        "statusMessage": "Checking for better tooling...",
    }

def main():
    path = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser("~/.claude/settings.json")
    hook_path = sys.argv[2] if len(sys.argv) > 2 else "~/.claude/hooks/toolkit-nudge.py"
    HOOK_OBJ = hook_obj(hook_path)
    if os.path.exists(path):
        try:
            with open(path) as f:
                cfg = json.load(f)
        except json.JSONDecodeError:
            print(f"refusing: {path} is not valid JSON (fix it first)", file=sys.stderr)
            sys.exit(1)
    else:
        cfg = {}

    pre = cfg.setdefault("hooks", {}).setdefault("PreToolUse", [])

    # already wired?
    for entry in pre:
        if entry.get("matcher") == "Bash":
            for h in entry.get("hooks", []):
                if "toolkit-nudge.py" in (h.get("command") or ""):
                    print("toolkit hook already present; no change.")
                    return

    # append into an existing Bash matcher, else create one
    bash_entry = next((e for e in pre if e.get("matcher") == "Bash"), None)
    if bash_entry is not None:
        bash_entry.setdefault("hooks", []).append(HOOK_OBJ)
    else:
        pre.append({"matcher": "Bash", "hooks": [HOOK_OBJ]})

    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    if os.path.exists(path):
        shutil.copy(path, path + ".bak")
    with open(path, "w") as f:
        json.dump(cfg, f, indent=2)
        f.write("\n")
    print(f"added toolkit hook to {path}" + (f" (backup: {path}.bak)" if os.path.exists(path + '.bak') else ""))

if __name__ == "__main__":
    main()
