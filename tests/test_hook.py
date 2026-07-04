#!/usr/bin/env python3
"""Test suite for the toolkit PreToolUse hook (claude/hooks/toolkit-nudge.py).

Feeds real Claude-hook JSON payloads to the hook and asserts the verdict:
  BLOCK  = permissionDecision:"deny" on stdout
  ADVISE = additionalContext tip (non-blocking)
  PASS   = no output (command runs untouched)

Run: python3 tests/test_hook.py   (or `make test`)
Exit non-zero on any mismatch.
"""
import json, os, shutil, subprocess, sys, tempfile

# Tier-A blocks only fire when the redirect target (jq/crudini) is installed; on a
# clean machine the hook degrades to ADVISE. Don't fail BLOCK cases for that reason.
BLOCK_TOOLS_OK = bool(shutil.which("jq") and shutil.which("crudini"))

HOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                    "..", "claude", "hooks", "toolkit-nudge.py")

def run_hook(cmd, tool_name="Bash", env_extra=None):
    """Invoke the hook; return the CompletedProcess. Telemetry is OFF by default so
    the verdict suite never writes to the developer's real ~/.reflex; the telemetry
    tests below opt back in with an explicit temp REFLEX_HOME."""
    payload = json.dumps({"tool_name": tool_name, "tool_input": {"command": cmd}})
    env = dict(os.environ, REFLEX_TELEMETRY="0")
    if env_extra:
        env.update(env_extra)
    return subprocess.run([sys.executable, HOOK], input=payload,
                          capture_output=True, text=True, env=env)

def verdict(cmd, tool_name="Bash"):
    r = run_hook(cmd, tool_name)
    if r.returncode != 0:
        return f"ERROR(exit {r.returncode}): {r.stderr.strip()[:80]}"
    out = r.stdout
    if '"permissionDecision": "deny"' in out:
        return "BLOCK"
    if "additionalContext" in out:
        return "ADVISE"
    if out.strip() == "":
        return "PASS"
    return f"UNKNOWN: {out[:80]}"

# (command, expected, note)
CASES = [
    # --- Tier A: BLOCK (json/config FILE operand) ---
    ("grep token config.json",            "BLOCK",  "grep on a .json file"),
    ("grep -i token data.json",           "BLOCK",  "flag then .json file"),
    ("grep -e pat data.json",             "BLOCK",  "pattern via -e, .json file"),
    ("cat data.json | grep id",           "BLOCK",  "cat .json | grep"),
    ("awk '{print $1}' data.json",        "BLOCK",  "awk reading .json"),
    ("sed -n 1,5p data.json",             "BLOCK",  "sed reading .json"),
    ("grep x < data.json",                "BLOCK",  "stdin redirect from .json"),
    ("grep token data.JSON",              "BLOCK",  "uppercase .JSON"),
    ("sed -i '' s/a/b/ app.conf",         "BLOCK",  "sed -i editing config"),
    ("sed -i.bak s/a/b/ settings.ini",    "BLOCK",  "sed -i.bak editing config"),
    ("sed -i '' -e s/a/b/ app.conf",      "BLOCK",  "sed -i with -e on config"),
    ("grep 'a | b' data.json",            "BLOCK",  "pipe INSIDE quotes, real .json file"),

    # --- agy round: precision bugs in the shlex rewrite ---
    ("grep p f.txt > out.json",           "PASS",   "output redirect to .json is not an input file"),
    ("grep p f.txt >> out.json",          "PASS",   "append redirect to .json is not an input"),
    ("cat d.json ; grep p other.txt",     "PASS",   "; does not pipe json upstream to grep"),
    ("grep 'a | b' notes.txt",            "PASS",   "pipe in quotes, non-json file"),
    ("curl https://x/foo-file | jq .",    "ADVISE", "curl: -f in URL must not silence the advisory"),
    ("curl -sSf https://x | jq .",        "PASS",   "grouped curl flags incl f (fail enabled)"),
    ("curl -Sf https://x | jq .",         "PASS",   "grouped -Sf (fail enabled)"),
    ("curl --fail-with-body https://x | jq .", "PASS", "--fail-with-body counts as fail"),
    ("curl -sS https://x | jq .",         "ADVISE", "curl with no fail flag at all"),
    ("cat d.json\ngrep p other.txt",      "PASS",   "newline boundary: no cross-line json block"),
    ("grep x data.json\nls -la",          "BLOCK",  "first line of a multi-line cmd still blocks"),

    # --- false positives that must NOT block (the bug Codex found) ---
    ("grep file.json README.md",          "PASS",   ".json in PATTERN, real file is .md"),
    ("grep config.json",                  "PASS",   ".json is the pattern, reads stdin"),
    ("awk '/foo.json/' notes.txt",        "PASS",   ".json inside awk pattern"),
    ("sed -n 's/x/y.conf/p' app.txt",     "PASS",   ".conf inside sed replacement"),
    ("echo '{\"a\":1}' | grep a",         "PASS",   "grep on echo output"),
    ("grep -i error app.log",             "PASS",   "ordinary grep"),
    ("jq -r .x file.json",                "PASS",   "jq is the correct tool"),
    ("grep -r token src/",                "PASS",   "recursive grep, no json"),

    # --- escape hatch ---
    ("grep token config.json # raw",      "PASS",   "# raw bypasses the block"),

    # --- Tier B: ADVISE ---
    ("find . -name x | xargs rm",         "ADVISE", "find|xargs without -0"),
    ("curl http://x | jq .",              "ADVISE", "curl into pipe without --fail"),
    ("fuser 8080/tcp",                    "ADVISE", "fuser on a port (macOS can't)"),
    ("fuser -k /tmp/x",                   "ADVISE", "fuser -k (macOS can't)"),
    ("sed -i s/a/b/ notes.txt",           "ADVISE", "GNU-form sed -i (non-config)"),
    ("cat f | uniq -c",                   "ADVISE", "uniq without a preceding sort"),
    ("ps aux | grep nginx",               "ADVISE", "ps | grep (use jc)"),

    # --- PASS (clean) ---
    ("ls -la /tmp",                       "PASS",   "plain ls"),
    ("grep foo notes.txt",                "PASS",   "plain grep on .txt"),
    ("find . -print0 | xargs -0 rm",      "PASS",   "NUL-safe find|xargs"),
    ("curl -fsS http://x | jq .",         "PASS",   "curl with --fail (in -fsS)"),
    ("sed -i '' s/a/b/ notes.txt",        "PASS",   "correct macOS sed -i form"),
    ("sort f | uniq",                     "PASS",   "sorted before uniq"),
]

SCHEMA_KEYS = {"ts", "schema_version", "command_class", "decision",
               "suggested_tool", "tool_available"}

def telemetry_tests():
    """Exercise the JSONL emitter: one well-formed event per decision, opt-out is
    silent, and an unwritable REFLEX_HOME still returns the correct verdict (fail-open).
    Returns a list of failure strings."""
    fails = []

    def events(cmd, env_extra):
        d = tempfile.mkdtemp()
        env = dict(env_extra); env["REFLEX_HOME"] = d
        run_hook(cmd, env_extra=env)
        path = os.path.join(d, "events.jsonl")
        if not os.path.exists(path):
            return []
        with open(path) as fh:
            return [json.loads(ln) for ln in fh if ln.strip()]

    on = {"REFLEX_TELEMETRY": "1"}

    # 1. exactly one well-formed event per call, with the expected decision.
    #    (blocks depend on jq/crudini being installed; skip decision-value assert if not.)
    expect = [("grep token config.json", "block", "grep_on_json", "jq"),
              ("grep token config.json # raw", "raw", "grep_on_json", "jq"),
              ("ls -la", "allow", None, None),
              ("ps aux | grep nginx", "advise", "ps_awk", "jc")]
    for cmd, decision, cls, tool in expect:
        evs = events(cmd, on)
        if len(evs) != 1:
            fails.append(f"telemetry: {cmd!r} produced {len(evs)} events, want 1")
            continue
        e = evs[0]
        if set(e) != SCHEMA_KEYS:
            fails.append(f"telemetry: {cmd!r} keys {set(e)} != {SCHEMA_KEYS}")
        # block degrades to advise when jq/crudini absent — don't hard-assert then.
        if decision in ("block", "raw") and not BLOCK_TOOLS_OK:
            continue
        if e["decision"] != decision:
            fails.append(f"telemetry: {cmd!r} decision {e['decision']!r} != {decision!r}")
        if e["command_class"] != cls:
            fails.append(f"telemetry: {cmd!r} class {e['command_class']!r} != {cls!r}")
        if e["suggested_tool"] != tool:
            fails.append(f"telemetry: {cmd!r} tool {e['suggested_tool']!r} != {tool!r}")

    # 2. opt-out (REFLEX_TELEMETRY=0) writes nothing.
    if events("grep token config.json", {"REFLEX_TELEMETRY": "0"}):
        fails.append("telemetry: REFLEX_TELEMETRY=0 still wrote an event")

    # 3. fail-open: an unwritable REFLEX_HOME must not change the verdict or error.
    ro = tempfile.mkdtemp(); os.chmod(ro, 0o500)
    try:
        r = run_hook("grep token config.json",
                     env_extra={"REFLEX_TELEMETRY": "1", "REFLEX_HOME": os.path.join(ro, "x")})
        if r.returncode != 0:
            fails.append(f"telemetry: unwritable REFLEX_HOME errored (exit {r.returncode})")
        expected_out = "BLOCK" if BLOCK_TOOLS_OK else "ADVISE"
        got = ("BLOCK" if '"permissionDecision": "deny"' in r.stdout
               else "ADVISE" if "additionalContext" in r.stdout else "PASS")
        if got != expected_out:
            fails.append(f"telemetry: fail-open verdict {got} != {expected_out}")
    finally:
        os.chmod(ro, 0o700)

    # 4. deny stdout is unchanged by telemetry (byte-identical with it on vs off).
    if BLOCK_TOOLS_OK:
        d = tempfile.mkdtemp()
        with_tel = run_hook("grep token config.json",
                            env_extra={"REFLEX_TELEMETRY": "1", "REFLEX_HOME": d}).stdout
        without = run_hook("grep token config.json").stdout  # telemetry off by default
        if with_tel != without:
            fails.append("telemetry: deny stdout differs with telemetry on vs off")

    return fails

def main():
    fails = []
    skipped = 0
    for cmd, expected, note in CASES:
        got = verdict(cmd)
        ok = got == expected
        # BLOCK degrades to ADVISE when the target tool isn't installed — not a failure.
        if not ok and expected == "BLOCK" and got == "ADVISE" and not BLOCK_TOOLS_OK:
            print(f"  [skip] {expected:<6} got {got:<6}  {note} (jq/crudini not installed)")
            skipped += 1
            continue
        mark = "ok  " if ok else "FAIL"
        print(f"  [{mark}] {expected:<6} got {got:<6}  {note}")
        if not ok:
            fails.append((cmd, expected, got, note))
    print()

    tel_fails = telemetry_tests()
    for tf in tel_fails:
        print(f"  [FAIL] telemetry  {tf}")
    if not tel_fails:
        print("  [ok  ] telemetry  event schema / opt-out / fail-open / stdout-stable")
    print()

    if fails or tel_fails:
        if fails:
            print(f"{len(fails)}/{len(CASES)} verdict cases FAILED:")
            for cmd, exp, got, note in fails:
                print(f"  - {note}: expected {exp}, got {got}\n      cmd: {cmd}")
        if tel_fails:
            print(f"{len(tel_fails)} telemetry check(s) FAILED.")
        sys.exit(1)
    print(f"all {len(CASES)} verdict cases + telemetry checks passed.")

if __name__ == "__main__":
    main()
