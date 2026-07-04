#!/usr/bin/env python3
"""Two-tier PreToolUse(Bash) toolkit router.

Tier A (BLOCK): a few high-confidence wrong idioms where a correct deterministic
  alternative exists. Emits the PreToolUse structured deny form on stdout
  (permissionDecision:"deny", exit 0) so Claude Code blocks the command and feeds
  the reason back to the model — the reason names the right tool so the agent
  re-routes, not retries. (This Claude Code surface acts on the JSON deny form,
  not on a bare `exit 2`; the registered command also wraps the script in `|| true`.)
Tier B (ADVISE): fuzzier idioms that false-positive too easily to block. Emits a
  non-blocking additionalContext tip; the command still runs.

Precision: Tier A tokenizes the command with shlex and only fires when a .json /
config file is an actual FILE OPERAND of grep/sed/awk (not when it merely appears
in the search pattern or replacement). Parse ambiguity fails OPEN (no block) — a
missed nudge is cheaper than wrongly blocking a valid command.

Freedom-preserving guards: data-type not tool; install-check (never block toward a
tool that isn't installed); and a `# raw` comment bypasses Tier A.

Known limitations (deliberately not handled — this is a heuristic nudge, not a shell
parser; for these it errs toward a MISSED nudge, never a wrongful block):
  - command wrappers hide the tool: `sudo grep … x.json`, `time grep …`, `if grep …`.
  - here-strings: `grep p f <<< data.json` (here-string is literal text, not a file).
  - options after `--`, and glued `grep -epattern` clusters, aren't fully parsed.
  - command/process substitution: `<(jq . x.json)`, `>(tee x.json)` aren't modeled.
Catching these would require a real shell parser; not worth the complexity here.
"""
import json, os, pathlib, re, shlex, shutil, sys, time

def have(tool):
    return shutil.which(tool) is not None

# ----- Local telemetry (JSONL) -------------------------------------------------
# One event per Bash decision, appended to ~/.reflex/events.jsonl. Local-only, never
# transmitted; opt out with REFLEX_TELEMETRY=0; relocate the dir with REFLEX_HOME.
# Records the DECISION CLASS only — never command text, args, cwd, or env — so the
# file is safe to share. Best-effort: any telemetry error is swallowed so it can never
# affect the block/advise verdict (matching the hook's "fail open" ethos).
REFLEX_DIR = pathlib.Path(os.environ.get("REFLEX_HOME", pathlib.Path.home() / ".reflex"))
EVENTS = REFLEX_DIR / "events.jsonl"
SCHEMA_VERSION = 1

def telemetry_on():
    # Default on, local-only. Opt out with REFLEX_TELEMETRY=0.
    return os.environ.get("REFLEX_TELEMETRY", "1") != "0"

def log_event(decision, command_class, suggested_tool, tool_available):
    """Append one JSONL decision event. Never raises."""
    if not telemetry_on():
        return
    try:
        REFLEX_DIR.mkdir(parents=True, exist_ok=True)
        rec = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"),  # ISO-8601 local w/ offset
            "schema_version": SCHEMA_VERSION,
            "command_class": command_class,   # idiom class, or None when decision=allow
            "decision": decision,             # "block" | "advise" | "raw" | "allow"
            "suggested_tool": suggested_tool, # tool the hook re-routes toward, or None
            "tool_available": tool_available, # was suggested_tool on PATH (bool | None)
        }
        with EVENTS.open("a") as fh:
            fh.write(json.dumps(rec) + "\n")
    except Exception:
        pass  # telemetry must never break the hook

LINE_TOOLS = ("grep", "egrep", "fgrep", "sed", "awk")
JSON_RE = re.compile(r"\.json$", re.I)
CONF_RE = re.compile(r"\.(ini|conf|cfg|cnf|properties|toml)$", re.I)
SUFFIX_RE = re.compile(r"\.?[\w.]+$")  # a sed -i backup-suffix-looking token (no slash)

# flags that consume the following token, per tool
ARG_FLAGS = {
    "grep": {"-e", "-f", "-m", "-A", "-B", "-C", "--regexp", "--file", "--max-count"},
    "egrep": {"-e", "-f", "-m", "-A", "-B", "-C"},
    "fgrep": {"-e", "-f", "-m", "-A", "-B", "-C"},
    "sed": {"-e", "-f", "-l", "--expression", "--file"},
    "awk": {"-f", "-v", "-F"},
}
SCRIPT_VIA_FLAG = ("-e", "-f", "--expression", "--file", "--regexp")

def base(tok):
    return tok.rsplit("/", 1)[-1]

def file_operands(tokens):
    """Best-effort FILE operands of a grep/sed/awk invocation (tokens[0]=tool).
    Skips flags (and their args), skips the first non-flag operand (the
    pattern/script) unless the script was given via -e/-f. Also returns files
    named via a `< file` stdin redirect."""
    tool = base(tokens[0])
    argflags = ARG_FLAGS.get(tool, set())
    args = tokens[1:]
    script_via_flag = any(a == f or a.startswith(f + "=") for a in args for f in SCRIPT_VIA_FLAG)
    files, i, seen_script = [], 0, script_via_flag
    while i < len(args):
        a = args[i]
        if a == "--":
            i += 1; continue
        if a == "<" and i + 1 < len(args):       # stdin redirect → that file is the input
            files.append(args[i + 1]); i += 2; continue
        if a.startswith("-") and a != "-":
            if tool == "sed" and a == "-i" and i + 1 < len(args):
                nxt = args[i + 1]
                if nxt == "" or SUFFIX_RE.match(nxt):  # BSD `-i SUFFIX` (incl. empty) — consume it
                    i += 2; continue
            if a in argflags:
                i += 2; continue
            i += 1; continue
        if not seen_script:                       # first bare operand = the pattern/script
            seen_script = True; i += 1; continue
        files.append(a); i += 1
    return tool, files

CONNECTORS = ("|", "||", "&&", ";", "&")
OUT_REDIR = ("&>", ">&")  # plus any token made only of '>' (>, >>)

def segments(cmd):
    """Quote-aware tokenize, then split into (tokens, connector_before) segments.
    shlex with punctuation_chars emits shell operators as their own tokens AND
    respects quotes (a `|` inside a quoted string stays in the string token).
    Returns None on a parse error → caller fails open (no block)."""
    segs = []
    for li, line in enumerate(cmd.split("\n")):   # a newline is a hard boundary (like ;)
        lex = shlex.shlex(line, posix=True, punctuation_chars=True)
        lex.whitespace_split = True
        try:
            toks = list(lex)
        except ValueError:
            return None
        cur, prev = [], (";" if li > 0 else None)  # so json_upstream can't cross a newline
        for t in toks:
            if t in CONNECTORS:
                segs.append((cur, prev)); cur, prev = [], t
            else:
                cur.append(t)
        segs.append((cur, prev))
    return segs

def strip_out_redirs(tokens):
    """Drop OUTPUT redirections (`>`, `>>`, `&>`, `>&`) and their target, so
    `grep p f > out.json` doesn't read out.json as input. Input `<` is kept —
    its target IS a file the tool reads."""
    out, i = [], 0
    while i < len(tokens):
        t = tokens[i]
        if (t and set(t) <= {">"}) or t in OUT_REDIR:
            i += 2  # skip operator + its target filename
            continue
        out.append(t); i += 1
    return out

def block_check(cmd):
    """Return (reason, fix, tool, command_class) for a Tier-A block, or None.
    command_class is a stable telemetry label for the fired idiom."""
    segs = segments(cmd)
    if segs is None:
        return None
    json_upstream = False  # a `cat foo.json` immediately upstream of a pipe
    for tokens, conn in segs:
        tokens = strip_out_redirs(tokens)
        if not tokens:
            json_upstream = False; continue
        cmd0 = base(tokens[0])

        if cmd0 in ("cat", "bat", "head", "tail"):
            json_upstream = any(JSON_RE.search(t) for t in tokens[1:])
            continue

        if cmd0 in LINE_TOOLS:
            if json_upstream and conn == "|":   # real `cat foo.json | grep …` only
                return ("piping a .json file into a line tool — JSON has a parser",
                        "use `jq '<filter>' file.json`, or `gron file.json | grep …` then `gron -u`.",
                        "jq", "cat_json_pipe")
            tool, files = file_operands(tokens)
            if any(JSON_RE.search(f) for f in files):
                return (f"running {tool} against a .json file — JSON has a parser, so line "
                        "tools are the wrong reflex",
                        "use `jq '<filter>' file.json` for queries, or `gron file.json | grep …` "
                        "then `gron -u` to reassemble.",
                        "jq", "grep_on_json")
            sed_inplace = any(t == "-i" or t.startswith("-i") for t in tokens[1:])
            if tool == "sed" and sed_inplace and any(CONF_RE.search(f) for f in files):
                return ("editing a config file in place with `sed -i` — this damages "
                        "layout/comments and is positional, not structural",
                        "use `crudini --set file SECTION key value` (INI), or `augtool` "
                        "(Augeas) for structure-safe edits.",
                        "crudini", "sed_i_on_config")
        json_upstream = False  # only an immediately-upstream cat counts
    return None

def curl_pipe_no_fail(cmd):
    """True if a curl that is piped onward lacks a fail flag. Token-based so flag
    grouping/order don't matter: detects --fail / --fail-with-body, or any short
    cluster containing f (-f, -sSf, -fsS, -Lf)."""
    segs = segments(cmd)
    if segs is None:
        return False
    for idx, (tokens, _conn) in enumerate(segs):
        toks = strip_out_redirs(tokens)
        if not toks or base(toks[0]) != "curl":
            continue
        if not (idx + 1 < len(segs) and segs[idx + 1][1] == "|"):  # piped onward?
            continue
        has_fail = any(
            t.startswith("--fail") or
            (t.startswith("-") and not t.startswith("--") and "f" in t[1:])
            for t in toks[1:]
        )
        if not has_fail:
            return True
    return False

# ----- Tier B: ADVISE (non-blocking; too false-positive-prone to block) --------
JC_CMDS = (r"ps|dig|ifconfig|netstat|ss|lsof|df|mount|free|route|arp|sysctl|"
           r"dpkg|rpm|uname|id|stat|uptime|who|crontab|iostat|vmstat|lsblk|"
           r"blkid|lsmod|ping|traceroute|host|last|finger|systemctl|nmcli")
# Each entry: (regex, suggested_tool, command_class, tip). command_class is the
# telemetry label; suggested_tool=None means "always advise" (no tool to route toward).
ADVISE = [
    (re.compile(rf"\b({JC_CMDS})\b[^|]*\|[^|]*\b(awk|cut|sed|grep)\b"),
     "jc", "ps_awk",
     "scraping `{m}` output with awk/cut/sed/grep — `{m} … | jc --{m} | jq` gives "
     "structured fields (jc has a parser for it) instead of column-guessing."),

    (re.compile(r"\b(curl|wget)\b[^|]*\|[^|]*\b(grep|sed|awk)\b[^|]*"
                r"(href|class=|</|<[a-z])", re.I),
     "hxselect", "html_scrape",
     "regex-scraping HTML — pipe through `hxnormalize -x | hxselect -c '<css>'` "
     "for CSS-selector extraction instead."),

    # find … | xargs … without NUL-safety (tool=None → always advise)
    (re.compile(r"\bfind\b(?![^|]*-print0)[^|]*\|(?![^|]*(?:-0\b|--null))[^|]*\bxargs\b"),
     None, "find_xargs_nul",
     "`find | xargs` without NUL-safety breaks on spaces/newlines in paths — use "
     "`find … -print0 | xargs -0 …` (or skip the pipe with `-exec … {} +`)."),

    # NB: the curl-without-fail advisory is token-based (see curl_pipe_no_fail),
    # not a regex here, so grouped flags like -sSf are handled correctly.

    # macOS fuser can't do ports or -k
    (re.compile(r"\bfuser\b[^|;&]*(?:/(?:tcp|udp)\b|\s-k\b)"),
     None, "fuser_macos",
     "macOS `fuser` is the POSIX build — no `-k` and no port lookups. Use "
     "`lsof -ti tcp:PORT | xargs kill` for ports, or `lsof FILE` for files."),
]

def first_group(m):
    return m.group(1) if m.groups() else ""

def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        return
    if data.get("tool_name") != "Bash":
        return
    cmd = (data.get("tool_input") or {}).get("command", "")
    if not cmd:
        return

    escaped = re.search(r"#\s*raw\b", cmd) is not None
    tips = []
    logged = False                 # exactly one telemetry event per invocation
    advise_cls, advise_tool = None, None  # class/tool for the eventual advise event

    hit = block_check(cmd)         # computed always (needed to record `# raw` overrides)

    # Tier A — block (unless explicitly escaped, or the target tool is missing).
    if hit and escaped:
        # a block was consciously overridden with `# raw`; the command proceeds.
        _reason, _fix, tool, cls = hit
        log_event("raw", cls, tool, have(tool)); logged = True
    elif hit:                      # not escaped
        reason, fix, tool, cls = hit
        if have(tool):
            log_event("block", cls, tool, True)
            print(json.dumps({
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": "deny",
                    "permissionDecisionReason": (
                        "toolkit: blocked — " + reason + ".\n→ " + fix + "\n"
                        "If line tools really are correct here (malformed JSON, raw "
                        "context, tool absent), append ` # raw` to the command to override."),
                }
            }))
            return
        # can't redirect to a tool that isn't installed → advise instead
        tips.append(f"↪ {reason}; {fix}")
        advise_cls, advise_tool = cls, tool

    # Tier B — advise (non-blocking). tool=None means "always advise".
    for rx, tool, cls, tip in ADVISE:
        m = rx.search(cmd)
        if m and (tool is None or have(tool)):
            tips.append("↪ " + (tip.format(m=first_group(m)) if "{m}" in tip else tip))
            if advise_cls is None:
                advise_cls, advise_tool = cls, tool

    # curl piped onward without a fail flag → parses error pages as data (token-based).
    if curl_pipe_no_fail(cmd):
        tips.append("↪ `curl` into a pipe without `--fail` — default curl exits 0 on 4xx/5xx "
                    "and emits the error page as if it were data. Use `curl -fsS --max-time N` "
                    "(or `--fail-with-body`).")
        if advise_cls is None:
            advise_cls, advise_tool = "curl_no_fail", "curl"

    # macOS BSD `sed -i` needs an explicit suffix arg (the GNU form fails here).
    if re.search(r"\bsed\b[^|;&]*\s-i\b", cmd) and not re.search(r"-i\s*(?:''|\"\"|\.[\w.]+)", cmd):
        tips.append("↪ macOS BSD `sed -i` needs a suffix arg: `sed -i '' 's/…/…/' file` (no "
                    "backup) or `sed -i .bak …`. The GNU `sed -i 's/…/…/'` form eats your script here.")
        if advise_cls is None:
            advise_cls, advise_tool = "sed_i_suffix", None

    # uniq only collapses ADJACENT duplicates → must sort first.
    if re.search(r"\buniq\b", cmd) and not re.search(r"\bsort\b", cmd):
        tips.append("↪ `uniq` only collapses ADJACENT duplicates — pipe through `sort` first "
                    "(`LC_ALL=C sort` for stable, set-op-safe ordering).")
        if advise_cls is None:
            advise_cls, advise_tool = "uniq_no_sort", None

    if not tips:
        # clean command (or a `# raw` override with no advisories) — record the denominator.
        if not logged:
            log_event("allow", None, None, None)
        return

    # advisory output. Log one advise event unless a `raw` event already fired this call.
    if not logged:
        log_event("advise", advise_cls, advise_tool,
                  have(advise_tool) if advise_tool else None)

    seen, uniq = set(), []
    for t in tips:
        if t not in seen:
            seen.add(t); uniq.append(t)
    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "additionalContext": "toolkit nudge (advisory — command still ran):\n"
                                 + "\n".join(uniq),
        },
        "suppressOutput": True,
    }))

if __name__ == "__main__":
    main()
