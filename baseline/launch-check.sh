#!/bin/bash
set -eu
cd "$(dirname "$0")"
if [[ ${1:-} != --worker ]]; then
  log="logs/scene-$(date +%Y%m%d-%H%M%S).log"
  tmux new-session -d -s duplex-scene "bash launch-check.sh --worker $log"
  ln -sfn "${log#logs/}" logs/scene.log
  exit
fi
log=$2
exec >"$log" 2>&1
trap 'echo "SCENE_CHECK_EXIT $?"' EXIT
DUPLEX_MOTION_CHECK=1 CHECK_LAYOUTS=6 bash baseline.sh --scene-check
python3 verify-scene.py "$log"
