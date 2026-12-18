# SPDX-License-Identifier: MIT
"""Summarize run_bench.py results:  python bench/analyze.py out/*/"""
import glob
import json
import os
import sys


def bucket(dist):
    d = max(dist) if dist else 0
    return "<10" if d < 10 else "10-29" if d < 30 else ">=30"


def main(dirs):
    print("| run | wall min | evaluated k | cache hit | peak ctx | base ctx at end | gen tok/s | compactions | normal ok | "
          "dep <10 | dep 10-29 | dep >=30 |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for d in dirs:
        p = os.path.join(d, "_result.json")
        if not os.path.exists(p):
            continue
        r = json.load(open(p, encoding="utf-8"))
        s, jobs = r["summary"], r["jobs"]
        normal = [j for j in jobs if not j["dep"] and j["final"] != "n/a"]
        dep = {b: [j for j in jobs if j["dep"] and bucket(j["dist"]) == b] for b in ("<10", "10-29", ">=30")}
        frac = lambda js: f"{sum(j['final'] == 'ok' for j in js)}/{len(js)}"  # noqa: E731
        print(f"| {os.path.basename(os.path.normpath(d))} | {s['wall_s'] / 60:.1f} | {s['evaluated'] / 1000:.0f} | "
              f"{s['cache_hit'] * 100:.0f}% | {s['peak_ctx']} | {jobs[-1]['base_tokens']} | {s['gen_tps']} | {s['compactions']} | "
              f"{frac(normal)} | {frac(dep['<10'])} | {frac(dep['10-29'])} | {frac(dep['>=30'])} |")
    for d in dirs:
        p = os.path.join(d, "_result.json")
        if os.path.exists(p):
            for j in json.load(open(p, encoding="utf-8"))["jobs"]:
                if j["final"] == "errors":
                    print(f"{os.path.basename(os.path.normpath(d))} {j['job']} {j['dist']} {j['errors'][:1]}")


if __name__ == "__main__":
    main(sys.argv[1:] or sorted(glob.glob("out/*/")))
