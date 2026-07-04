#!/usr/bin/env bash
set -euo pipefail
# Install the verified agent CLI toolkit. macOS / Homebrew + pipx. Idempotent.

if ! command -v brew >/dev/null 2>&1; then
  echo "Homebrew is required (https://brew.sh). On Linux, install the equivalents with your package manager." >&2
  exit 1
fi

# formula -> command(s) it provides
#   parallel->sem   augeas->augtool   html-xml-utils->hxselect   coreutils->gstdbuf   expect->expect/unbuffer
# tmux: persistent, scriptable session the agent drives blind (send-keys) and scrapes
#       anytime (capture-pane -p); not a macOS default. macOS ships /usr/bin/screen as a
#       weaker zero-install fallback.
# jq is the keystone consumer: jc and gron both pipe into it. Ensure it's present.
# The formula/command lists come from tools/manifest.tsv (single source of truth) via
# tools/toolcount.sh, so this installer can never drift from the docs or verify loop.
HERE="$(cd "$(dirname "$0")" && pwd)"
read -r -a BREW <<< "$("$HERE/toolcount.sh" brew)"

need=()
for p in "${BREW[@]}"; do
  brew list --formula "$p" >/dev/null 2>&1 || need+=("$p")
done
if ((${#need[@]})); then
  echo "Installing: ${need[*]}"
  brew install "${need[@]}"
else
  echo "All brew formulae already present."
fi

for pkg in $("$HERE/toolcount.sh" pipx); do
  if ! command -v "$pkg" >/dev/null 2>&1; then
    if command -v pipx >/dev/null 2>&1; then
      pipx install "$pkg"
    else
      echo "pipx not found — run: brew install pipx && pipx install $pkg"
    fi
  fi
done

echo
echo "Verification:"
for t in $("$HERE/toolcount.sh" verify); do
  printf "  %-9s %s\n" "$t" "$(command -v "$t" 2>/dev/null || echo MISSING)"
done

cat <<'NOTE'

Not auto-installed (name collisions or unpackaged):
  - pup (HTML): brew 'pup' is the unrelated Datadog CLI. Use hxselect, or:
      go install github.com/ericchiang/pup@latest
  - flock: not on macOS (it's a Linux util-linux tool). lockf(1) IS present on macOS but
    differs from Linux flock. For a portable mutex use 'sem' (GNU parallel).
  - spiff (tolerance diff): archival comp.sources.unix C source; build from source if needed.
  - sam / ssam (structural editor): brew install plan9port (large).
NOTE
