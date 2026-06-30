---
name: reflex-toolkit
description: "Reflex — a curated agent CLI toolkit + the preference to lean on these over default grep/sed/awk/jq-scraping or many Edit calls; hook + skill + CLAUDE.md table locations."
metadata:
  node_type: memory
  type: project
---

Reflex installs a curated set of long-lived, agent-friendly CLI tools (headless, scriptable, deterministic, machine-parseable) and wires the agent to **actually lean on them** instead of defaulting to inferior tooling/workflows.

**Repo:** macOS / Homebrew. `./install.sh` installs a **14-tool core** and wires the four layers.

**The 14-tool core:** `jq` (keystone JSON processor jc/gron feed) · `jc` (command output→JSON) · `gron` (greppable JSON `path = value;`) · `hxselect` (CSS-selector HTML extract) · `crudini`/`augtool` (structure-safe config edits) · `dwdiff` (word-level diffs) · `gstdbuf`/`unbuffer` (defeat pipe block-buffering) · `expect` (drive interactive prompts) · `sem` (bounded concurrency) · `tmux` (persistent session: `send-keys` + `capture-pane -p`) · `datamash` (column aggregates) · system `lsof`/`ed`.

**Enforcement layers:** (1) a PreToolUse(Bash) **two-tier** hook (`~/.claude/hooks/toolkit-nudge.py`) — **blocks** the high-confidence wrong idioms (grep/sed/awk on a `.json` file, `sed -i` on a config file) via `permissionDecision:deny`, and **advises** the fuzzier ones (`ps|awk`, `curl|grep` HTML); a `# raw` comment bypasses a block. (2) a "Preferred Tooling" table in `~/.claude/CLAUDE.md`. (3) this memory note. (4) the `toolkit` skill.

**Why:** installing tools changes nothing if defaults win; behavior change comes from what's in context at decision time, so the deterministic hook is the backbone and the rest is reinforcement.

**How to apply:** when a task involves parsing command output, JSON/HTML/CSV, config edits, diffing, interactive prompts, or job orchestration, reach for the toolkit tool first; load the `toolkit` skill for the full map. On non-macOS machines these may be absent — fall back silently.
