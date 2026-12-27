#!/usr/bin/env bash
# Offline only. Keep upstream RGB configuration intact.
set -euo pipefail
cd "$(dirname "$0")"
unset DUPLEX_SKIP_CLOSE DUPLEX_GRASP DUPLEX_SHOVEL_LIFT DUPLEX_SHOVEL DUPLEX_LIFT DUPLEX_LANDMARK DUPLEX_SOCKET DUPLEX_LIVE DUPLEX_SPATIAL DUPLEX_TIMING_CHECK DUPLEX_MISS DUPLEX_HELDOUT DUPLEX_VARIANTS DUPLEX_VALIDATE DUPLEX_EXTEND
export CHECK_LAYOUTS=1
case "${1:-pickup}" in
  pickup) ;;
  grasp-clock) export DUPLEX_GRASP=1 ;;
  grasp-clock-miss) export DUPLEX_SKIP_CLOSE=1 DUPLEX_GRASP=1 ;;
  grasp-miss) export DUPLEX_SKIP_CLOSE=1 DUPLEX_GRASP=1 CHECK_LAYOUTS=6 ;;
  grasp) export DUPLEX_GRASP=1 CHECK_LAYOUTS=6 ;;
  shovel-lift) export DUPLEX_SHOVEL_LIFT=1 DUPLEX_SHOVEL=1 DUPLEX_LANDMARK=1 DUPLEX_LIFT=1 ;;
  shovel) export DUPLEX_SHOVEL=1 DUPLEX_LANDMARK=1 DUPLEX_LIFT=1 ;;
  extend) export DUPLEX_EXTEND=1 DUPLEX_VALIDATE=1 CHECK_LAYOUTS=2 ;;
  validate) export DUPLEX_VALIDATE=1 CHECK_LAYOUTS=5 ;;
  fresh) export CHECK_LAYOUTS=4 ;;
  heldout) export DUPLEX_HELDOUT=1 CHECK_LAYOUTS=6 ;;
  miss) export DUPLEX_MISS=1 ;;
  *) echo "Expected grasp-clock, grasp-clock-miss, grasp-miss, grasp, shovel-lift, shovel, pickup, validate, extend, fresh, heldout or miss"; exit 2 ;;
esac
export DUPLEX_SIM=6 DUPLEX_RGBD=1 DUPLEX_CAMERA_STRIDE=1
depth_tree=$(mktemp -d ./dojo-depth.XXXXXX)
launcher=$(mktemp ./rgbd-run.XXXXXX)
trap 'rm -f "$launcher"; rm -rf "$depth_tree"' EXIT
tar -C dojo6 --exclude=.git --exclude=eval_result -cf - . | tar -C "$depth_tree" -xf -
if [[ ${DUPLEX_GRASP:-} == 1 ]]; then
    ln -s "$PWD/dojo6/eval_result" "$depth_tree/eval_result"
fi
sed -i 's/^    depth: false/    depth: true/' "$depth_tree/env_cfg/arx_x5.yml"
sed -i 's/^    # /    /' "$depth_tree/env_cfg/camera/camera_config.yml"
if [[ ${1:-} == grasp-clock* ]]; then
    manager="$depth_tree/env/seed_manager/seed_manager.py"
    sed -i 's/^        all_layout_ids = list(range(len(matching_files)))$/        all_layout_ids = [5]/' "$manager"
    grep -Fxq '        all_layout_ids = [5]' "$manager"
elif [[ ${DUPLEX_SHOVEL:-} == 1 ]]; then
    manager="$depth_tree/env/seed_manager/seed_manager.py"
    sed -i 's/^        all_layout_ids = list(range(len(matching_files)))$/        all_layout_ids = [1]/' "$manager"
    grep -Fxq '        all_layout_ids = [1]' "$manager"
fi
if [[ ${1:-} == fresh || ${DUPLEX_VALIDATE:-} == 1 ]]; then
    export DUPLEX_VARIANTS="$PWD/$depth_tree/variants"
    python3 fresh_layouts.py "$DUPLEX_VARIANTS" "$1"
    if [[ ${DUPLEX_VALIDATE:-} == 1 ]]; then
        # Allow observation after 100 mm. Score actual height separately.
        task="$depth_tree/task/RoboDojo/tasks/general_pickup.py"
        sed -i 's/z_threshold=0.1)/z_threshold=0.5)/' "$task"
        grep -q 'z_threshold=0.5)' "$task"
    fi
    sed -i 's/^        layout_dir = Path(ASSETS_PATH, "Eval_Layout".*/        layout_dir = Path(os.environ["DUPLEX_VARIANTS"])/' "$depth_tree/env/seed_manager/seed_manager.py"
    grep -q DUPLEX_VARIANTS "$depth_tree/env/seed_manager/seed_manager.py"
fi
export DUPLEX_DEPTH_TREE="${depth_tree#./}"
sed 's|tree=dojo6;|tree=$DUPLEX_DEPTH_TREE; export PYTHONPATH="$PWD/$tree:$PYTHONPATH";|' baseline.sh > "$launcher"
grep -q 'tree=$DUPLEX_DEPTH_TREE' "$launcher"
bash "$launcher" --scene-check
