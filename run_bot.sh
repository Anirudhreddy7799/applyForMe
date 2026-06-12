#!/bin/bash
# Daily bot runner — called by cron at 7am and 11am PST
# Logs to logs/YYYY-MM-DD_HH-MM.log

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LOG_DIR="$SCRIPT_DIR/logs"
mkdir -p "$LOG_DIR"

TIMESTAMP="$(date '+%Y-%m-%d_%H-%M')"
LOG_FILE="$LOG_DIR/run_${TIMESTAMP}.log"

echo "=== Job Bot Run: $(date) ===" | tee -a "$LOG_FILE"

# Activate virtual environment
source "$SCRIPT_DIR/venv/bin/activate"

# Run the bot — all portals, all profiles
python "$SCRIPT_DIR/main.py" 2>&1 | tee -a "$LOG_FILE"

EXIT_CODE=$?

echo "" | tee -a "$LOG_FILE"
echo "=== Run finished: $(date) | Exit: $EXIT_CODE ===" | tee -a "$LOG_FILE"

# Keep only last 30 log files
ls -t "$LOG_DIR"/run_*.log 2>/dev/null | tail -n +31 | xargs rm -f 2>/dev/null || true

exit $EXIT_CODE
