# contextstack

Use an open-source LLM's context like a **call stack** instead of an append-only log.

```python
cs = ContextStack(model, encode=tok.encode, decode=tok.decode, eos_token_id=tok.eos_token_id)
cs.append(system_prompt)            # base frame
for task in similar_tasks:
    cs.push(task)                   # remember KV length
    answer = cs.generate(max_new_tokens=512)
    cs.pop(short_result(answer))    # crop KV back, keep only the return value
```

* `push` records the committed KV-cache length; `pop(result)` truncates the cache back to it and
  prefills only `result`. Nothing before the frame is recomputed.
* After `pop`, the model state is exactly that of a fresh prefill on `prefix + result`
  (tested to 1e-4), so discarded work cannot leak into later steps.
* Sliding-window / non-croppable caches fall back to a snapshot taken at `push`.

Run tests: `pip install torch transformers pytest && pytest -q tests`
Benchmark (tiny random model, mechanics only): `python examples/bench_log_vs_stack.py`
