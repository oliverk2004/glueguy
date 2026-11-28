#!/usr/bin/env bash
# Scan the repository for terms on a denylist that is NOT stored in the repository.
#
# Usage: bash scripts/denylist-scan.sh [tree|history]
#   tree     (default) tracked files and their names in the current checkout
#   history  every commit reachable from any ref: contents, file names, messages
#
# The denylist comes from $DENYLIST (CI secret) or .git/info/denylist (local):
# one extended regex per line, case-insensitive, '#' comments allowed.
# Only locations are printed (file:line or commit), never the matched text.
# Exit code 1 if anything matches.
set -euo pipefail

mode="${1:-tree}"
patterns="$(mktemp)"
trap 'rm -f "$patterns"' EXIT

local_list="$(git rev-parse --git-dir)/info/denylist"
if [ -n "${DENYLIST:-}" ]; then
  printf '%s\n' "$DENYLIST" | grep -vE '^[[:space:]]*(#|$)' > "$patterns" || true
elif [ -f "$local_list" ]; then
  grep -vE '^[[:space:]]*(#|$)' "$local_list" > "$patterns" || true
fi
if [ ! -s "$patterns" ]; then
  echo "denylist-scan: no denylist available (DENYLIST or .git/info/denylist); nothing scanned."
  exit 0
fi

content=""
names=""
messages=""
case "$mode" in
  tree)
    content=$(git grep -n -I -i -E -f "$patterns" -- . | cut -d: -f1-2 || true)
    names=$(git ls-files | grep -i -E -f "$patterns" || true)
    ;;
  history)
    revs=$(git rev-list --all)
    if [ -n "$revs" ]; then
      # shellcheck disable=SC2086
      content=$(git grep -n -I -i -E -f "$patterns" $revs -- . | cut -d: -f1-3 | sort -u || true)
      names=$(git log --all --name-only --pretty=format: | sort -u | grep -i -E -f "$patterns" || true)
      for rev in $revs; do
        if git log -1 --format=%B "$rev" | grep -q -i -E -f "$patterns"; then
          messages="${messages}${rev}"$'\n'
        fi
      done
    fi
    ;;
  *)
    echo "usage: bash scripts/denylist-scan.sh [tree|history]" >&2
    exit 2
    ;;
esac

if [ -z "$content" ] && [ -z "$names" ] && [ -z "$messages" ]; then
  echo "denylist-scan ($mode): clean."
  exit 0
fi
count() { if [ -n "$1" ]; then printf '%s\n' "$1" | grep -c .; else echo 0; fi; }
if [ -n "${CI:-}" ]; then
  # CI logs of a public repository are public: report counts only, never paths
  # (a path could itself contain a term). Run the scan locally for locations.
  echo "denylist-scan ($mode): denylisted terms found:" \
    "$(count "$content") content line(s), $(count "$names") file name(s)," \
    "$(count "$messages") commit message(s). Run 'bash scripts/denylist-scan.sh $mode' locally."
  exit 1
fi
echo "denylist-scan ($mode): denylisted terms found (terms not shown):"
[ -n "$content" ] && printf '%s\n' "$content" | sed 's/^/  - content: /'
[ -n "$names" ] && printf '%s\n' "$names" | sed 's/^/  - file name: /'
[ -n "$messages" ] && printf '%s' "$messages" | sed 's/^/  - commit message: /'
exit 1
