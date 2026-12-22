# SPDX-License-Identifier: MIT
"""fixloop: let a local model change a real NestJS / TypeScript project, then type-check and repair until it compiles.

    python fixloop.py <project> --task "Add DELETE /users/:id that ..." [--context src/users/users.service.ts ...]
    python fixloop.py <project>                    # no task: just repair the project's current TypeScript errors
    python fixloop.py <project> --check-only       # print the compiler errors and exit

1. The model gets the task, the project's file list and the relevant files with line numbers, and answers with
   SEARCH/REPLACE edits (an empty SEARCH creates a file).
2. The edits are applied in memory and the project is type-checked with its own `typescript` and `tsconfig.json`.
3. On errors: up to --rounds repair rounds. The model sees the errors and the affected files and answers with `CAUSES:`
   plus edits; if an error is an API misuse (TS2769/2339/2554/2558) it also gets the real declarations from the
   project's node_modules. A reply that does not apply gets one retry. This is the loop the benchmark scores come from.
4. A unified diff is shown. Files are written only after you confirm (or with --yes), and only inside <project>.

Safety: refuses a git tree with uncommitted changes (and a folder that is not a git repository) unless --allow-dirty,
so every change can be reviewed with `git diff` and undone with `git checkout`. A result that still contains
<<<<<<< / ======= / >>>>>>> marker lines is rejected (the reply counts as not applied). Paths outside the project,
node_modules/, dist/ and .git/ are never written. Needs: Python 3.9+, Node.js, `npm install` done in the project,
and a running llama-server (start-server.ps1).
"""
import argparse, difflib, json, os, pathlib, re, subprocess, sys, time, urllib.request

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from edits import API, INSTR, apply_one, norm, parse_edits, sig, strip_nums  # noqa: E402

PARAMS = dict(temperature=0.7, top_p=0.8, top_k=20, min_p=0.0, presence_penalty=1.5, repeat_penalty=1.0,
              max_tokens=8000, chat_template_kwargs={"enable_thinking": False})
SKIP_DIRS = {"node_modules", "dist", ".git", "coverage", ".next", "build"}
MAX_LISTING = 40000  # characters of numbered file listing per request (~10k tokens)
MARKER = re.compile(r"^(<{7}|>{7}|={7})( |$)", re.M)  # leftover SEARCH/REPLACE or merge-conflict markers


def markers(text):
    return len(MARKER.findall(text or ""))


def say(*a):
    print(*a, file=sys.stderr, flush=True)


class Project:
    def __init__(self, root):
        self.root = pathlib.Path(root).resolve()
        self.orig, self.cur, self.crlf = {}, {}, {}

    def rel(self, name):
        """normalize a model- or user-given path to project-relative 'src/a.ts'; None if it leaves the project."""
        name = name.strip().strip("`*'\"").replace("\\", "/")
        name = re.sub(r"^\./", "", name)
        if not name or name.startswith("/") or re.match(r"^[A-Za-z]:", name): return None
        p = (self.root / name).resolve()
        try: r = p.relative_to(self.root)
        except ValueError: return None
        if any(part in SKIP_DIRS for part in r.parts): return None
        return r.as_posix()

    def load(self, rel):
        if rel in self.cur: return True
        p = self.root / rel
        if not p.is_file(): return False
        raw = p.read_bytes().decode("utf-8")
        self.crlf[rel] = "\r\n" in raw
        self.orig[rel] = self.cur[rel] = raw.replace("\r\n", "\n")
        return True

    def tree(self, limit=400):
        out = []
        for dp, dns, fns in os.walk(self.root):
            dns[:] = sorted(d for d in dns if d not in SKIP_DIRS and not d.startswith("."))
            for f in sorted(fns):
                if f.endswith((".ts", ".json", ".yaml", ".yml")) and not f.endswith(".d.ts") and f != "package-lock.json":
                    out.append((pathlib.Path(dp) / f).relative_to(self.root).as_posix())
        return out[:limit]

    def changed(self):
        return {k: v for k, v in self.cur.items() if self.orig.get(k) != v}

    def check(self, lookup=False):
        files = {k: v for k, v in self.changed().items()}
        r = subprocess.run(["node", str(HERE / "tscheck.js"), str(self.root)] + (["--lookup"] if lookup else []),
                           input=json.dumps({"files": files}), capture_output=True, text=True, encoding="utf-8")
        try: res = json.loads(r.stdout)
        except Exception: sys.exit("tscheck failed: " + (r.stderr or r.stdout)[:2000])
        if res.get("fatal"): sys.exit(res["fatal"])
        return res

    def listing(self, names):
        s, total = [], 0
        for n in names:
            lines = self.cur[n].split("\n")
            if lines and lines[-1] == "": lines = lines[:-1]
            block = f"FILE: {n}\n" + "\n".join(f"{i + 1:4d}| {l}" for i, l in enumerate(lines))
            if total + len(block) > MAX_LISTING: s.append(f"FILE: {n}\n(omitted, too long for this request)"); continue
            s.append(block); total += len(block)
        return "\n\n".join(s)

    def apply(self, edits, errors=()):
        """All-or-nothing, same matching rules as the benchmark (edits.apply_edits), on project files."""
        if not edits: return ["no SEARCH/REPLACE edit found in your reply"], []
        near = {}
        for e in errors:
            m = re.match(r"([\w./\\@-]+\.tsx?):(\d+)", e)
            if m: near.setdefault(m.group(1).replace("\\", "/"), []).append(int(m.group(2)))
        work = dict(self.cur); before = dict(self.cur); fails, modes, new = [], [], set()
        for i, e in enumerate(edits):
            old, txt = norm(strip_nums(e["old"])), norm(strip_nums(e["new"]))
            name = self.rel(e["file"]) if e["file"] else None
            if e["file"] and name is None: fails.append(f"edit {i + 1}: FILE '{e['file']}' is outside the project or in a protected folder"); continue
            if name and name not in work and old.strip() and self.load(name): work[name] = self.cur[name]; before[name] = self.cur[name]
            if (not name or name not in work) and old.strip():  # FILE missing/unknown: unique match among loaded files
                hit = [n for n in work if apply_one(work[n], old, txt, near.get(n, []))[0] is not None]
                if len(hit) == 1: name = hit[0]
            if not old.strip():
                if not name: fails.append(f"edit {i + 1}: empty SEARCH needs a FILE path for the new file"); continue
                if name in work or (self.root / name).exists(): fails.append(f"edit {i + 1}: empty SEARCH but FILE {name} already exists"); continue
                work[name] = txt if txt.endswith("\n") else txt + "\n"; new.add(name); modes.append("newfile"); continue
            if not name or name not in work:
                fails.append(f"edit {i + 1}: FILE '{e['file']}' not found (known files: {', '.join(sorted(work)) or 'none'})"); continue
            r, mode = apply_one(work[name], old, txt, near.get(name, []))
            if r is None and name in before and apply_one(before[name], old, txt, [])[0] is not None and work[name] != before[name]:
                modes.append("overlap-skip"); continue
            if r is None:
                alt = [n for n in work if n != name and apply_one(work[n], old, txt, near.get(n, []))[0] is not None]
                if len(alt) == 1: name = alt[0]; r, mode = apply_one(work[name], old, txt, near.get(name, [])); mode = "otherfile"
            if r is None: fails.append(f"edit {i + 1} in {name}: {mode}"); continue
            work[name] = r; modes.append(mode)
        for n, v in work.items():  # an edit that pastes its own <<<<<<< / >>>>>>> lines into the code is rejected
            if markers(v) > markers(self.orig.get(n) if n in self.orig else before.get(n)):
                fails.append(f"{n}: the result contains leftover <<<<<<< / ======= / >>>>>>> marker lines; "
                             "put only the new code in REPLACE, never the markers themselves")
        if fails: return fails, modes
        for n in new: self.orig.setdefault(n, None); self.crlf.setdefault(n, any(self.crlf.values()))
        self.cur = work
        return [], modes

    def diff(self):
        out = []
        for n, v in sorted(self.changed().items()):
            a = (self.orig.get(n) or "").splitlines(keepends=True)
            out += difflib.unified_diff(a, v.splitlines(keepends=True), "/dev/null" if self.orig.get(n) is None else f"a/{n}", f"b/{n}")
        return "".join(out)

    def write(self):
        for n, v in self.changed().items():
            if self.rel(n) != n: raise SystemExit(f"refusing to write {n}")
            if markers(v) > markers(self.orig.get(n)): raise SystemExit(f"refusing to write {n}: leftover conflict markers")
            p = self.root / n; p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes((v.replace("\n", "\r\n") if self.crlf.get(n) else v).encode("utf-8"))


def chat(url, messages):
    req = urllib.request.Request(url.rstrip("/") + "/v1/chat/completions", data=json.dumps(dict(messages=messages, **PARAMS)).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=3600) as r:
        resp = json.load(r)
    t = resp.get("timings", {})
    say(f"  [model] {t.get('predicted_n', '?')} tokens, {t.get('predicted_per_second', 0):.1f} tok/s")
    return resp["choices"][0]["message"].get("content") or ""


def ask_edits(url, msgs, prj, errors=()):
    """one request + one retry if the edits do not apply. Returns the reply that applied, or None."""
    for attempt in (1, 2):
        reply = chat(url, msgs)
        fails, modes = prj.apply(parse_edits(reply), errors)
        if not fails:
            say(f"  applied {len(modes)} edit(s): {', '.join(modes)}"); return reply
        say("  edits did not apply: " + "; ".join(fails)[:400])
        msgs = msgs + [{"role": "assistant", "content": reply},
                       {"role": "user", "content": "Your edits could not be applied, nothing was changed:\n- " + "\n- ".join(fails)
                        + "\n\nSend the complete set of edits again in the same format (SEARCH copied exactly from the current files listed above)."}]
    return None


TASK_INSTR = ("Make this change with literal edits to the files, in exactly this format (any number of edits):\n\n"
              "FILE: <project-relative path>\n<<<<<<< SEARCH\n<exact current lines, copied verbatim without the line-number prefix>\n"
              "=======\n<replacement lines>\n>>>>>>> REPLACE\n\n"
              "Rules: SEARCH must match the current file and should be unique; keep each edit to a few lines. To create a new file, "
              "give its path in FILE: with an empty SEARCH section and the whole file as the replacement. Edit only files listed "
              "above or create new ones; follow the project's existing style, module structure and imports. Output only the edits "
              "and at most a few sentences.")


def git_clean(root):
    r = subprocess.run(["git", "-C", str(root), "status", "--porcelain"], capture_output=True, text=True)
    if r.returncode != 0: return False, "not a git repository"
    return (not r.stdout.strip()), "uncommitted changes:\n" + r.stdout[:800]


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("project")
    ap.add_argument("--task", help="what to change, in plain words")
    ap.add_argument("--task-file", help="read the task from a file")
    ap.add_argument("--context", nargs="*", default=[], help="project files the model should see (paths in the task text are added)")
    ap.add_argument("--rounds", type=int, default=4, help="repair rounds after the first edit (default 4)")
    ap.add_argument("--url", default=os.environ.get("LLAMA_URL", "http://127.0.0.1:8080"))
    ap.add_argument("--allow-dirty", action="store_true", help="run even if the git tree has uncommitted changes or is not a git repo")
    ap.add_argument("--yes", action="store_true", help="write the result without asking")
    ap.add_argument("--dry-run", action="store_true", help="never write; show the diff only")
    ap.add_argument("--check-only", action="store_true", help="only print the TypeScript errors")
    ap.add_argument("--log", help="append a JSON line with the outcome to this file")
    a = ap.parse_args()
    prj = Project(a.project)
    if not (prj.root / "package.json").is_file(): sys.exit(f"{prj.root} has no package.json")
    if a.check_only:
        r = prj.check(); print("\n".join(r["errors"]) or "no TypeScript errors"); return
    ok, why = git_clean(prj.root)
    if not ok and not a.allow_dirty and not a.dry_run:
        sys.exit(f"refusing to run: {why}\nCommit or stash first so the change can be reviewed and undone, or pass --allow-dirty.")
    task = open(a.task_file, encoding="utf-8").read() if a.task_file else a.task
    t0 = time.time(); log = dict(project=prj.root.name, task=(task or "")[:200], rounds=0)
    tree = prj.tree()
    base = prj.check()
    say(f"{len(base['errors'])} TypeScript error(s) before the change")
    if task:
        ctx = list(a.context)
        for f in tree:  # files named in the task text (full path or file name)
            if f in task or (re.search(r"[\w.-]+\.\w+$", f) and pathlib.PurePosixPath(f).name in task): ctx.append(f)
        if "src/app.module.ts" in tree: ctx.append("src/app.module.ts")
        names = []
        for c in ctx:
            n = prj.rel(c)
            if n and n not in names and prj.load(n): names.append(n)
        prompt = (f"You are working in an existing TypeScript project ({prj.root.name}).\n\nProject files:\n" + "\n".join(tree)
                  + "\n\nCurrent content of the relevant files (line numbers added for reference only):\n\n" + prj.listing(names)
                  + f"\n\nTask:\n{task}\n\n" + TASK_INSTR)
        say(f"task: {task[:120]}\ncontext files: {', '.join(names) or '(none)'}")
        msgs = [{"role": "user", "content": prompt}]
        reply = ask_edits(a.url, msgs, prj)
        if reply is None: sys.exit("the model's edits could not be applied; nothing was changed")
        msgs.append({"role": "assistant", "content": reply})
    else:
        if not base["errors"]: print("no TypeScript errors, nothing to do"); return
        msgs = [{"role": "user", "content": f"The TypeScript project {prj.root.name} does not compile. Fix it."},
                {"role": "assistant", "content": "Please show me the errors and the files."}]
    res = prj.check()
    before_sigs = {sig(e) for e in base["errors"]}
    for rnd in range(1, a.rounds + 1):
        errs = [e for e in res["errors"] if sig(e) not in before_sigs] if task else res["errors"]
        if not errs: break
        say(f"round {rnd}: {len(errs)} error(s), e.g. {errs[0][:160]}")
        names = []
        for e in errs:
            m = re.match(r"([\w./@-]+\.tsx?):\d+", e)
            n = prj.rel(m.group(1)) if m else None
            if n and n not in names and prj.load(n): names.append(n)
        names += [n for n in prj.changed() if n not in names]
        lk = ""
        if any(API.search(e) for e in errs):
            full = prj.check(lookup=True).get("lookup", "")
            for part in re.split(r"\n(?=- `)", full.strip()):
                if not API.search(part.split("\n", 1)[0]): continue
                if len(lk) + len(part) > 6000: break
                lk += part + "\n"
        fb = ("An automatic checker (TypeScript compiler with the project's tsconfig and real package typings) reported these "
              "problems:\n- " + "\n- ".join(errs[:30]) + "\n\nCurrent files (line numbers added for reference only):\n\n" + prj.listing(names) + "\n\n"
              + (("Real declarations of the library APIs involved, from the installed typings (use these exact signatures, do not guess):\n" + lk + "\n") if lk else "")
              + INSTR)
        log["rounds"] = rnd
        reply = ask_edits(a.url, msgs + [{"role": "user", "content": fb}], prj, errs)
        if reply is None: say("  round failed, files unchanged"); continue
        res = prj.check()
    left = [e for e in res["errors"] if sig(e) not in before_sigs] if task else res["errors"]
    d = prj.diff()
    log.update(seconds=round(time.time() - t0, 1), errors_left=len(left), files=sorted(prj.changed()))
    print(d or "(no changes)")
    say(f"\n{len(prj.changed())} file(s) changed, {len(left)} new TypeScript error(s) left, {log['seconds']} s")
    for e in left[:10]: say("  " + e)
    written = False
    if d and not a.dry_run:
        go = a.yes or (sys.stdin.isatty() and input("write these changes? [y/N] ").strip().lower() == "y")
        if go: prj.write(); written = True; say("written. Review with `git diff`, undo with `git checkout -- .` (new files: `git clean`).")
        else: say("not written.")
    log["written"] = written
    if a.log:
        with open(a.log, "a", encoding="utf-8") as fh: fh.write(json.dumps(log) + "\n")


if __name__ == "__main__":
    main()
