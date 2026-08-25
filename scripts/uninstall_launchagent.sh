#!/bin/zsh
# Stops and removes the job-radar LaunchAgent.
PLIST="$HOME/Library/LaunchAgents/com.jobradar.poll.plist"
launchctl unload "$PLIST" 2>/dev/null || true
rm -f "$PLIST"
echo "Uninstalled com.jobradar.poll."
