#!/bin/zsh
# Full market-hours bridge cycle from this Mac to production Railway Postgres:
#   1. Fresh scan + outcome tracking (Yahoo serves this machine's IP)
#   2. Exit-plan backfill for any position saved without one
# Logs to ~/Library/Logs/stockbroker-bridge.log for troubleshooting.
set -eu
REPO_DIR="${0:A:h:h:h}"
LOG="$HOME/Library/Logs/stockbroker-bridge.log"
mkdir -p "$(dirname "$LOG")"
{
  echo "==== $(date '+%Y-%m-%d %H:%M:%S %Z') bridge cycle start ===="
  cd "$REPO_DIR/backend"
  .venv/bin/python scripts/scan_prod.py
  .venv/bin/python scripts/plan_orders.py
  echo "==== bridge cycle done ===="
} >> "$LOG" 2>&1
