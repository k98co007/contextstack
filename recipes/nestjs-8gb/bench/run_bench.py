# SPDX-License-Identifier: MIT
"""Reproduce the session benchmark against a running llama-server.

    python bench/run_bench.py MODE [--jobs short|long|xl] [--out out/MODE-1] [--url http://127.0.0.1:8080]

MODE
  LOG          one growing chat; a naive client drops the oldest turns when the prompt nears the window
  FRESH        a new chat per job (KB + job): fast, no memory
  STACK        context stack: KB, notes, job frame; repairs in popped sub-frames; notes grow without bound
  STACK-CLLM   STACK + notes compacted by the model (llm_compactor)
  STACK-CCODE  STACK + notes compacted into a code index (file tree + .d.ts), no model call

Every job gets the checker loop (<= 3 repairs). Writes <out>/<job>.md and <out>/_result.json; start the server fresh for
each run so every mode pays the same cold KB read.
"""
import argparse
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, HERE)

from contextstack.backends.llamacpp import LlamaServerStack, ServerError, default_feedback, llm_compactor  # noqa: E402
from contextstack.compact.dts_index import CodeIndex, dts_compactor  # noqa: E402
from grade import grade  # noqa: E402
import jobs as J  # noqa: E402

N_CTX, GEN_RESERVE = 32768, 4096
NOTE_ASK = ("Job done. Write a note for later jobs, at most 200 tokens: the file names, exported classes/functions with their "
            "exact signatures, entity/table/column names and key decisions of your final answer above. No code blocks.")


def run(mode, job_list, out, url, note_budget=5500):
    kb = open(os.path.join(HERE, "..", "kb", "kb.txt"), encoding="utf-8").read()
    index = CodeIndex(full=8, ts_dir=os.path.join(HERE, "..", "checkers"))
    compactor = {"STACK-CLLM": llm_compactor(), "STACK-CCODE": dts_compactor(index)}.get(mode)
    st = LlamaServerStack(kb, url, compactor=compactor, note_budget=note_budget, keep_recent=5)
    os.makedirs(out, exist_ok=True)
    finals, records, log, dropped = {}, [], [{"role": "system", "content": kb}], 0
    t_all = time.time()

    def ask(messages, tag):
        try:
            return st.complete(messages, 4096, tag=tag)
        except ServerError:
            return ""

    for job in job_list:
        t0, n0, rounds = time.time(), len(st.stats), 0
        checker = lambda a, job=job: (lambda r: r["errors"] if r["status"] == "errors" else [])(grade(job, a, finals))  # noqa: E731
        if mode == "LOG":
            log.append({"role": "user", "content": J.prompt(job)})
            while True:
                while st.count_tokens(log) > N_CTX - GEN_RESERVE and len(log) > 2:   # naive truncation after the KB
                    log.pop(1); dropped += 1
                    while len(log) > 2 and log[1]["role"] != "user":
                        log.pop(1)
                ans = ask(log, job)
                log.append({"role": "assistant", "content": ans})
                errs = checker(ans)
                if not errs or rounds == 3:
                    break
                rounds += 1
                log.append({"role": "user", "content": default_feedback(errs)})
        elif mode == "FRESH":
            msgs = [{"role": "system", "content": kb}, {"role": "user", "content": J.prompt(job)}]
            while True:
                ans = ask(msgs, job)
                errs = checker(ans)
                if not errs or rounds == 3:
                    break
                rounds += 1
                msgs += [{"role": "assistant", "content": ans}, {"role": "user", "content": default_feedback(errs)}]
        else:
            if mode == "STACK-CCODE":
                index.touch(J.prompt(job))
            try:
                ans, note = st.call(J.prompt(job), summarize=NOTE_ASK, name=job, check=checker)
            except ServerError:
                ans, note = "", None
                while st.frames:
                    st.pop()
            rounds = max(len(st.last_rounds) - 1, 0)
            if mode == "STACK-CCODE":
                index.register(job, ans, intent=(note or "")[:240])
        finals[job] = ans
        with open(os.path.join(out, job + ".md"), "w", encoding="utf-8") as f:
            f.write(ans)
        res = grade(job, ans, finals)
        calls = st.stats[n0:]
        rec = dict(job=job, final=res["status"], errors=res["errors"][:3], rounds=rounds, wall=round(time.time() - t0, 1),
                   dep=job in J.DEP, dist=J.distance(job, job_list),
                   evaluated=sum(c.evaluated for c in calls), cached=sum(c.cached for c in calls),
                   generated=sum(c.generated for c in calls), max_ctx=max([c.prompt_tokens for c in calls] or [0]),
                   gen_tps=round(sum(c.generated for c in calls) / max(sum(c.gen_s for c in calls), 1e-9), 2),
                   base_tokens=st.count_tokens(st.render()[:1]) if mode.startswith("STACK") else 0)
        records.append(rec)
        print(json.dumps(rec, ensure_ascii=False), flush=True)
    summary = dict(mode=mode, jobs=len(job_list), wall_s=round(time.time() - t_all, 1), dropped_turns=dropped, **st.totals(),
                   peak_ctx=max(c.prompt_tokens for c in st.stats), compaction_events=st.compactions)
    with open(os.path.join(out, "_result.json"), "w", encoding="utf-8") as f:
        json.dump(dict(summary=summary, jobs=records, index=st.index, notes=st.notes), f, ensure_ascii=False, indent=1)
    print("SUMMARY " + json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["LOG", "FRESH", "STACK", "STACK-CLLM", "STACK-CCODE"])
    ap.add_argument("--jobs", default="xl", choices=list(J.JOB_LISTS))
    ap.add_argument("--out")
    ap.add_argument("--url", default="http://127.0.0.1:8080")
    ap.add_argument("--note-budget", type=int, default=5500, help="notes tokens that trigger a compaction")
    a = ap.parse_args()
    run(a.mode, J.JOB_LISTS[a.jobs](), a.out or os.path.join("out", f"{a.mode}-{a.jobs}"), a.url, a.note_budget)
