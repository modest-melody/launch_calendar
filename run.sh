#!/usr/bin/env bash
# Rebuild the Florida launch calendar and push it to GitHub if it changed.
# Output log: data/last_run.log
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p data
{
  echo "=== $(date '+%Y-%m-%d %H:%M:%S') ==="
  python3 update_calendar.py --push
} >> data/last_run.log 2>&1
