#!/bin/bash
set -eu
cd "$(dirname "$0")"
: "${DUPLEX_SOCKET:?Missing Mac socket}"
export DUPLEX_LIVE=1 LIVE_LAYOUTS=6
log=logs/$(basename "$DUPLEX_SOCKET").log
echo "Eagle log $log"
launcher=baseline.sh
lift=0
start=0
grasp=0
live=1
case "${1:-}" in
    "") ;;
    memory) launcher=memory-six.sh ;;
    memory-lift)
        launcher=memory-six.sh
        lift=1
        start=${2:-0}
        [[ $start =~ ^[0-5]$ ]] || exit 2
        export LIVE_LAYOUTS=$((6-start))
        ;;
    live-grasp-six|live-grasp|offline-grasp)
        launcher=memory-six.sh
        if [[ $1 != live-grasp-six ]]; then export LIVE_LAYOUTS=1; fi
        lift=1
        grasp=1
        if [[ $1 == offline-grasp ]]; then live=0; fi
        ;;
    shovel|shovel-lift)
        launcher=memory-six.sh
        export LIVE_LAYOUTS=1
        if [[ $1 == shovel-lift ]]; then lift=1; fi
        ;;
    *) echo "Unknown batch mode" >&2; exit 2 ;;
esac
tmux new-session -d -s duplex-six -e "DUPLEX_SOCKET=$DUPLEX_SOCKET" -e "DUPLEX_LIVE=$live" -e "DUPLEX_GRASP_ACTION=$grasp" -e "DUPLEX_LIFT=$lift" -e "DUPLEX_START_LAYOUT=$start" -e "LIVE_LAYOUTS=$LIVE_LAYOUTS" "bash $launcher >$log 2>&1; echo \$? >$log.exit"
while tmux has-session -t '=duplex-six' 2>/dev/null; do sleep 1; done
exit "$(cat "$log.exit")"
