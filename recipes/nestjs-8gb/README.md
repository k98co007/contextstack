# A local NestJS coding agent on 8 GB VRAM

[한국어](README.ko.md)

A best-practice recipe for running a backend (NestJS / TypeORM / PostgreSQL / Redis / OpenSearch / Liquibase) coding agent
fully locally on a consumer PC, with **official llama.cpp** and an **unmodified open-weight model**, using the context stack
from this repository to keep long sessions fast and consistent.

Measured on one machine: RTX-class GPU with **8 GB VRAM**, **32 GB RAM**, NVMe SSD, Windows 10.

| What you get | Number |
|---|---|
| Generation speed (real coding tasks, model-card sampling) | **~45 tok/s** (50 tok/s greedy) |
| 12 backend tasks, thinking off + compile/validate loop | 11 PASS / 1 PARTIAL / 0 FAIL |
| 61-job session that reuses its own earlier code | 35/36 dependent jobs compile, context stays at 20–25k of 32k |

## 1. Hardware and model

- GPU with 8 GB VRAM, 32 GB RAM, ~35 GB free on a fast SSD (the model is memory-mapped; an external/USB disk makes it slow).
- Model: **Qwen4-35B-A3B**, Unsloth dynamic quant **UD-Q4_K_M**, from
  [huggingface.co/unsloth/Qwen4-35B-A3B-GGUF](https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF)
  (licence: Apache-2.0, see the model card). Download **both** shards (`-00001-of-00002` and `-00002-of-00002`).
  The weights are used **as published**; nothing in this recipe modifies them.
- Why this model: a mixture-of-experts with ~3B active parameters per token, so most of the 35B can live in RAM while the
  GPU does the per-token work, and it knows current library APIs (ioredis, Liquibase, TypeORM 0.3, NestJS 11) well enough
  to pass without long prompts.
- Engine: an official [llama.cpp release](https://github.com/ggml-org/llama.cpp/releases) build with CUDA (no patches).

## 2. Server command

```powershell
.\start-server.ps1 -Model D:\models\Qwen4-35B-A3B-UD-Q4_K_M-00001-of-00002.gguf -Server .\llama.cpp\llama-server.exe
```
```bash
MODEL=/models/Qwen4-35B-A3B-UD-Q4_K_M-00001-of-00002.gguf LLAMA_SERVER=./llama-server ./start-server.sh
```

which runs

```
llama-server -m <model> -ngl 99 --n-cpu-moe 35 -c 32768 -fa on -ctk q8_0 -ctv q8_0 -np 1 --jinja --spec-type draft-mtp
```

| Flag | Why |
|---|---|
| `--spec-type draft-mtp` | Uses the model's built-in multi-token-prediction head as a drafter. Every drafted token is verified by the main model, so output quality is unchanged. **+42% generation speed** on real tasks (31.5 → 44.7 tok/s), 68% draft acceptance. The single biggest win. |
| `-ngl 99 --n-cpu-moe N` | Put every layer on the GPU, but keep the routed-expert weights of the first *N* layers in RAM. Attention, shared experts and KV cache stay on the GPU. |
| `-c 32768` | Room for a ~16k-token knowledge base, ~8k of notes and the current job. |
| `-ctk q8_0 -ctv q8_0`, `-fa on` | Half-size KV cache; needed to fit 32k with the experts above. |
| `-np 1` | One slot = one prompt cache. The context stack relies on the server keeping the previous prompt's KV cache. |
| `--jinja` | The model's own chat template, which has the thinking on/off switch. |

### Choosing `--n-cpu-moe`

Each expert layer of this model is ~560 MB. Lower *N* = more experts on the GPU = faster, until VRAM overflows into shared
memory (then speed collapses, e.g. to 14 tok/s). GPU memory used at load (includes ~0.8 GB taken by the desktop):

| `--n-cpu-moe` | 99 (all experts in RAM) | 36 | 35 | 34 | 33 | ≤32 |
|---|---|---|---|---|---|---|
| without MTP | 3.9 GB | 6.0 GB | – | 7.1 GB | 7.7 GB | at the 8 GB ceiling, spills |
| with MTP (recommended) | – | – | **7.86 GB peak under load** | – | – | – |

Rule: start at 36, lower by one while the **peak under load** (watch `nvidia-smi` during a long answer) stays ≥0.3 GB below
the card's capacity. Other apps holding VRAM (browsers, IDEs) move the right value up by one.

## 3. Agent loop

[`agent_loop.py`](agent_loop.py) is a complete, small agent. The rules it follows, each backed by measurements:

1. **Thinking off.** `chat_template_kwargs: {enable_thinking: false}` with the model-card sampling (temperature 0.7, top_p 0.8,
   top_k 20, presence_penalty 1.5). Thinking on was 2.7× slower and scored lower (two answers ran out of tokens while
   thinking); it did not prevent API-detail mistakes.
2. **Compile / validate, then repair (≤3 rounds).** [`checkers/`](checkers) runs strict `tsc` against the real typings of
   NestJS 11, TypeORM, ioredis, class-validator; a Liquibase changelog structure check (YAML and XML); and an OpenSearch
   request-shape check (JSON, mapping types, query clauses). Errors go back to the model verbatim. On 12 tasks this turned
   7/5/0 into 11/1/0 (PASS/PARTIAL/FAIL) and needed 2 repair rounds in total. Checks must be objective (compiler,
   parser, schema): they never reveal what a reviewer would look for.
3. **Short, exact doc notes beat long reasoning.** 300–500 tokens of accurate reference notes (exact call shapes, which side
   is "ours") fixed every knowledge error in a single shot. Put them in the knowledge base ([`kb/notes/`](kb/notes)).
4. **Still review semantics.** No checker catches a missing foreign-key index or an optional `should` clause.

## 4. Context-stack rules

The context is one chat, rendered in a fixed order:

```
[ knowledge base: conventions + notes + doc pages ]   never edited -> always served from the prompt cache
[ index of earlier jobs (compacted) ]                 rewritten only when notes overflow
[ recent notes, one per finished job ]                appended
[ job frame: prompt, answer ]                         push / pop at the end
[ repair sub-frame: errors ]                          pushed and popped per repair
```

1. **Knowledge base first, never edited.** llama-server reuses the longest common prefix of the previous prompt; any edit
   in the middle forces a re-read of everything after it. The ~16k-token KB is read once (~1.5 min) and then costs nothing.
   Build it with [`kb/build_kb.py`](kb/build_kb.py), which downloads the official doc pages.
2. **Push a frame per job, pop only from the end.** Failed attempts live in a repair sub-frame that is popped, so later jobs
   never see wrong code.
3. **Pop a job into a ≤200-token note** with exact relative file paths, exported names, exact signatures and
   entity/column names. Those facts are what later jobs need; explanations are not. Budget ≥300 tokens for the note call.
4. **Compact before the window fills.** Notes grow ~250–290 tokens per job and meet a 32k window after ~60 jobs. When notes
   exceed 5.5k tokens, fold all but the last 5 into an index. Prefer the **code index**
   ([`contextstack/compact/dts_index.py`](../../contextstack/compact/dts_index.py)): the file tree with exact paths plus the
   TypeScript declarations emitted from the files the model actually wrote. It needs no model call (10–20 s), cannot
   misremember a signature, and keeps full declarations only for recently used modules (names only for the rest), so it
   stays bounded.
5. **Measure the cache.** Every call records evaluated vs cached prompt tokens (`stack.stats`). A healthy session is
   ≥95% cached; a drop means something edited the prefix.

```python
from contextstack.backends.llamacpp import LlamaServerStack
from contextstack.compact.dts_index import CodeIndex, dts_compactor

index = CodeIndex(full=8, ts_dir="recipes/nestjs-8gb/checkers")
stack = LlamaServerStack(open("kb/kb.txt").read(), "http://127.0.0.1:8080", compactor=dts_compactor(index))
answer, note = stack.call("Write users.service.ts ...", name="users", check=my_checker)
index.register("users", answer, intent=note)
print(stack.totals())    # calls, evaluated / cached tokens, cache hit, gen tok/s, compactions
```

## 5. Results

All numbers: the server command above, thinking off, model-card sampling, one machine (8 GB VRAM / 32 GB RAM).
Reproduce with [`bench/`](bench).

### Speed

| | without MTP | with `--spec-type draft-mtp` |
|---|---|---|
| 12 real tasks, generation (weighted) | 31.5 tok/s | **44.7 tok/s** |
| short greedy answers | 31.5 tok/s | 50.2 tok/s |
| 4k-token prompt: processing / generation | 225 / 29.8 tok/s | 216 / 41.2 tok/s |
| 16k-token prompt: processing / generation | 292 / 30.2 tok/s | 289 / 43.3 tok/s |
| VRAM peak | 6.96 GB | 7.86 GB |

### Quality: 12 backend tasks

TypeScript generics, NestJS module with validation, TypeORM entities, PostgreSQL keyset pagination, Redis cache with a lock,
Dockerfile, Liquibase, OpenSearch, Spring transfer, git rebase, saga/outbox, Korean error messages.

| | PASS / PARTIAL / FAIL | wall time |
|---|---|---|
| thinking on | 8 / 2 / 2 | 32.5 min |
| thinking off | 7 / 5 / 0 | 12.1 min |
| **thinking off + checker loop** | **11 / 1 / 0** | 12.1 min |

Measured before MTP was enabled (`--n-cpu-moe 33`); with MTP the checked tasks still all pass, at 42% higher speed.

### Sessions: growing chat vs fresh chats vs context stack

Each job runs the checker loop. *Dependent* jobs must import and call code the model wrote earlier in the session; they are
graded by compiling them together with the model's own earlier files.

**24 jobs (9 dependent, 3–22 jobs back), average of 2 runs**

| | growing chat (truncate oldest) | fresh chat per job | **context stack** |
|---|---|---|---|
| wall time | 22.2 min | 11.2 min | 15.9 min |
| prompt tokens evaluated | 156k | 21k | 41k |
| peak context | 30–31k | 19k | 23k |
| generation | 32 tok/s | 46 tok/s | 44 tok/s |
| dependent jobs correct | 17/18 | 11/18 | **18/18** |

The growing chat slows down as it fills (≈50 → ≈20 tok/s at 25–30k) and every truncation re-reads the prompt. Fresh chats are
fast but guess names and paths.

**61 jobs (36 dependent, up to 58 jobs back)**

| | wall time | context at job 61 | compaction cost | normal jobs | dependent jobs |
|---|---|---|---|---|---|
| fresh chat per job | 30.8 min | – | – | 19/19 | 15/36 |
| context stack, no compaction | 31.5 min | 30.8k (window nearly full) | – | 18/19 | 34/36 |
| context stack + model-written index (2 runs) | 34.6–39.0 min | 19.6–22.9k | 57–92 s each | 19/19 | 35/36, 34/36 |
| **context stack + code index** (2 runs) | **32.6–35.0 min** | 24.0–24.5k | **10–21 s each** | 19/19 | **35/36, 35/36** |

Without memory, the fresh-chat agent was no faster: guessed method names (`findAll`, `getActive`, ...) cost repair rounds,
and 58% of dependent jobs still failed. The few failures left with the stack were import paths of files written 40+ jobs
earlier; the code index in this repository now carries the exact file tree for that reason (added after these runs, not yet
re-measured).

## 6. Files

| Path | What |
|---|---|
| `start-server.ps1`, `start-server.sh` | the server command above |
| `agent_loop.py` | minimal agent: stack + checker loop + code-index compaction |
| `checkers/` | `check.js` (tsc, Liquibase YAML, OpenSearch JSON), `check.py` (Python entry, Liquibase XML); `npm install` once |
| `kb/` | `build_kb.py` downloads the official doc pages; `conventions.md`, `notes/` |
| `bench/` | `jobs.py` (61 jobs), `grade.py`, `run_bench.py` (LOG / FRESH / STACK / STACK-CLLM / STACK-CCODE), `analyze.py` |

```bash
cd recipes/nestjs-8gb
(cd checkers && npm install)
python kb/build_kb.py
python bench/run_bench.py STACK-CCODE --jobs xl      # restart the server before each run
python bench/analyze.py out/*/
```

Results vary run to run (sampling at temperature 0.7; one or two runs per condition), so treat ±1 job as noise.
