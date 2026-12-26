root="$PWD"
base="${DUPLEX_SIM_ROOT:?Set DUPLEX_SIM_ROOT to the directory containing env and lab}"
sim6="$base/env"
export PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1
export XDG_CACHE_HOME="$root/cache" XDG_CONFIG_HOME="$root/config" XDG_DATA_HOME="$root/data" TMPDIR="$root/tmp"
export PYTHONPATH="$root/rua:$root/sky:$root/dojo6:$root/dojo6/XPolicyLab:$root/sim6-packages"
for pkg in "$base"/lab/source/*;do export PYTHONPATH="$PYTHONPATH:$pkg";done
export PATH="$sim6/bin:$root/bin:$PATH"
