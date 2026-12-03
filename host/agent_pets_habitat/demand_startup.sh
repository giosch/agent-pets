#!/bin/sh
# Startup-only watchdog, gone immediately on readiness; no idle monitor.
set -eu
parent=$1
attempt=$2
trap '' TERM
count=0
while [ "$count" -lt 20 ]; do
  # An orphan must not signal a recycled original parent PID.
  actual=$(/bin/ps -p "$$" -o ppid= | tr -d ' ')
  [ "$actual" = "$parent" ] || exit 0
  if [ -f "$attempt.ready" ]; then
    IFS= read -r ready < "$attempt.ready" || :
    [ "${ready:-}" = "$parent" ] && exit 0
  fi
  sleep 1
  count=$((count+1))
done
# The watchdog holds this process group alive, preventing group-ID reuse.
group=$(/bin/ps -p "$$" -o pgid= | tr -d ' ')
[ "$group" = "$parent" ] || exit 70
kill -TERM -- "-$group" 2>/dev/null || :
sleep 1
kill -KILL -- "-$group" 2>/dev/null || :
