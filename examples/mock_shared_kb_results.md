## Part 1: measured (KB=4096 tok, 10 jobs, job=256+256 tok, result=32 tok)

| strategy | tokens prefilled | peak context | wall time (s) |
|---|---|---|---|
| fresh session per job | 46,080 | 4,608 | 4.26 |
| one long session (log) | 9,536 | 9,536 | 1.72 |
| KB KV snapshot, new session per job | 9,216 | 4,608 | 1.17 |
| one session, push/pop per job (stack) | 9,536 | 4,896 | 1.10 |

## Part 2: API cost model (Opus 5.5 prices, KB=150,000 tok, 50 jobs x 20 turns)

| strategy | total $ | $ per job |
|---|---|---|
| new session, no caching | 692.00 | 13.84 |
| new session, byte-identical prefix, cache warm (jobs <5 min apart) | 51.95 | 1.04 |
| new session, cache expired between jobs (5-min TTL) | 87.23 | 1.74 |
| new session, 1-hour TTL | 52.40 | 1.05 |
| one long session (log), cached | 248.05 | 4.96 |
| small core KB (15k) + on-demand retrieval (20k/job) | 33.10 | 0.66 |

With a warm cache, re-reading the 150,000-token prefix on each of the 20 turns is $0.60 of the $1.02 per job.

## KV snapshot size for the KB on open models (bf16)

| model (layers, kv heads, head dim) | KB per token | 150k-token KB |
|---|---|---|
| Llama-3.1-8B (32, 8, 128) | 128 KiB | 18.3 GiB |
| Qwen3-32B (64, 8, 128) | 256 KiB | 36.6 GiB |
| Llama-3.3-70B (80, 8, 128) | 320 KiB | 45.8 GiB |
