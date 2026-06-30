## Preferred Tooling (when installed; macOS box has these)

When you'd reach for the left, prefer the right. A PreToolUse hook enforces the high-confidence cases (blocks grep/sed/awk on JSON and `sed -i` on config) and advises on the rest; the `toolkit` skill has the full map.

- Parsing `ps`/`dig`/`ifconfig`/`id`/`df`/`netstat`/`systemctl` output → **`<cmd> | jc --<cmd> | jq`** (structured), not awk/cut/grep column-guessing.
- Grep/sed on JSON → **`jq`**, or **`gron`** to flatten to grep-able `path = value;` then `gron -u`.
- Extracting from HTML → **`hxselect -c '<css>'`** (after `hxnormalize -x`), not regex on `curl` output.
- Editing INI/`.conf` → **`crudini`** / **`augtool`** (structure-safe), not `sed -i`.
- Many sequential `Edit` calls for one mechanical change → one **`ed`/`ex`** script.
- Diffing noisy output → **`dwdiff`** (word-level, add `-P` for prose), not raw `diff`. For a yes/no "changed?" use **`diff -q`** and branch on exit status (0 same / 1 differ / >1 error).
- Streaming a subprocess through a pipe → **`gstdbuf -oL`** / **`unbuffer`** so output isn't block-buffered to nothing.
- Driving an interactive prompt (ssh/sudo/REPL) → **`expect`**, not hoping a bare pipe works.
- A long-lived/persistent session to drive blind and re-scrape (dev server, REPL, ssh box) → **`tmux new-session -d`** + **`send-keys … Enter`** + **`capture-pane -p -S -`** (control mode `-CC` for structured events), not a bare backgrounded `&` you can't read back.
- Bounding parallel-job concurrency / mutex → **`sem -j N`** (pass `--id` in scripts; `sem --wait` before reading results); "what holds this file/port?" → **`lsof FILE`** / **`lsof -ti tcp:PORT | xargs kill`** (macOS `fuser` can't do ports or `-k`).
- Word-frequency/aggregate over columns → **`datamash`** (groupby/mean/sum; pre-`sort` or use `-s`), not bespoke awk.

**macOS BSD reflexes (these are the mistakes to prevent):**
- Pass values into `jq` with **`--arg`/`--argjson`**, never string-interpolate; use **`-r`** for shell consumption and **`-e`** to branch (exit 4 = no output).
- Network fetch you'll parse → **`curl -fsS --max-time N`** (default curl exits 0 on 4xx/5xx and prints the error page as data).
- `find … -print0 | xargs -0 …` (or `-exec … {} +`) — never word-split filenames.
- `LC_ALL=C sort …` for `sort`/`comm`/`uniq`/`join` (locale collation silently breaks set-ops; `uniq`/`comm`/`join` need pre-sorted input).
- In-place edit: macOS **`sed -i '' 's/…/…/' f`** (suffix arg mandatory). No `\d`/`\w`/`\b` in BSD `sed`/`grep`/`awk` — use `[[:digit:]]`, `grep -w`. `/usr/bin/grep` has no `-P` (use `rg -P`).

These are aids, not laws — if the simple tool is genuinely clearer for a one-off, use it. On machines without these installed, fall back silently.
