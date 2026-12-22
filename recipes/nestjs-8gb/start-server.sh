#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Start llama-server with the recommended settings for an 8 GB GPU + 32 GB RAM (Qwen4-35B-A3B UD-Q4_K_M).
#   MODEL=/models/Qwen4-35B-A3B-UD-Q4_K_M-00001-of-00002.gguf ./start-server.sh
# Optional: N_CPU_MOE (default 35), CTX (32768), PORT (8080), LLAMA_SERVER (llama-server), THREADS (llama.cpp default), NO_MTP=1.
set -euo pipefail
: "${MODEL:?set MODEL to the first .gguf shard}"
N_CPU_MOE="${N_CPU_MOE:-35}"
CTX="${CTX:-32768}"
PORT="${PORT:-8080}"
LLAMA_SERVER="${LLAMA_SERVER:-llama-server}"
args=(
  -m "$MODEL"
  -ngl 99                     # all layers on the GPU ...
  --n-cpu-moe "$N_CPU_MOE"    # ... except the routed-expert weights of the first N layers, which stay in RAM
  -c "$CTX"                   # 32k: KB (~16k) + notes (<=8k) + job frame
  -fa on
  -ctk q8_0 -ctv q8_0         # half-size KV cache
  -np 1                       # one slot = one prompt cache; the context stack relies on it
  --jinja
  --host 127.0.0.1 --port "$PORT"
)
[ -n "${THREADS:-}" ] && args+=(-t "$THREADS")
[ -z "${NO_MTP:-}" ] && args+=(--spec-type draft-mtp)   # built-in MTP drafter: +40% generation speed
echo "$LLAMA_SERVER ${args[*]}"
exec "$LLAMA_SERVER" "${args[@]}"
