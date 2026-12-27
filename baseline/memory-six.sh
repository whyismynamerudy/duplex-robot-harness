#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
: "${DUPLEX_SOCKET:?Requires Mac bridge}"
start=${DUPLEX_START_LAYOUT:-0}
[[ $start =~ ^[0-5]$ ]]
offline=0
if [[ ${DUPLEX_GRASP_ACTION:-0} == 1 && ${DUPLEX_LIVE:-} == 0 ]]; then
    offline=1
    unset DUPLEX_LIVE
else
    [[ ${DUPLEX_LIVE:-} == 1 ]]
fi
[[ ${LIVE_LAYOUTS:-} == "$((6-start))" || ( $start == 0 && ${LIVE_LAYOUTS:-} == 1 ) ]]
unset DUPLEX_RGBD DUPLEX_SPATIAL DUPLEX_TIMING_CHECK DUPLEX_SCENE_CHECK
export DUPLEX_LANDMARK=1 DUPLEX_SIM=6 DUPLEX_CAMERA_STRIDE=1
tree=$(mktemp -d ./dojo-depth.XXXXXX)
launcher=$(mktemp ./rgbd-run.XXXXXX)
trap 'rm -f "$launcher"; rm -rf "$tree"' EXIT
tar -C dojo6 --exclude=.git --exclude=eval_result -cf - . | tar -C "$tree" -xf -
# One-shot recovery probe uses the original shovel layout, without renumbering it.
if [[ ${DUPLEX_GRASP_ACTION:-0} == 1 && $LIVE_LAYOUTS == 1 ]]; then
    [[ $start == 0 && $LIVE_LAYOUTS == 1 ]]
    manager="$tree/env/seed_manager/seed_manager.py"
    sed -i 's/^        all_layout_ids = list(range(len(matching_files)))$/        all_layout_ids = [3]/' "$manager"
    grep -Fxq '        all_layout_ids = [3]' "$manager"
elif [[ $start != 0 ]]; then
    manager="$tree/env/seed_manager/seed_manager.py"
    sed -i "s/^        all_layout_ids = list(range(len(matching_files)))$/        all_layout_ids = list(range($start, 6))/" "$manager"
    grep -Fxq "        all_layout_ids = list(range($start, 6))" "$manager"
elif [[ $LIVE_LAYOUTS == 1 ]]; then
    manager="$tree/env/seed_manager/seed_manager.py"
    sed -i 's/^        all_layout_ids = list(range(len(matching_files)))$/        all_layout_ids = [1]/' "$manager"
    grep -Fxq '        all_layout_ids = [1]' "$manager"
fi
ln -s "$PWD/dojo6/eval_result" "$tree/eval_result"
sed -i 's/^    depth: false/    depth: true/' "$tree/env_cfg/arx_x5.yml"
sed -i 's/^    # /    /' "$tree/env_cfg/camera/camera_config.yml"
export DUPLEX_DEPTH_TREE="${tree#./}"
sed 's|tree=dojo6;|tree=$DUPLEX_DEPTH_TREE; export PYTHONPATH="$PWD/$tree:$PYTHONPATH";|' baseline.sh > "$launcher"
grep -q 'tree=$DUPLEX_DEPTH_TREE' "$launcher"
if [[ $offline == 1 ]]; then
    CHECK_LAYOUTS=1 bash "$launcher" --scene-check
else
    bash "$launcher"
fi
