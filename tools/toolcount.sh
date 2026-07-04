#!/usr/bin/env bash
set -euo pipefail
# Derive every tool count / list from tools/manifest.tsv — the single source of truth —
# so no number in the installer, Makefile, or docs is ever hand-typed (and can't drift).
#
# Usage: tools/toolcount.sh [packages|commands|system|brew|pipx|verify|summary]
#   packages  installable packages (brew + pipx, unique)          -> 12
#   commands  installed commands provided by those packages (uniq)-> 13
#   system    pre-existing macOS commands the toolkit leans on    ->  2
#   brew      brew formula names (unique, space-separated)
#   pipx      pipx package names (unique, space-separated)
#   verify    every command name (installed + system) for verify loops
#   summary   one-line "packages=.. installed_commands=.. system_commands=.."

M="$(cd "$(dirname "$0")" && pwd)/manifest.tsv"

# Strip comments and blank lines; emit only data rows.
strip() { grep -v '^[[:space:]]*#' "$M" | grep -v '^[[:space:]]*$'; }

packages=$(strip | awk -F'\t' '$1!="system"{print $2}' | LC_ALL=C sort -u | wc -l | tr -d ' ')
installed_cmds=$(strip | awk -F'\t' '$1!="system"{print $3}' | LC_ALL=C sort -u | wc -l | tr -d ' ')
system_cmds=$(strip | awk -F'\t' '$1=="system"{print $3}' | LC_ALL=C sort -u | wc -l | tr -d ' ')

case "${1:-summary}" in
  packages) echo "$packages" ;;
  commands) echo "$installed_cmds" ;;
  system)   echo "$system_cmds" ;;
  brew)     strip | awk -F'\t' '$1=="brew"{print $2}' | LC_ALL=C sort -u | tr '\n' ' ' | sed 's/ $//' ;;
  pipx)     strip | awk -F'\t' '$1=="pipx"{print $2}' | LC_ALL=C sort -u | tr '\n' ' ' | sed 's/ $//' ;;
  verify)   strip | awk -F'\t' '{print $3}' ;;
  summary)  echo "packages=$packages installed_commands=$installed_cmds system_commands=$system_cmds" ;;
  *) echo "usage: $0 [packages|commands|system|brew|pipx|verify|summary]" >&2; exit 2 ;;
esac
