"""Log vs stack on N similar tasks with a tiny random model (mechanics only, no quality).

Each task = prompt (32 tok) + working tokens (W tok) + result (8 tok).
Log: everything is appended.  Stack: push(prompt) -> work -> pop(result).
We report context length after each task and time to process the task.
"""
import sys, time, torch
from transformers import LlamaConfig, LlamaForCausalLM
sys.path.insert(0, __file__.rsplit("/examples", 1)[0])
from contextstack import ContextStack

torch.manual_seed(0)
cfg = LlamaConfig(vocab_size=1000, hidden_size=256, intermediate_size=512, num_hidden_layers=4,
                  num_attention_heads=8, num_key_value_heads=4, max_position_embeddings=8192)
model = LlamaForCausalLM(cfg).eval()
r = lambda n: torch.randint(0, 1000, (n,)).tolist()
N, W, BASE = 20, 256, 128

log, stk = ContextStack(model), ContextStack(model)
base = r(BASE); log.append_ids(base); stk.append_ids(base)
print(f"{'task':>4} {'log_len':>8} {'stack_len':>9} {'log_ms':>7} {'stack_ms':>8}")
for i in range(1, N + 1):
    p, w, res = r(32), r(W), r(8)
    t = time.perf_counter(); log.append_ids(p); [log.append_ids([x]) for x in w[:16]]; log.append_ids(w[16:] + res); tl = time.perf_counter() - t
    t = time.perf_counter(); stk.push(p); [stk.append_ids([x]) for x in w[:16]]; stk.append_ids(w[16:]); stk.pop(res); ts = time.perf_counter() - t
    if i in (1, 5, 10, 15, 20):
        print(f"{i:>4} {len(log):>8} {len(stk):>9} {tl*1000:>7.1f} {ts*1000:>8.1f}")
print("peak stack len:", stk.stats.max_len, " log len:", len(log))
