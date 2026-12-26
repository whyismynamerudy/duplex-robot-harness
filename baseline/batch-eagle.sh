#!/bin/bash
set -eu
cd "$(dirname "$0")"
: "${DUPLEX_SOCKET:?Missing Mac socket}"
export DUPLEX_LIVE=1 LIVE_LAYOUTS=6
log=logs/$(basename "$DUPLEX_SOCKET").log
echo "Eagle log $log"
tmux new-session -d -s duplex-six -e "DUPLEX_SOCKET=$DUPLEX_SOCKET" -e DUPLEX_LIVE=1 -e LIVE_LAYOUTS=6 "bash baseline.sh >$log 2>&1; echo \$? >$log.exit"
while tmux has-session -t '=duplex-six' 2>/dev/null; do sleep 1; done
exit "$(cat "$log.exit")"
