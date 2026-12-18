"""Mock test: repeated jobs over a large shared KB + skillset.

Part 1 (measured, tiny random model): how much prefill each strategy pays.
Part 2 (cost model): what the same pattern costs on a hosted API with prompt caching,
         and how big a KV snapshot of the KB is on common open models.
"""
import os, sys, time, tempfile, torch
from transformers import LlamaConfig, LlamaForCausalLM
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from contextstack import ContextStack

# ---------------------------------------------------------------- part 1
torch.manual_seed(0)
cfg = LlamaConfig(vocab_size=1000, hidden_size=256, intermediate_size=512, num_hidden_layers=4,
                  num_attention_heads=8, num_key_value_heads=4, max_position_embeddings=16384)
model = LlamaForCausalLM(cfg).eval()
r = lambda n: torch.randint(0, 1000, (n,)).tolist()
KB, N, JOB_IN, WORK, RESULT = 4096, 10, 256, 256, 32
kb = r(KB)
jobs = [(r(JOB_IN), r(WORK), r(RESULT)) for _ in range(N)]

def run(name, fn):
    t = time.perf_counter(); prefill, peak = fn(); dt = time.perf_counter() - t
    return name, prefill, peak, dt

def fresh():                     # new session per job, KB re-read every time
    tot = peak = 0
    for j, w, _ in jobs:
        s = ContextStack(model); s.append_ids(kb); s.append_ids(j); s.append_ids(w)
        tot += s.stats.prefill_tokens; peak = max(peak, len(s))
    return tot, peak

def log():                       # one long session, everything appended
    s = ContextStack(model); s.append_ids(kb)
    for j, w, res in jobs:
        s.append_ids(j); s.append_ids(w); s.append_ids(res)
    return s.stats.prefill_tokens, len(s)

def snapshot():                  # KB prefilled once, saved; every job = new session loaded from disk
    base = ContextStack(model); base.append_ids(kb)
    path = os.path.join(tempfile.mkdtemp(), "kb.pt"); base.save(path)
    tot, peak = base.stats.prefill_tokens, 0
    for j, w, _ in jobs:
        s = ContextStack.load(model, path); s.append_ids(j); s.append_ids(w)
        tot += s.stats.prefill_tokens; peak = max(peak, len(s))
    return tot, peak

def stack():                     # one session, push/pop per job, keep a short changelog
    s = ContextStack(model); s.append_ids(kb)
    for j, w, res in jobs:
        s.push(j); s.append_ids(w); s.pop(res)
    return s.stats.prefill_tokens, s.stats.max_len

print(f"## Part 1: measured (KB={KB} tok, {N} jobs, job={JOB_IN}+{WORK} tok, result={RESULT} tok)\n")
print("| strategy | tokens prefilled | peak context | wall time (s) |\n|---|---|---|---|")
for name, p, peak, dt in [run("fresh session per job", fresh), run("one long session (log)", log),
                          run("KB KV snapshot, new session per job", snapshot),
                          run("one session, push/pop per job (stack)", stack)]:
    print(f"| {name} | {p:,} | {peak:,} | {dt:.2f} |")

# ---------------------------------------------------------------- part 2
# Claude Opus 5.5 list prices, $/MTok (from the bundled claude-api skill, cached 2026-11-03)
IN, OUT, READ, W5, W1H = 4.00, 20.00, 0.20, 5.00, 8.00
K = 150_000          # shared KB + skills + system prompt
T = 20               # agent turns per job
A, O = 1_500, 500    # per-turn new input (tool results) / output
JOBS = 50
M = 1e6

def job_cost(prefix_cost, k=K):
    """Cost of one job's T turns given the price paid for the shared prefix on turn 1.
    Within a job, the growing conversation is cached turn to turn (5-minute TTL)."""
    c = prefix_cost
    for t in range(T):
        conv = t * (A + O)
        c += (conv * READ + A * W5) / M if t else A * IN / M   # earlier turns read, new input written
        if t: c += k * READ / M                                  # prefix re-read every later turn
        c += O * OUT / M
    return c

no_cache = sum(sum((K + t * (A + O) + A) * IN / M + O * OUT / M for t in range(T)) for _ in range(JOBS))
warm = K * W5 / M + job_cost(0) + (JOBS - 1) * (job_cost(K * READ / M))
cold_5m = JOBS * job_cost(K * W5 / M)
cold_1h = K * W1H / M + job_cost(0) + (JOBS - 1) * job_cost(K * READ / M)
K_SMALL = 15_000     # index + core rules always loaded; the rest fetched on demand (~20k per job)
# retrieved 20k is written to cache on turn 1 and re-read on later turns like the rest of the job
lazy = K_SMALL * W5 / M + JOBS * (job_cost(K_SMALL * READ / M, K_SMALL + 20_000) + 20_000 * W5 / M)
# single long log-session: conversation never resets (compaction ignored)
log_cost, conv = K * W5 / M, 0
for _ in range(JOBS):
    for t in range(T):
        log_cost += ((K + conv) * READ + A * W5 + O * OUT) / M; conv += A + O
print(f"\n## Part 2: API cost model (Opus 5.5 prices, KB={K:,} tok, {JOBS} jobs x {T} turns)\n")
print("| strategy | total $ | $ per job |\n|---|---|---|")
for name, c in [("new session, no caching", no_cache),
                ("new session, byte-identical prefix, cache warm (jobs <5 min apart)", warm),
                ("new session, cache expired between jobs (5-min TTL)", cold_5m),
                ("new session, 1-hour TTL", cold_1h),
                ("one long session (log), cached", log_cost),
                ("small core KB (15k) + on-demand retrieval (20k/job)", lazy)]:
    print(f"| {name} | {c:,.2f} | {c/JOBS:,.2f} |")
kb_share = (T - 1) * K * READ / M + K * READ / M
print(f"\nWith a warm cache, re-reading the {K:,}-token prefix on each of the {T} turns is ${kb_share:.2f} of the ${job_cost(K * READ / M):.2f} per job.")

print("\n## KV snapshot size for the KB on open models (bf16)\n")
print("| model (layers, kv heads, head dim) | KB per token | 150k-token KB |\n|---|---|---|")
for name, L, H, D in [("Llama-3.1-8B (32, 8, 128)", 32, 8, 128), ("Qwen3-32B (64, 8, 128)", 64, 8, 128),
                      ("Llama-3.3-70B (80, 8, 128)", 80, 8, 128)]:
    b = 2 * L * H * D * 2
    print(f"| {name} | {b/1024:.0f} KiB | {b*K/2**30:.1f} GiB |")
