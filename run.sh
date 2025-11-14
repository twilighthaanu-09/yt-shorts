#!/usr/bin/env bash
# helper: run with URL as arg or via stdin
if [ -t 0 ] && [ -z "$1" ]; then
  echo "Usage: $0 <youtube-url>  OR  echo '<youtube-url>' | $0"
  exit 1
fi
if [ -n "$1" ]; then
  python3 src/main.py --youtube-url "$1" "$@"
else
  python3 src/main.py "$@"
fi