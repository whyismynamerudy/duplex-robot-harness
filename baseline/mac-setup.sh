#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
[[ $(uname -sm) == "Darwin arm64" ]]
mkdir -p .mac/rua
cd .mac
host=${DUPLEX_HOST:-}
if [[ -z $host && -f ../.local/ssh-host ]]; then host=$(cat ../.local/ssh-host); fi
[[ -n $host && $host != -* ]] || { echo "Set DUPLEX_HOST"; exit 1; }
ssh "$host" 'cd ~/projects/duplex-robot-harness/rua && git archive 31199fc2e7154d96ed7731cc0c96e826104120c1 rua service examples/direct.json LICENSE NOTICE' | tar xf - -C rua
patch -d rua -p1 < ../rua-recovery.patch
export UV_CACHE_DIR=$PWD/uv-cache
uv venv --allow-existing --python python3 .venv
uv pip install numpy pillow
if [[ ! -x go/bin/go ]]; then
  curl -fsSL https://go.dev/dl/go1.27.5.darwin-arm64.tar.gz -o go.tgz
  echo 'fc3e42ad253316ca380b8c79650e5949a2070035240bcba14020400eef19d2b0  go.tgz' | shasum -a 256 -c -
  tar xzf go.tgz
fi
export GOPATH=$PWD/gopath GOCACHE=$PWD/gocache GOENV=off GOTELEMETRY=off
(cd rua/service && ../../go/bin/go build -mod=readonly -o ../../ruad .)
sed -i '' 's/"windows" if sys.platform == "win32" else "linux"/"macos" if sys.platform == "darwin" else "windows" if sys.platform == "win32" else "linux"/' rua/rua/signaling.py
grep -q '"macos" if sys.platform == "darwin"' rua/rua/signaling.py
