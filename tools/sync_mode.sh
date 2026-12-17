#!/usr/bin/env bash
# Which sync the deploy workflow runs (plan §10 trigger table). Prints full, new-only or none.
#
# Usage: tools/sync_mode.sh EVENT_NAME BEFORE_SHA AFTER_SHA
#   EVENT_NAME  github.event_name: push, schedule or workflow_dispatch
#   BEFORE_SHA  github.event.before (the branch tip before the push)
#   AFTER_SHA   github.sha
#
# A push syncs new games when any of its commits changed data/nightshift/, not just the last
# one. When "before" is all zeros or not in the history (new branch, force push) the push is
# treated as a registry change: syncing new games is always safe. No pipe into grep -q: under
# pipefail an early match can SIGPIPE git diff and read as "no change" (Codex P3-7). Tested in tests/test_workflow.py.
set -euo pipefail

event=$1 before=$2 after=$3
if [ "$event" != "push" ]; then
  echo full
elif [ "$before" = "0000000000000000000000000000000000000000" ] \
  || ! git cat-file -e "$before^{commit}" 2>/dev/null \
  || ! git diff --quiet "$before" "$after" -- data/nightshift/; then
  echo new-only
else
  echo none
fi
