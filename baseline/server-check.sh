set -euo pipefail
source activate.sh
export PYTHONPATH="$PWD/dojo:$PWD/dojo/XPolicyLab:$PYTHONPATH"
port=$(bash dojo/XPolicyLab/utils/get_free_port.sh)
python -u dojo/XPolicyLab/setup_policy_server.py --config_path adapter/deploy.yml --overrides port="$port" host=127.0.0.1 bench_name=RoboDojo task_name=general_pickup ckpt_name=baseline env_cfg_type=arx_x5 seed=0 policy_name=RUARepro action_type=joint gpu_id=0 &
pid=$!
trap 'kill "$pid" 2>/dev/null || true' EXIT
bash dojo/XPolicyLab/utils/wait_for_policy_server.sh 127.0.0.1 "$port" "$pid" 'Repro' 18
python -c 'from XPolicyLab.policy.RUARepro.deploy import PROFILE; print(PROFILE.cameras)'
