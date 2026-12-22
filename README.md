# contextstack

Use an open-source LLM's context like a **call stack** instead of an append-only log.

Two backends:

| Backend | Import | Needs |
|---|---|---|
| HF transformers (direct KV-cache crop) | `from contextstack import ContextStack` | `torch`, `transformers` |
| llama.cpp `llama-server` (HTTP, prompt-cache reuse) | `from contextstack.backends import LlamaServerStack` | a running `llama-server`, no torch |

Worked examples, fully local NestJS / TypeScript coding:

| recipe | PC | model | held-out tasks |
|---|---|---|---|
| [recipes/nestjs-8gb](recipes/nestjs-8gb/README.md) | 8 GB GPU + 32 GB RAM | Qwen4-35B-A3B UD-Q4_K_M | 28/28 |
| [recipes/nestjs-6gb](recipes/nestjs-6gb/README.md) | 6 GB GPU + 16 GB RAM (older PCs) | Qwen4-35B-A3B UD-IQ2_XXS | 26/28 |

## HF transformers backend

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

## llama-server backend

```python
from contextstack.backends import LlamaServerStack

cs = LlamaServerStack(system=kb_and_conventions, url="http://127.0.0.1:8080")
answer, note = cs.call("Write the UserService ...", name="job1")   # push -> generate -> summary -> pop(summary)
```

Frames are kept as chat messages and always appended at the end, so `llama-server` reuses its prompt cache for
everything before the newest frame. After `pop`, only the short note stays in context. Optional `compactor`s
(e.g. `contextstack.compact.dts_compactor`) fold old notes into a compact code index when they exceed `note_budget`.

### `call(summarize=...)` differs between the backends

| | HF `ContextStack.call` | `LlamaServerStack.call` |
|---|---|---|
| type of `summarize` | a **Python function** `str -> str` applied to the answer | a **prompt string** sent to the model |
| default | `None`: the whole answer is kept | `SUMMARIZE_DEFAULT`: the model writes a <=200-token note |
| what is popped back | `summarize(answer)` (or the answer) | the model's note (or nothing if `summarize=None`) |
| return value | the answer | `(answer, note)` |

Run the backend tests (no torch, no server needed): `pip install pytest && pytest -q tests/test_llamacpp_backend.py`
