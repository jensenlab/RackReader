#!/bin/bash
LABEL=edu.jensenlab.rackreader
launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null
rm -f "$HOME/Library/LaunchAgents/$LABEL.plist"
echo "RackReader service removed (scans stay in ~/RackReaderData)."
