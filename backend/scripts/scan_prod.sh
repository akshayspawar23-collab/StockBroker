#!/bin/zsh
# Bridge scan: run from this Mac against production Railway Postgres.
# Yahoo blocks Railway's datacenter IP; this machine's IP is not blocked.
# Schedule (IST market hours) example crontab entries:
#   30 4 * * 1-5  /bin/zsh <repo>/backend/scripts/scan_prod.sh   # 10:00 IST pre-open
#   0  6 * * 1-5  /bin/zsh <repo>/backend/scripts/scan_prod.sh   # 11:30 IST mid-session
#   30 8 * * 1-5  /bin/zsh <repo>/backend/scripts/scan_prod.sh   # 14:00 IST session
set -eu
REPO_DIR="${0:A:h:h}"
cd "$REPO_DIR"
exec backend/.venv/bin/python scripts/scan_prod.py
