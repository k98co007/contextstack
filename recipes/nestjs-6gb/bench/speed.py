# SPDX-License-Identifier: MIT
"""Speed test against a running llama-server (start-server.ps1 / .sh). Prints one JSON line to paste into an issue.

    python bench/speed.py [--url http://127.0.0.1:8080]

Measures prompt processing (pp) and generation (tg) tok/s on a short coding prompt (3 runs) and on a ~4k-token prompt,
reads the MTP draft acceptance from the server's answer when present, and the GPU memory in use from nvidia-smi.
"""
import argparse, json, platform, statistics, subprocess, urllib.request

ap = argparse.ArgumentParser()
ap.add_argument("--url", default="http://127.0.0.1:8080")
A = ap.parse_args()
P = dict(temperature=0.7, top_p=0.8, top_k=20, max_tokens=300, chat_template_kwargs={"enable_thinking": False})
SHORT = ("Write a NestJS service method `findPage(page: number, size: number)` for a TypeORM `Repository<Order>` that returns "
         "`{ items, total }` ordered by createdAt descending. Code only.")
LONG = "\n".join(f"export function validate{i}(name: string): boolean {{ return name.length > 0 && name.length <= {10 + i % 50}; }}"
                 for i in range(150)) + "\n\nWhich validate function allows the longest names? Answer in one sentence."


def ask(text):
    req = urllib.request.Request(A.url.rstrip("/") + "/v1/chat/completions",
                                 data=json.dumps(dict(messages=[{"role": "user", "content": text}], **P)).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=1800) as r:
        t = json.load(r)["timings"]
    acc = t["draft_n_accepted"] / t["draft_n"] if t.get("draft_n") else None
    return t["prompt_n"], t["prompt_per_second"], t["predicted_n"], t["predicted_per_second"], acc


def gpu():
    try:
        o = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.used,memory.total", "--format=csv,noheader,nounits"],
                           capture_output=True, text=True).stdout.strip().splitlines()[0].split(",")
        return {"gpu": o[0].strip(), "vram_used_mib": int(o[1]), "vram_total_mib": int(o[2])}
    except Exception:
        return {}


ask("Say hi.")  # warm-up
short = [ask(SHORT) for _ in range(3)]
lp, lpp, ln, ltg, lacc = ask(LONG)
accs = [x[4] for x in short if x[4] is not None]
print(json.dumps(dict(
    short_pp_tps=round(statistics.median(x[1] for x in short), 1), short_tg_tps=round(statistics.median(x[3] for x in short), 1),
    long_prompt_tokens=lp, long_pp_tps=round(lpp, 1), long_tg_tps=round(ltg, 1),
    mtp_acceptance=round(statistics.mean(accs), 2) if accs else None, os=platform.system(), cpu=platform.processor(), **gpu())))
