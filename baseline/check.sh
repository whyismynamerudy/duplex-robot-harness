set -ex
export UV_NO_CACHE=1 MUJOCO_GL=egl TMPDIR="$PWD/tmp"
mkdir -p tmp
./uv venv --python /usr/bin/python3.12 env
./uv pip install --python env/bin/python -e './rua[live]' pytest
env/bin/python -m pytest -q rua/tests/test_direct.py rua/tests/test_policy.py
env/bin/rua local --name original-local --seed 23 --order red,blue
