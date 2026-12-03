#!/bin/sh
# launchd serializes this label. Charge before Python, including failed exec/import.
set -eu
profile=$1
launcher=$2
generation=$3
case "$generation" in ''|*[!0-9a-f]*) exit 70;; esac
[ "${#generation}" -eq 32 ] || exit 70
token="$profile/wake/$generation/run"
[ -f "$token" ] || exit 0
mkdir -p "$profile/starts" "$profile/tripped" "$profile/backlog"
counter="$profile/starts/$generation"
attempts=0
if [ -f "$counter" ]; then IFS= read -r attempts < "$counter" || :; fi
case "$attempts" in ''|*[!0-9]*) attempts=3;; esac
if [ -f "$profile/tripped/$generation" ] || [ "$attempts" -ge 3 ]; then
  # Publish the trip before moving only this generation's marker.
  /bin/date +%s > "$profile/tripped/$generation"
  if [ -f "$token" ]; then mv "$token" "$profile/backlog/$generation"; fi
  exit 0
fi
printf '%s\n' "$((attempts+1))" > "$counter.tmp"
mv "$counter.tmp" "$counter"
attempt=$(mktemp "$profile/attempt.$generation.XXXXXXXX")
"$(dirname "$launcher")/demand-startup" "$$" "$attempt" &
exec "$launcher" --state-dir "$profile" demand-worker --attempt "$attempt"
