#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Start llama-server for the 6 GB recipe, using the profile written by setup.sh (Linux). UNTESTED on a Linux machine.
#   DIR=~/contextstack-6gb ./start-server.sh       optional: N_CPU_MOE, THREADS, PORT, NO_MTP=1
# Runs ../nestjs-8gb/start-server.sh (same flags) with this profile's model, --n-cpu-moe and thread count.
# Tuning N_CPU_MOE: see the comment at the top of start-server.ps1 (raise by 1 if VRAM is full; without MTP use 2 less).
set -euo pipefail
DIR="${DIR:-$HOME/contextstack-6gb}"
PF="$DIR/profile.json"
[ -f "$PF" ] || { echo "$PF not found: run setup.sh first" >&2; exit 1; }
get() { python3 -c "import json,sys; print(json.load(open(sys.argv[1]))[sys.argv[2]])" "$PF" "$1"; }
default=$(get n_cpu_moe); [ -n "${NO_MTP:-}" ] && default=$((default - 2))
export MODEL="$(get model)" LLAMA_SERVER="$(get server)"
export N_CPU_MOE="${N_CPU_MOE:-$default}" THREADS="${THREADS:-$(get threads)}"
exec "$(dirname "$0")/../nestjs-8gb/start-server.sh"
