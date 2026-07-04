---
name: toolkit
description: A curated agent CLI toolkit — reach for these headless, deterministic, machine-parseable tools instead of defaulting to line-tool scraping of structured data or many Edit calls. Use when a task involves parsing command output, querying JSON/HTML/CSV, editing config files, diffing noisy output, driving interactive prompts, orchestrating parallel jobs, or scripted multi-edits. macOS box; tools installed & verified.
---

# Agent CLI toolkit

Long-lived, agent-friendly CLI tools that target the usual wrong reflexes (grep/sed/awk-on-structured-data, many-Edit mechanical changes). Prefer the **right** column. A PreToolUse hook (`~/.claude/hooks/toolkit-nudge.py`) blocks the high-confidence wrong idioms (grep/sed/awk on a `.json` file, `sed -i` on a config file) and advises on the fuzzier ones; append `# raw` to a command to override a block.

## When you'd reach for… → use instead

Everything below is installed by the toolkit or a stock macOS system tool — all on PATH.

### Parsing command output
- `ps`/`dig`/`ifconfig`/`id`/`df`/`netstat`/`mount`/`free`/`systemctl`/`uptime`/`lsof` piped to awk/cut/grep → **`<cmd> | jc --<cmd> | jq`** — jc has a parser per command; you get real fields, not column indices.

### JSON / HTML / CSV
- Grep/sed on JSON → **`jq`**, or **`gron`** to flatten to `path = value;` (grep it, then `gron -u` to reassemble).
- Extract from HTML → **`hxnormalize -x | hxselect -c '<css-selector>'`** (CSS selectors).
- CSV aggregates/transforms → **`datamash`** (groupby/sum/mean/median/transpose).

### Editing
- One mechanical change spread over many `Edit` calls → a single **`ed`** script (or **`ex -s`**, the system line editor).
- INI/`.conf`/`.toml` edits → **`crudini`** (get/set/del) or **`augtool`** (Augeas) — structure-safe, no whitespace/comment damage; not `sed -i`.

### Diffing
- Noisy text diff → **`dwdiff`** (word-level — ignores reflow/whitespace churn).

### Subprocess plumbing
- Output buffered to nothing through a pipe → **`gstdbuf -oL <cmd>`** or **`unbuffer <cmd>`** so it streams live.
- Interactive prompt (ssh/sudo/passwd/REPL) → **`expect`** (drive it headlessly); capture TTY-gated output with the system **`script -c`**.
- Persistent session to drive across turns and re-scrape on demand (dev server, REPL, long ssh) → **`tmux new-session -d -s NAME 'cmd'`**, then **`tmux send-keys -t NAME '…' Enter`** and **`tmux capture-pane -t NAME -p -S -`** (full scrollback to stdout); **`tmux -CC`** for a structured event stream. Keeps scrollback and stays addressable by name (unlike a bare `&`). Stock-macOS fallback: `/usr/bin/screen -dmS` + `screen -X hardcopy`.

### Orchestration
- Bound parallel-job concurrency / cross-process mutex → **`sem -j N … ; sem --wait`** (from GNU parallel). Pass **`--id NAME`** in scripts (the tty-derived default id collides); `--bg` is the default so **`sem --wait`** before reading outputs.
- "What process holds this file/port?" before kill → **`lsof FILE`**, or **`lsof -ti tcp:PORT | xargs kill`**. NB: macOS `fuser` is the POSIX build — file-only, **no `-k`, no port lookups** — so reach for `lsof`.

## High-value flags & macOS BSD gotchas

The mistakes worth preventing:

- **`jq`** — pass external values with `--arg`/`--argjson` (never string-interpolate into the filter); `-r` for shell/text output; `-e` to branch on the result (exit `4` = no output, `1` = null/false); `-c` for NDJSON; `-n` to construct; `-S` for diffable output.
- **`curl`** — baseline `curl -fsS --max-time N` (default exits 0 on 4xx/5xx and prints the error page as data); `--fail-with-body` when you need the error payload; `-w '%{http_code}'`; never `-k` on real/auth endpoints.
- **`diff`** — `-q` + exit status for boolean "changed?" (0/1/>1); `-u` for patches; beware `set -e` aborting on the normal exit-1; `command diff` to avoid the `--color` alias in captured output.
- **`grep`/`rg`** — default to `-F` for literals, `-w` for whole-word; `/usr/bin/grep` has **no `-P`** (BSD) — use `rg -P` for PCRE. `rg` skips .gitignore/hidden/binary by default → `--no-ignore`/`--hidden`/`-uu` for completeness, `--no-config` for determinism, `--json` for parseable output.
- **`find`/`xargs`** — `find … -print0 | xargs -0 …` (or `-exec … {} +`); never word-split paths. (BSD `xargs -r` is a no-op — pass it anyway for GNU portability.)
- **`sort` & friends** — `LC_ALL=C sort` for `sort`/`comm`/`uniq`/`join`/`datamash -g` (locale collation silently breaks set-ops; the consumer must share collation); `uniq`/`comm`/`join` need **pre-sorted** input; `sort -c` is a cheap "is it sorted?" guard.
- **BSD `sed`/`awk`/`tr`** — `sed -i '' 's/…/…/' f` (suffix arg mandatory); `-E` for `+ ? | ( )`; no `\d`/`\w`/`\b`/`\U` (use `[[:digit:]]`, word-boundary `[[:<:]]`/`[[:>:]]`); awk has no `gensub`/`asort`/`FIELDWIDTHS` and is byte- not char-aware; `LC_ALL=C tr …` on non-ASCII input.
- **`ed`/`augtool`** — both silently no-op without a save: end `ed` scripts with `w`, run `augtool -s` (and `match`/`print` first — no lens = no edit).
- **`tmux`** — `send-keys` needs `Enter` as its own arg; `capture-pane -p -S - -J` for full joined scrollback (plain `-p` misses history).
- **`wc -l`** counts newlines — undercounts a final unterminated line; use `awk 'END{print NR}'` when unsure.

## Caveats
- The blocking hook is a **heuristic, not a shell parser**: it reliably catches the common
  wrong idioms (grep/sed/awk on a `.json` file, `sed -i` on a config) but by design lets edge
  cases slip through rather than risk a wrong block — command wrappers (`sudo grep …`),
  here-strings (`grep p f <<< x.json`), and process substitution aren't modeled. Append `# raw`
  to consciously bypass a block.
- These are aids, not laws — a simple `grep` for a quick one-off is fine. On non-macOS machines some are absent; fall back silently.
- **Telemetry is local-only and opt-out.** The hook appends one JSON line per Bash decision to `~/.reflex/events.jsonl` — decision class only (block/advise/raw/allow), suggested tool, and PATH availability. No command text, args, cwd, or env is logged, and nothing is transmitted. Disable with `REFLEX_TELEMETRY=0`; relocate with `REFLEX_HOME`.
- **Installed by the toolkit (brew/pipx):** jq, jc, gron, dwdiff, sem, augtool, hxselect, expect, unbuffer, gstdbuf, crudini, datamash, tmux.
- **Stock macOS system tools it leans on (already on PATH):** fuser, ed, ex, script, screen.
- **Not installed — extra step if a task needs it:** real `pup` for HTML (brew `pup` is the unrelated Datadog CLI; use `hxselect`, or `go install github.com/ericchiang/pup@latest`). Situational `brew install` away: `cscope`/`global` (C code navigation), `cflow` (call graph), `pdfgrep` (search PDFs), `tre` (`tre-agrep` fuzzy match), `task-spooler` (`tsp` job queue).
