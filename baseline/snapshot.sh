set -eu
cd "$(dirname "$0")"
mkdir -p tmp
for path in env/environment/base_env.py env/environment/isaac/isaac_rl_env.py env/environment/isaac/direct_rl_env.py env/robot_manager/robot_manager.py env_cfg/robot/dual_x5.yml env/scene_manager/objects/rigid.py src/eval_client/main.py scripts/eval_policy.sh legacy_view.py; do
 old="dojo/$path"; if [ ! -f "$old" ];then old=/dev/null;fi
 diff -u --label "${old/dojo\//a/}" --label "b/$path" "$old" "dojo6/$path" || test $? = 1
done >tmp/sim6.patch
git -C dojo apply --check ../tmp/sim6.patch
mv tmp/sim6.patch sim6.patch
