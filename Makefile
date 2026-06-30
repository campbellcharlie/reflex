# Reflex — install the agent CLI toolkit and wire Claude Code.
.PHONY: install tools claude verify test

# Install tools + wire Claude Code config
install:
	./install.sh

# Install just the CLI tools
tools:
	./tools/install-tools.sh

# Wire just the Claude Code layers
claude:
	./claude/install-claude.sh

# Run the hook test suite (allow/deny/advise + false-positive cases)
test:
	@python3 tests/test_hook.py

# Show which toolkit commands are on PATH
verify:
	@for t in jc jq gron dwdiff sem augtool hxselect unbuffer gstdbuf crudini datamash expect tmux lsof ed; do \
		printf "  %-9s %s\n" "$$t" "$$(command -v $$t 2>/dev/null || echo MISSING)"; \
	done
