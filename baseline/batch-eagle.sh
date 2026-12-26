#!/bin/bash
set -eu
cd "$(dirname "$0")"
: "${DUPLEX_SOCKET:?Missing Mac socket}"
export DUPLEX_LIVE=1 LIVE_LAYOUTS=6
log=logs/$(basename "$DUPLEX_SOCKET").log
echo "Eagle log $log"
launcher=baseline.sh
if [[ ${1:-} == memory ]]; then launcher=memory-six.sh; fi
lift=0
if [[ ${1:-} == shovel-lift ]]; then lift=1; fi
if [[ ${1:-} == shovel || $lift == 1 ]]; then
    launcher=memory-six.sh
    export LIVE_LAYOUTS=1
fi
tmux new-session -d -s duplex-six -e "DUPLEX_SOCKET=$DUPLEX_SOCKET" -e DUPLEX_LIVE=1 -e "DUPLEX_LIFT=$lift" -e "LIVE_LAYOUTS=$LIVE_LAYOUTS" "bash $launcher >$log 2>&1; echo \$? >$log.exit"
while tmux has-session -t '=duplex-six' 2>/dev/null; do sleep 1; done
exit "$(cat "$log.exit")"
