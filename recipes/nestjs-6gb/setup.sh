#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# One-time setup for the 6 GB recipe on Linux (NVIDIA GPU). Same steps as setup.ps1. UNTESTED: written for parity,
# not yet run on a Linux machine. Needs curl, python3, sha256sum, tar, nvidia-smi.
#   DIR=~/contextstack-6gb ./setup.sh        FORCE=1 skips the hardware checks
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
DIR="${DIR:-$HOME/contextstack-6gb}"
j() { python3 -c "import json,sys; d=json.load(open('$HERE/models.json')); print(eval(sys.argv[1]))" "$1"; }
vram=$(nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits 2>/dev/null | head -1 || echo 0)
ram=$(awk '/MemTotal/ {print int($2/1024)}' /proc/meminfo)
cores=$(lscpu -p=Core,Socket 2>/dev/null | grep -v '^#' | sort -u | wc -l); [ "$cores" -gt 0 ] || cores=$(nproc)
echo "VRAM: ${vram} MiB  RAM: ${ram} MiB  physical cores: $cores"
if [ -z "${FORCE:-}" ]; then
  [ "${vram:-0}" -ge 5900 ] || { echo "less than 6 GB VRAM (FORCE=1 to continue)" >&2; exit 1; }
  [ "$ram" -ge 15000 ] || { echo "less than 16 GB RAM (FORCE=1 to continue)" >&2; exit 1; }
fi
mkdir -p "$DIR/models" "$DIR/llama.cpp" "$DIR/downloads"
fetch() {  # url sha256 out
  if [ -f "$3" ] && echo "$2  $3" | sha256sum -c --quiet - 2>/dev/null; then echo "ok (already downloaded) $3"; return; fi
  echo "downloading $1"
  for _ in 1 2 3 4 5; do curl -L --fail --retry 5 -C - -o "$3" "$1" && break; done   # resumes after a dropped connection
  echo "$2  $3" | sha256sum -c --quiet - || { rm -f "$3"; echo "sha256 mismatch for $3 (deleted, re-run)" >&2; exit 1; }
}
n=$(j 'len(d["llama_cpp"]["linux"])')
for i in $(seq 0 $((n - 1))); do
  url=$(j "d['llama_cpp']['linux'][$i]['url']"); out="$DIR/downloads/$(basename "$url")"
  fetch "$url" "$(j "d['llama_cpp']['linux'][$i]['sha256']")" "$out"; tar -xzf "$out" -C "$DIR/llama.cpp"
done
repo=$(j 'd["model"]["repo"]')
for i in 0 1; do
  p=$(j "d['model']['files'][$i]['path']")
  fetch "https://huggingface.co/$repo/resolve/main/$p" "$(j "d['model']['files'][$i]['sha256']")" "$DIR/models/$(basename "$p")"
done
server=$(find "$DIR/llama.cpp" -name llama-server -type f | head -1)
model="$DIR/models/$(basename "$(j "d['model']['files'][0]['path']")")"
python3 - "$DIR" "$model" "$server" "$cores" "$HERE/models.json" <<'PY'
import json, sys
d, model, server, cores, m = sys.argv[1:]
json.dump(dict(model=model, server=server, n_cpu_moe=json.load(open(m))["server"]["n_cpu_moe"], threads=int(cores)),
          open(f"{d}/profile.json", "w"), indent=2)
PY
echo "Done. Start the server with: DIR=$DIR ./start-server.sh"
