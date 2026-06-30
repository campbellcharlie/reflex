#!/usr/bin/env bash
set -euo pipefail
# Full bootstrap: install the CLI tools, then wire the Claude Code layers.
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "==> Installing CLI tools"
"$HERE/tools/install-tools.sh"

echo
echo "==> Wiring Claude Code config"
"$HERE/claude/install-claude.sh"

echo
echo "All set. Tools installed; the hook, CLAUDE.md table, and skill are wired."
echo "Layer 3 (memory) is NOT auto-installed — copy claude/memory/agent-cli-toolkit.md into"
echo "your auto-memory dir if you use one. Open /hooks in Claude Code (or restart) to load the hook."
