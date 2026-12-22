# NestJS coding model on a 6 GB GPU + 16 GB RAM PC

[한국어](README.ko.md)

This recipe runs a local NestJS / TypeScript backend coding assistant on an older PC. The target is an
RTX 3060-class GPU with 6 GB of VRAM, 16 GB of RAM and a 6-core CPU. It uses three parts:

- **Model:** [Unsloth's UD-IQ2_XXS quant](https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF) of Qwen4-35B-A3B
  (Apache-2.0), used as published. That is all 256 experts at about 2 bits, 11.9 GB plus an 11.5 GB n-gram table
  file. Nothing is retrained and no weights of ours are needed.
- **Engine:** the official llama.cpp release b13398, with MTP speculative decoding. Most expert layers stay in RAM
  and everything else goes on the GPU.
- **`fixloop`:** a command-line tool that lets the model edit a real NestJS project. It type-checks the result with
  the project's own `tsconfig.json` and `node_modules` and feeds the compiler errors back for repair.

The 8 GB GPU + 32 GB RAM recipe with the 4-bit model is in [../nestjs-8gb](../nestjs-8gb/README.md).

## Results

### Held-out tasks: 26/28

The 14 held-out tasks were written after the repair loop was frozen. They cover:
- NestJS pipes, guards and interceptors;
- TypeORM services;
- Redis rate limiting, locking and caching;
- Liquibase changelogs;
- OpenSearch mappings and queries.

An answer passes when the checker (TypeScript / JSON / YAML) is clean **and** hidden behaviour tests pass. The
behaviour tests run the code against sql.js, ioredis-mock and similar. Each model ran the set twice (14 tasks × 2 runs).

| model (same loop, same tasks) | first answer passes | after the repair loop | first answers that compile cleanly → after the loop |
|---|---|---|---|
| **Unsloth UD-IQ2_XXS, this recipe** (6 GB / 16 GB limits) | 20/28 | **26/28** (13 + 13) | 22/28 → 28/28 |
| Unsloth UD-Q4_K_M, the 8 GB recipe (8 GB / 32 GB PC) | 24/28 | 28/28 | – |

- The loop turns compiler errors into fixes: wrong API signatures, missing imports, invalid TypeORM options.
- Both remaining failures are the same OpenSearch task. The model put `filter` next to `multi_match` inside `query`.
  That is valid JSON but an invalid query, so no checker catches it. **Review OpenSearch query bodies yourself.**
- A third run with this folder's own `bench/` scripts and `start-server.ps1` scored 14/14. That run had no RAM limit.
  It is not included in the headline.
- 28 graded answers is a small sample. Treat ±2 tasks as noise.

### Speed and memory

Measured on an RTX 4060 8 GB with an i5-13600KF:
- VRAM was limited to 5.5 GB by `--n-cpu-moe 31`.
- A 16 GB PC was **emulated** by locking away RAM so that ~11 GB stayed available.

| | measured (emulated 16 GB) |
|---|---|
| GPU memory | 5.5 GB |
| server working set | 10.4 GB, little paging |
| generation, short coding answers (MTP on) | ~52 tok/s (40 tok/s without MTP) |
| generation with a 4k / 16k-token prompt | 35 / 42 tok/s |
| prompt reading | 115–220 tok/s on short prompts, ~600 tok/s on 16k |
| one held-out run (14 tasks with repairs) | ~3 min |

**Expected on the target old PC** (i5 10th gen, DDR4-2666, RTX 3060 6 GB): about **38–42 tok/s** generation with MTP.
This is an **estimate**, scaled from the RAM bandwidth difference, not a measurement. If you have such a PC, please run
the speed test below and open an issue with the output.

**Slow first read of long prompts.** Most experts are read from RAM by the CPU, so a long prompt (a big file, many
files) takes seconds to tens of seconds before the first token. Follow-up requests on the same prompt reuse the cache
and are fast.

Why not a smaller, pruned model? We tried keeping only 84 of the 256 experts (6.8–8.4 GB) and retraining. On these held-out
tasks it scored 12/28: removing experts loses far more than 2-bit quantization.

## Requirements

- An NVIDIA GPU with **6 GB+ VRAM** and driver **551.61+** (CUDA 12.4). On Linux the release uses CUDA 12.8.
- **16 GB+ RAM**. Close browsers and other heavy apps while the server runs.
- **~25 GB free disk** for the two model files and llama.cpp. An SSD is strongly recommended.
- Windows 10 (1803 or later) / 11 with PowerShell 5.1+. The Linux scripts (`setup.sh`, `start-server.sh`) are written but **untested**.
- For `fixloop` and the bench: Python 3.9+, Node.js 18+, git.

## Quick start (Windows)

```powershell
git clone https://github.com/k98co007/contextstack
cd contextstack\recipes\nestjs-6gb
powershell -ExecutionPolicy Bypass -File .\setup.ps1          # checks the PC, downloads ~24 GB, verifies sha256
powershell -ExecutionPolicy Bypass -File .\start-server.ps1   # OpenAI-compatible server on http://127.0.0.1:8080
```

What the setup script does:
- puts everything in `%USERPROFILE%\contextstack-6gb` (use `-Dir D:\llm` for another drive);
- resumes interrupted downloads when you re-run it;
- deletes any file whose sha256 does not match and re-downloads it.

Point any OpenAI-compatible editor plugin at `http://127.0.0.1:8080/v1`. Any model name works.

### Tuning `--n-cpu-moe`

The default is 31 with MTP. Each step moves about 0.23 GB of expert weights between GPU and RAM.

| what you see | what to do |
|---|---|
| GPU memory (nvidia-smi) within ~0.3 GB of full, or generation suddenly far below ~35 tok/s | raise it by 1: `-NCpuMoe 32` |
| more than ~0.6 GB of GPU memory left | lower it by 1 for slightly faster generation |
| running without MTP (`-NoMtp`) | use 2 less (29): MTP's draft head needs that VRAM |

The thread count defaults to the number of physical cores. On hybrid CPUs, try `-Threads` set to the number of performance cores.

## fixloop: let the model edit your NestJS project

```powershell
cd your-nest-project            # must be a git repo with no uncommitted changes
python <recipe>\fixloop\fixloop.py . --task "Add GET /health that returns { status: 'ok', uptimeSec }"
python <recipe>\fixloop\fixloop.py . --task-file task.txt --context src/users/users.service.ts
python <recipe>\fixloop\fixloop.py .                 # no task: repair the project's current TypeScript errors
python <recipe>\fixloop\fixloop.py . --check-only    # just print the compiler errors
```

1. The model sees your file list, the files named in the task (plus `--context` files and `app.module.ts`), and
   answers with SEARCH/REPLACE edits.
2. The edits are applied **in memory** and type-checked with the project's own TypeScript, `tsconfig.json` and
   installed packages.
3. On new errors it runs up to 4 repair rounds. For API misuse it also gets the real `.d.ts` declarations from
   `node_modules`.
4. You see a unified diff and confirm before anything is written (`--yes` skips the question, `--dry-run` never writes).

Safety:
- It refuses a dirty or non-git tree unless you pass `--allow-dirty`, so every change can be reviewed with `git diff`
  and undone.
- It never writes outside the project folder, or into `node_modules`, `dist` or `.git`.
- It rejects a result that still contains `<<<<<<<` / `=======` / `>>>>>>>` marker lines.

Tested with this model on a fresh `nest new` project (NestJS 12, TypeScript 6, nodenext) with four tasks. All four
compiled, built and ran; the HTTP endpoints, validation and 404s were checked by hand:

| task | repair rounds | time |
|---|---|---|
| users module: service, controller, DTO with class-validator, global ValidationPipe | 0 | 20 s |
| `GET /health` with uptime | 0 | 7 s |
| ioredis JSON cache service + module | 1 (fixed `import Redis` → `import { Redis }` under nodenext) | 21 s |
| global `X-Response-Time` interceptor | 0 | 10 s |

`fixloop` uses the same edit matching, prompts and repair rules as the benchmark loop. It adds the marker check,
works on project files instead of single answers, and only reports *new* compiler errors when a task is given. The 26/28
above was measured with `bench/loop.py`, which does not have the marker check.

## Bench: check your own PC

```powershell
cd recipes\nestjs-6gb\bench
npm ci                                      # sql.js, ioredis-mock, typeorm, @nestjs/* typings for the graders
python speed.py                             # ~2 min: prompt/generation speed, MTP acceptance, GPU memory
python loop.py --set heldout --out ..\out\run1  # ~3-6 min: the 14 held-out tasks with the repair loop
python score.py ..\out\run1                 # pass/fail per task, first-answer vs after-loop
node grade.js --selftest                    # graders: every reference answer passes, every broken one fails
```

Please open an issue with your GPU, CPU, RAM, the `speed.py` line and the `score.py` summary. Real old-PC numbers
would replace the estimates above.

## Files

| path | what |
|---|---|
| `setup.ps1`, `setup.sh` | hardware check, pinned downloads with sha256 (`models.json`), writes `profile.json` |
| `start-server.ps1`, `start-server.sh` | start llama-server with this profile (via `../nestjs-8gb/start-server.*`) |
| `fixloop/` | the CLI: `fixloop.py`, `edits.py` (edit parsing and matching), `tscheck.js` (in-memory type-check), `apilookup.js` (`.d.ts` lookup) |
| `bench/` | `loop.py` (benchmark loop), `heldout/` (tasks, hidden tests, reference answers), `grade.js`, `check.js`, `score.py`, `speed.py` |

## Licenses

- Model: Qwen4-35B-A3B (Apache-2.0), GGUF quantization by Unsloth, downloaded from their Hugging Face repository.
- Engine: llama.cpp (MIT), official release binaries.
- Recipe code: MIT, like the rest of this repository.
