#!/usr/bin/env bash
set -euo pipefail
# Wire the four behavior-change layers into a Claude Code config dir. Idempotent.
# Override target with CLAUDE_HOME (default ~/.claude).

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/.." && pwd)"
CLAUDE="${CLAUDE_HOME:-$HOME/.claude}"

echo "Wiring toolkit into: $CLAUDE"
mkdir -p "$CLAUDE/hooks" "$CLAUDE/skills/toolkit"

# 1) PreToolUse hook (the deterministic backbone)
cp "$REPO/claude/hooks/toolkit-nudge.py" "$CLAUDE/hooks/toolkit-nudge.py"
chmod +x "$CLAUDE/hooks/toolkit-nudge.py"
echo "  [1/4] hook script -> $CLAUDE/hooks/toolkit-nudge.py"

# 2) toolkit skill (depth on demand)
cp "$REPO/claude/skills/toolkit/SKILL.md" "$CLAUDE/skills/toolkit/SKILL.md"
echo "  [2/4] skill -> $CLAUDE/skills/toolkit/SKILL.md"

# 3) settings.json — merge the PreToolUse hook (idempotent, preserves existing).
#    Pass the ACTUAL hook path so a non-default CLAUDE_HOME points at the copied hook.
echo "  [3/4] settings.json:"
python3 "$REPO/claude/merge-settings.py" "$CLAUDE/settings.json" "$CLAUDE/hooks/toolkit-nudge.py" | sed 's/^/        /'

# 4) CLAUDE.md — insert OR replace the Preferred Tooling section (idempotent; re-applies updates)
echo "  [4/4] CLAUDE.md:"
python3 "$REPO/claude/merge-claudemd.py" "$CLAUDE/CLAUDE.md" "$REPO/claude/CLAUDE.snippet.md" | sed 's/^/        /'

echo
echo "Done. In Claude Code, open /hooks once (or restart) so the new PreToolUse hook loads."
echo "Optional: copy claude/memory/agent-cli-toolkit.md into your auto-memory dir if you use auto-memory."
