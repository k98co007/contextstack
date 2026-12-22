# SPDX-License-Identifier: MIT
"""Score loop.py output folders.

    python bench/score.py out/run1 [out/run2 ...]

Held-out tasks (ids like 01ha-...): pass = the checker is clean AND the hidden behaviour tests in heldout/tests pass
(grade.js). Tuned tasks (01-..., 02-..., 03-..., 05-..., 07-..., 08-...): pass = the checker is clean after the loop.
"""
import json, pathlib, subprocess, sys

HERE = pathlib.Path(__file__).resolve().parent
for out in map(pathlib.Path, sys.argv[1:]):
    runs = [json.loads(l) for l in (out / "_runs.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    rows, npass, wall = [], 0, 0.0
    first = sum(r["check_status"][0] == "ok" for r in runs)  # checker-clean before any repair round
    for r in runs:
        t = r["task"]; wall += r["wall_s"]
        if len(t) > 3 and t[2] == "h":
            g = json.loads(subprocess.run(["node", str(HERE / "grade.js"), t, str(out / f"{t}.md")], capture_output=True, text=True, encoding="utf-8").stdout)
            ok = g["pass"]; why = "" if ok else (g["check"] if g["check"] != "ok" else ", ".join(x["name"] for x in g["tests"] if not x["ok"]))
        else:
            ok = r["check_status"][-1] == "ok"; why = "" if ok else "checker errors left"
        npass += ok; rows.append(f"  {'PASS' if ok else 'FAIL'} {t:32s} rounds={r['repair_rounds']} {r['wall_s']:6.1f}s {why}")
    print(f"{out}: {npass}/{len(runs)} pass, {wall / 60:.1f} min; checker-clean first answers {first}/{len(runs)}, "
          f"after the loop {sum(r['check_status'][-1] == 'ok' for r in runs)}/{len(runs)}")
    print("\n".join(rows))
