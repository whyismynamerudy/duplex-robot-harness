#!/bin/bash
set -eu
cd "$(dirname "$0")"
: "${DUPLEX_SOCKET:?Missing Mac socket}"
log=logs/timing-$(basename "$DUPLEX_SOCKET").log
echo "Eagle log $log"
tmux new-session -d -s duplex-timing -e "DUPLEX_SOCKET=$DUPLEX_SOCKET" "unset DUPLEX_LIVE; DUPLEX_TIMING_CHECK=1 DUPLEX_MOTION_CHECK=1 CHECK_LAYOUTS=1 bash baseline.sh --scene-check >$log 2>&1; echo \$? >$log.exit"
while tmux has-session -t '=duplex-timing' 2>/dev/null; do sleep 1; done
test "$(cat "$log.exit")" = 0
grep -q 'TIMING_CHECK_COMPLETE' "$log"
