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

# Run the hook test suite (allow/deny/advise + false-positive cases) + count/copy lint
test:
	@python3 tests/test_hook.py
	@python3 tests/test_toolcount.py

# Show which toolkit commands are on PATH (command list from tools/manifest.tsv)
verify:
	@for t in $$(./tools/toolcount.sh verify); do \
		printf "  %-9s %s\n" "$$t" "$$(command -v $$t 2>/dev/null || echo MISSING)"; \
	done
