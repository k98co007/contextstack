# SPDX-License-Identifier: MIT
"""Benchmark runner: first answer (thinking off), then up to 4 checker-driven repair rounds with SEARCH/REPLACE edits
and, on API errors (TS2769/2339/2554/2558), the real declarations from the installed typings (lookup.js).
This is the exact loop behind the published scores.

    python bench/loop.py --set tuned|heldout --out out/run1 [--url http://127.0.0.1:8080] [task-prefix ...]

Writes <out>/<task>.md (final answer), per-round replies, and <out>/_runs.jsonl. Score with bench/score.py.
"""
import argparse, json, os, re, sys, time, subprocess, urllib.request, pathlib

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "fixloop"))
from edits import *  # noqa: E402,F401,F403  (blocks, listing, parse_edits, apply_edits, err_lines, sig, API, INSTR)

ap = argparse.ArgumentParser()
ap.add_argument("--set", choices=["tuned", "heldout"], required=True)
ap.add_argument("--out", required=True)
ap.add_argument("--url", default="http://127.0.0.1:8080")
ap.add_argument("only", nargs="*")
A = ap.parse_args()
# tuned = the 6 checkable tasks of the 8 GB recipe (the loop was developed on these); heldout = 14 tasks written afterwards
TASKS = HERE / "heldout" / "tasks" if A.set == "heldout" else HERE.parent.parent / "nestjs-8gb" / "bench" / "tasks"
COND = "C"; only = A.only or ([] if A.set == "heldout" else ["01", "02", "03", "05", "07", "08"])
URL = A.url.rstrip("/") + "/v1/chat/completions"
OUT = pathlib.Path(A.out); OUT.mkdir(parents=True, exist_ok=True)
PARAMS = dict(temperature=0.7, top_p=0.8, top_k=20, min_p=0.0, presence_penalty=1.5, repeat_penalty=1.0,
              max_tokens=8000, chat_template_kwargs={"enable_thinking": False})
REPAIR = PARAMS
MAX_ROUNDS = 4
LAST = {}


def chat(messages, params):
    req = urllib.request.Request(URL, data=json.dumps(dict(messages=messages, **params)).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=3600) as r:
        resp = json.load(r)
    m = resp["choices"][0]["message"]; LAST["reasoning"] = m.get("reasoning_content") or ""
    return m.get("content") or "", resp["choices"][0].get("finish_reason"), resp["timings"]


def check(task, path):
    r = subprocess.run(["node", str(HERE / "check.js"), task, str(path)], capture_output=True, text=True, encoding="utf-8")
    return json.loads(r.stdout)


def lookup(task, path, errors):
    if task[:2] not in ("01", "02", "03", "05") or not any(API.search(e) for e in errors): return ""
    r = subprocess.run(["node", str(HERE / "lookup.js"), task, str(path), "20000"], capture_output=True, text=True, encoding="utf-8")
    try: full = json.loads(r.stdout)["text"]
    except Exception: return ""
    txt = ""
    for part in re.split(r"\n(?=- `)", full.strip()):  # one entry per looked-up symbol: "- `sym` (file), for: <error>\n<decls>"
        if not API.search(part.split("\n", 1)[0]): continue
        if len(txt) + len(part) > 6000: break
        txt += part + "\n"
    return txt



def main():
    for f in sorted(TASKS.glob("*.md")):
        if only and not any(f.name.startswith(p) for p in only):
            continue
        task = f.stem; prompt = f.read_text(encoding="utf-8")
        t0 = time.time(); gen = 0; rounds = 0; history = []; info = []
        answer, finish, tm = chat([{"role": "user", "content": prompt}], PARAMS); gen += tm["predicted_n"]
        path = OUT / f"{task}.md"; path.write_text(answer, encoding="utf-8")
        res = check(task, path); history.append(res)
        while COND == "C" and res["status"] == "errors" and rounds < MAX_ROUNDS:
            rounds += 1
            (OUT / f"{task}.round{rounds - 1}.md").write_text(answer, encoding="utf-8")
            bl = blocks(answer, task); lk = lookup(task, path, res["errors"])
            fb = ("An automatic checker (TypeScript compiler in strict mode with the real package typings / YAML + Liquibase "
                  "changelog structure validator / JSON parser) reported these problems with your answer:\n- " + "\n- ".join(res["errors"])
                  + "\n\nCurrent files (line numbers added for reference only):\n\n" + listing(bl) + "\n\n"
                  + (("Real declarations of the library APIs involved, from the installed typings (use these exact signatures, do not guess):\n" + lk + "\n") if lk else "")
                  + INSTR)
            msgs = [{"role": "user", "content": prompt}, {"role": "assistant", "content": answer}, {"role": "user", "content": fb}]
            rinfo = dict(round=rounds, err_before=len(res["errors"]), attempts=[], lookup_chars=len(lk))
            new_md = None
            for attempt in (1, 2):
                reply, finish, tm = chat(msgs, REPAIR); gen += tm["predicted_n"]
                (OUT / f"{task}.round{rounds}.reply{attempt}.md").write_text(reply, encoding="utf-8")
                edits = parse_edits(reply)
                new_md, fails, modes = apply_edits(answer, task, edits, res["errors"])
                cm = re.search(r"CAUSES:\s*\n(.*?)(?:\n\s*\n|^FILE:|^<{5,})", reply, re.S | re.M)
                rinfo["attempts"].append(dict(n_edits=len(edits), fails=fails, modes=modes, exact_only_fail=bool(fails) or any(m in ("nearest", "fuzzy") for m in modes), finish=finish, think_chars=len(LAST["reasoning"]),
                                              causes=cm.group(1).strip() if cm else None))
                if new_md is not None: break
                msgs += [{"role": "assistant", "content": reply},
                         {"role": "user", "content": "Your edits could not be applied, nothing was changed:\n- " + "\n- ".join(fails)
                          + "\n\nSend the complete set of edits again in the same format (SEARCH copied exactly from the current files listed above)."}]
            if new_md is None:
                rinfo.update(applied=False, err_after=len(res["errors"]), err_new=0); info.append(rinfo)
                history.append(dict(status="errors", errors=res["errors"], round_failed=True)); continue
            before = {sig(e) for e in res["errors"]}
            answer = new_md; path.write_text(answer, encoding="utf-8")
            res = check(task, path); history.append(res)
            rinfo.update(applied=True, err_after=len(res["errors"]), err_new=sum(sig(e) not in before for e in res["errors"]))
            info.append(rinfo)
        rec = dict(cond=COND, task=task, wall_s=round(time.time() - t0, 1), finish=finish, gen_tokens=gen,
                   tg_tps=round(tm["predicted_per_second"], 2), repair_rounds=rounds,
                   check_status=[h["status"] for h in history], final_errors=res["errors"][:3], repair_info=info)
        print(json.dumps(rec, ensure_ascii=False), flush=True)
        with open(OUT / "_runs.jsonl", "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
