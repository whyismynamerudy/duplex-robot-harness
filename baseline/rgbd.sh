#!/usr/bin/env bash
# Offline only. Keep upstream RGB configuration intact.
set -euo pipefail
cd "$(dirname "$0")"
unset DUPLEX_SOCKET DUPLEX_LIVE DUPLEX_SPATIAL DUPLEX_TIMING_CHECK DUPLEX_MISS DUPLEX_HELDOUT
export CHECK_LAYOUTS=1
case "${1:-pickup}" in
  pickup) ;;
  heldout) export DUPLEX_HELDOUT=1 CHECK_LAYOUTS=6 ;;
  miss) export DUPLEX_MISS=1 ;;
  *) echo "Expected pickup, heldout or miss"; exit 2 ;;
esac
export DUPLEX_SIM=6 DUPLEX_RGBD=1 DUPLEX_CAMERA_STRIDE=1
depth_tree=$(mktemp -d ./dojo-depth.XXXXXX)
launcher=$(mktemp ./rgbd-run.XXXXXX)
trap 'rm -f "$launcher"; rm -rf "$depth_tree"' EXIT
tar -C dojo6 --exclude=.git --exclude=eval_result -cf - . | tar -C "$depth_tree" -xf -
sed -i 's/^    depth: false/    depth: true/' "$depth_tree/env_cfg/arx_x5.yml"
sed -i 's/^    # /    /' "$depth_tree/env_cfg/camera/camera_config.yml"
export DUPLEX_DEPTH_TREE="${depth_tree#./}"
sed 's|tree=dojo6;|tree=$DUPLEX_DEPTH_TREE; export PYTHONPATH="$PWD/$tree:$PYTHONPATH";|' baseline.sh > "$launcher"
grep -q 'tree=$DUPLEX_DEPTH_TREE' "$launcher"
bash "$launcher" --scene-check
