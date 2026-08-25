#!/bin/zsh
# Installs job-radar as a macOS LaunchAgent that polls every 30 minutes.
# Portable: works for any user from wherever the repo is cloned.
set -e
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
LABEL="com.jobradar.poll"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
mkdir -p "$HOME/Library/LaunchAgents" "$ROOT/logs"

cat > "$PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key>
  <array><string>/bin/zsh</string><string>$ROOT/scripts/run_poll.sh</string></array>
  <key>StartInterval</key><integer>1800</integer>
  <key>RunAtLoad</key><true/>
  <key>StandardOutPath</key><string>$ROOT/logs/poll.out.log</string>
  <key>StandardErrorPath</key><string>$ROOT/logs/poll.err.log</string>
</dict></plist>
EOF

launchctl unload "$PLIST" 2>/dev/null || true
launchctl load -w "$PLIST"
echo "Installed $LABEL — polling every 30 min."
echo "Logs: $ROOT/logs/poll.out.log"
echo "Stop it with: scripts/uninstall_launchagent.sh"
