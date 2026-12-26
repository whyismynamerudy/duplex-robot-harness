set -eux
export PYTHONPATH="$PWD/rua" MUJOCO_GL=egl
env/bin/python -m pytest -q rua/tests/test_direct.py rua/tests/test_policy.py
env/bin/rua local --name original-local --seed 23 --order red,blue
