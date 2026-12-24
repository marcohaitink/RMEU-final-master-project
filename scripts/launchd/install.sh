#!/usr/bin/env bash
# Install (or reinstall) the Tuesday 06:30 run of scripts/weekly_mac.sh on this Mac. Run once:
#   bash scripts/launchd/install.sh
# Remove it again:  launchctl bootout gui/$(id -u)/com.squadra.weekly; rm ~/Library/LaunchAgents/com.squadra.weekly.plist
set -euo pipefail
cd "$(dirname "$0")"
DEST="$HOME/Library/LaunchAgents/com.squadra.weekly.plist"
mkdir -p "$HOME/Library/LaunchAgents"
launchctl bootout "gui/$(id -u)/com.squadra.weekly" 2>/dev/null || true
cp com.squadra.weekly.plist "$DEST"
launchctl bootstrap "gui/$(id -u)" "$DEST"
echo "Installed: every Tuesday at 06:30 (or at the next wake-up)."
echo "Optional, so the Mac is awake then:  sudo pmset repeat wakeorpoweron TU 06:25:00"
echo "Test it now:  launchctl kickstart gui/$(id -u)/com.squadra.weekly   (log: outputs/updates/)"
