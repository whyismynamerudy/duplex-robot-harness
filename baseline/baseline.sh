#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
source activate.sh
if [[ -f .local/sim-env.sh ]]; then source .local/sim-env.sh; fi
if [[ ${1:-} != --preflight && ${OMNI_KIT_ACCEPT_EULA:-} != YES ]]; then
  echo "Review and accept the NVIDIA Omniverse terms before launching Kit."
  exit 2
fi
export EVAL_ENV_TYPE=sim EVAL_NUM=${LIVE_LAYOUTS:-1} ROBODOJO_MAX_BASH_RETRIES=1
case "${DUPLEX_SIM:-6}" in
  6) source sim6-env.sh; tree=dojo6; interpreter="$sim6/bin/python"; version=6.0. ;;
  5.1) tree=dojo; interpreter="$PWD/sim/bin/python"; version=5.1.; export PYTHONPATH="$PWD/dojo:$PWD/dojo/XPolicyLab:$PYTHONPATH" ;;
  *) echo "Unsupported simulator selection"; exit 2 ;;
esac
export ROBODOJO_RUN_ID="baseline_$(date -u +%Y%m%dT%H%M%SZ)_$$"
missing=0
for item in "$tree/Assets/Robots/x5" "$tree/Assets/Object/RoboDojo" "$interpreter";do
 if [[ ! -e "$item" ]];then echo "Missing $item";missing=1;fi
done
for i in {0..5}; do
 cmp -s "layouts/$i.json" "$tree/Assets/Eval_Layout/RoboDojo/arx_x5/0/general_pickup_$i.json" || { echo "Missing or different layout $i";missing=1; }
done
[[ $missing == 0 ]] || exit 2
 "$interpreter" -c 'import sys; from importlib.metadata import version; print("Isaac Sim",version("isaacsim")); assert version("isaacsim").startswith(sys.argv[1]); from XPolicyLab.policy.RUARepro.deploy import PROFILE; print(PROFILE.cameras)' "$version"
if [[ "${1:-}" == --preflight ]];then exit 0;fi
if [[ "${1:-}" == --scene-check ]];then export EVAL_NUM=${CHECK_LAYOUTS:-1} DUPLEX_SCENE_CHECK=1; unset DUPLEX_LIVE; else
[[ "${DUPLEX_LIVE:-}" == 1 ]] || { echo "Skydive access not enabled";exit 3; }
fi
port=$(bash dojo/XPolicyLab/utils/get_free_port.sh)
env/bin/python -u dojo/XPolicyLab/setup_policy_server.py --config_path adapter/deploy.yml --overrides port="$port" host=127.0.0.1 bench_name=RoboDojo task_name=general_pickup ckpt_name=baseline env_cfg_type=arx_x5 seed=0 policy_name=RUARepro action_type=joint gpu_id=0 &
pid=$!
trap 'kill "$pid" 2>/dev/null || true' EXIT
bash dojo/XPolicyLab/utils/wait_for_policy_server.sh 127.0.0.1 "$port" "$pid" 'Repro' 30
export PATH="$(dirname "$interpreter"):$PATH"
bash "$tree/scripts/eval_policy.sh" --root_dir "$PWD/$tree" --task_name general_pickup --env_cfg_type arx_x5 --device_id 0 --policy_name RUARepro --port "$port" --host 127.0.0.1 --protocol ws --seed 0 --eval_batch false --additional_info "${DUPLEX_SCENE_CHECK:+scene_}baseline"
