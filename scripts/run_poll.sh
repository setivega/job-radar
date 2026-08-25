#!/bin/zsh
# Runs one job-radar poll. Invoked by the LaunchAgent on a schedule, or by hand.
cd "$(dirname "$0")/.." || exit 1

# API keys live in scripts/secrets.sh (gitignored). To set up:
#   cp scripts/secrets.example.sh scripts/secrets.sh   then edit it.
[ -f scripts/secrets.sh ] && source scripts/secrets.sh

# Make sure python3 is findable (LaunchAgent runs with a minimal PATH).
command -v python3 >/dev/null 2>&1 || export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"

echo "===== poll $(date '+%Y-%m-%d %H:%M:%S') ====="
python3 run.py
echo "===== done $(date '+%Y-%m-%d %H:%M:%S') ====="
