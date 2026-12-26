#!/usr/bin/env bash
# Re-evaluate old captures without comparing against a different tracker’s
# inline hints or overwriting the original measurements. No simulator launch.
set -euo pipefail
cd "$(dirname "$0")"
source sim6-env.sh
capture=$(realpath "${1:?Pass a capture directory}")
dest=${2:?Pass a new output directory}
mkdir "$dest"
replay() {
    local src=$1 out=$2
    # Link the recorded inputs only. The evaluator opens truth after prediction.
    ln -s "$src"/*.npz "$src/truth.json" "$out/"
    if [[ -f "$src/commands.json" ]]; then
        ln -s "$src/commands.json" "$out/"
    fi
    "$sim6/bin/python" score_rgbd.py "$out"
}
if [[ -f "$capture/truth.json" ]]; then
    replay "$capture" "$dest"
else
    for i in 1 2 3 4 5; do
        mkdir "$dest/$i"
        replay "$capture/$i" "$dest/$i"
    done
    "$sim6/bin/python" summarize_rgbd.py "$dest" > "$dest/summary.json"
fi
