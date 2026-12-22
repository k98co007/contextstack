# SPDX-License-Identifier: MIT
"""Edit-pair repair helpers shared by fixloop.py (real projects) and bench/loop.py (benchmark).

The model answers checker errors with a `CAUSES:` section and SEARCH/REPLACE edits:

    FILE: <name>
    <<<<<<< SEARCH
    <current lines>
    =======
    <replacement>
    >>>>>>> REPLACE

`apply_edits` applies a reply all-or-nothing: exact match first, then the occurrence nearest an error line, then a
whitespace-insensitive match (indentation is re-based); an empty SEARCH creates a new file. These functions are the ones
the published scores were measured with; change them only together with a re-run of bench/.
"""
import re

FENCE = re.compile(r"```([\w-]*)[^\n]*\n([\s\S]*?)```")
KIND = {"ts": "ts", "typescript": "ts", "json": "json", "yaml": "yaml", "yml": "yaml"}


def blocks(md, task):
    """Code blocks the checker looks at, named the way the checker's messages name them."""
    want = {"01": "ts", "02": "ts", "03": "ts", "05": "ts", "07": "yaml", "08": "json"}.get(task[:2])
    out = []; n = 0
    for m in FENCE.finditer(md):
        if KIND.get(m.group(1).lower()) != want: continue
        code = m.group(2)
        before = [l for l in md[max(0, m.start() - 200):m.start()].split("\n") if l.strip()]
        before = before[-1] if before else ""
        pm = re.search(r"([\w./-]+\.ts)\b", before); inner = re.search(r"^\s*//\s*([\w./-]+\.ts)\s*$", code, re.M)
        if want == "ts":
            p = pm.group(1) if pm else inner.group(1) if inner else f"block{n}.ts"
            name = re.sub(r"^\.?/*(src/)?", "", p)
        else:
            name = f"{want} block {n}"
        out.append(dict(name=name, code=code, start=m.start(2), end=m.end(2), want=want)); n += 1
    return out


def listing(bl):
    s = []
    for b in bl:
        lines = b["code"].split("\n")
        if lines and lines[-1] == "": lines = lines[:-1]
        s.append(f"FILE: {b['name']}\n" + "\n".join(f"{i + 1:4d}| {l}" for i, l in enumerate(lines)))
    return "\n\n".join(s)


EDIT = re.compile(r"(?:^FILE:[ \t]*(?P<file>[^\n]*)\n)?^<{5,}[ \t]*SEARCH[ \t]*\n(?P<old>[\s\S]*?)^={5,}[ \t]*\n(?P<new>[\s\S]*?)^>{5,}[ \t]*REPLACE[ \t]*$", re.M)


def parse_edits(text):
    return [dict(file=(m.group("file") or "").strip().strip("`*"), old=m.group("old"), new=m.group("new")) for m in EDIT.finditer(text)]


def norm(s):  # tolerate trailing spaces only
    return "\n".join(l.rstrip() for l in s.split("\n"))



def err_lines(errors, task):
    """file name -> list of error line numbers, from checker messages."""
    out = {}
    for e in errors:
        m = re.match(r"([\w./\\-]+\.ts):(\d+)", e)
        if m: out.setdefault(re.sub(r"^\.?/*(src/)?", "", m.group(1).replace("\\", "/")), []).append(int(m.group(2))); continue
        m = re.match(r"(json|yaml) block (\d+).*?line (\d+)", e)
        if m: out.setdefault(f"{m.group(1)} block {m.group(2)}", []).append(int(m.group(3)))
    return out


def ws(l): return " ".join(l.split())


def find_fuzzy(code, old, near):
    """Candidate (start_line, end_line) windows where whitespace-normalized lines equal SEARCH's; blank lines ignored."""
    cl = code.split("\n"); ol = [ws(l) for l in old.split("\n") if l.strip()]
    if not ol: return []
    idx = [i for i, l in enumerate(cl) if l.strip()]; cands = []; loose = []
    for k in range(len(idx) - len(ol) + 1):
        hits = sum(ws(cl[idx[k + j]]) == ol[j] for j in range(len(ol)))
        if hits == len(ol): cands.append((idx[k], idx[k + len(ol) - 1]))
        # long SEARCH with a few paraphrased middle lines: first and last line must match, >=85% of lines match
        elif len(ol) >= 6 and ws(cl[idx[k]]) == ol[0] and ws(cl[idx[k + len(ol) - 1]]) == ol[-1] and hits >= 0.85 * len(ol):
            loose.append((idx[k], idx[k + len(ol) - 1]))
    return cands or loose


def pick(cands, near):
    """cands: list of (start_line0, ...); returns chosen or None if tie / none."""
    if len(cands) == 1: return cands[0]
    if not cands or not near: return None
    d = sorted((min(abs(c[0] + 1 - n) for n in near), c) for c in cands)
    return d[0][1] if d[0][0] != d[1][0] else None


def reindent(new, old_first, orig_first):
    """shift new text by the indent difference between SEARCH's first line and the matched original line."""
    oi = len(old_first) - len(old_first.lstrip()); gi = len(orig_first) - len(orig_first.lstrip())
    if oi == gi: return new
    out = []
    for l in new.split("\n"):
        if not l.strip(): out.append(l); continue
        cur = len(l) - len(l.lstrip()); out.append(" " * max(0, cur - oi + gi) + l.lstrip())
    return "\n".join(out)


def apply_one(text, old, new, near):
    """returns (new_text, mode) or (None, reason). mode: exact | nearest | fuzzy"""
    pos = [m.start() for m in re.finditer(re.escape(old), text)]
    if len(pos) > 1:  # keep only occurrences that start at a line start (indent included in SEARCH)
        at = [p for p in pos if p == 0 or text[p - 1] == "\n"]
        if at: pos = at
    k = len(pos)
    if k == 1: p = pos[0]; return text[:p] + new + text[p + len(old):], "exact"
    if k > 1:
        ch = pick([(text[:p].count("\n"), p) for p in pos], near)
        if ch is None: return None, f"SEARCH text found {k} times (must be exactly once, or closest to an error line)"
        p = ch[1]; return text[:p] + new + text[p + len(old):], "nearest"
    cands = find_fuzzy(text, old, near)
    ch = pick(cands, near)
    if ch is None: return None, ("SEARCH text not found" if not cands else f"SEARCH matches {len(cands)} places equally")
    cl = text.split("\n"); s0, e0 = ch
    first_old = next(l for l in old.split("\n") if l.strip())
    nl = reindent(new, first_old, cl[s0]).split("\n")
    if nl and nl[-1] == "" and not new.endswith("\n"): nl = nl[:-1]
    return "\n".join(cl[:s0] + nl + cl[e0 + 1:]), "fuzzy"


NUM = re.compile(r"^\s*\d+\| ?")


def strip_nums(t):  # model copied the listing's "  12| " prefixes
    ls = [l for l in t.split("\n") if l.strip()]
    return "\n".join(NUM.sub("", l, count=1) for l in t.split("\n")) if ls and all(NUM.match(l) for l in ls) else t


def apply_edits(md, task, edits, errors=()):
    """All-or-nothing with fuzzy matching. Returns (new_md, failures, modes)."""
    if not edits: return None, ["no SEARCH/REPLACE edit found in your reply"], []
    bl = blocks(md, task); code = {b["name"]: norm(b["code"]) for b in bl}; new_files = {}; fails = []; modes = []
    near = err_lines(errors, task); orig = dict(code)
    for i, e in enumerate(edits):
        name = e["file"] or (bl[0]["name"] if len(bl) == 1 else "")
        name = re.sub(r"^\.?/*(src/)?", "", name.replace("\\", "/"))
        if name not in code and len(bl) == 1 and bl[0]["want"] != "ts": name = bl[0]["name"]
        old, new = norm(strip_nums(e["old"])), norm(strip_nums(e["new"]))
        if name not in code and name not in new_files and old.strip() and len(bl) > 1:  # FILE missing/unknown: unique match among files
            hit = [b["name"] for b in bl if apply_one(code[b["name"]], old, new, near.get(b["name"], []))[0] is not None]
            if len(hit) == 1: name = hit[0]
        if old.strip() == "":
            if name in code: fails.append(f"edit {i + 1}: empty SEARCH but FILE {name} already exists"); continue
            if not name.endswith(".ts") or bl and bl[0]["want"] != "ts": fails.append(f"edit {i + 1}: empty SEARCH needs a new .ts FILE name"); continue
            new_files[name] = new; modes.append("newfile"); continue
        target = code if name in code else new_files if name in new_files else None
        if target is None: fails.append(f"edit {i + 1}: FILE '{e['file']}' not found (files: {', '.join(code)})"); continue
        r, mode = apply_one(target[name], old, new, near.get(name, []))
        if r is None and name in code and apply_one(orig[name], old, new, [])[0] is not None and target[name] != orig[name]:
            modes.append("overlap-skip"); continue  # an earlier edit of this reply already rewrote these lines
        if r is None:  # wrong FILE given: unique match in another file
            alt = [n for n in code if n != name and apply_one(code[n], old, new, near.get(n, []))[0] is not None]
            if len(alt) == 1: name = alt[0]; target = code; r, mode = apply_one(code[name], old, new, near.get(name, [])); mode = "otherfile"
        if r is None: fails.append(f"edit {i + 1} in {name}: {mode}"); continue
        target[name] = r; modes.append(mode)
    if fails: return None, fails, modes
    out = md
    for b in sorted(bl, key=lambda b: -b["start"]):
        c = code[b["name"]]
        out = out[:b["start"]] + (c if c.endswith("\n") else c + "\n") + out[b["end"]:]
    for name, c in new_files.items():
        out += f"\n\n`{name}`\n```ts\n{c if c.endswith(chr(10)) else c + chr(10)}```\n"
    return out, [], modes

API = re.compile(r"TS(2769|2339|2554|2558)\b")


def sig(e):  # error signature without line/position numbers
    return re.sub(r"\d+", "#", e)


INSTR = ("Repair it with small literal edits, NOT a full rewrite.\n"
         "First write a section that starts with the line `CAUSES:` with exactly one short line per error, naming the exact "
         "wrong token or line and what it should be. Then output ONLY edits, each in exactly this format:\n\n"
         "FILE: <file name as listed>\n<<<<<<< SEARCH\n<exact current lines, copied verbatim without the line-number prefix>\n"
         "=======\n<replacement lines>\n>>>>>>> REPLACE\n\n"
         "Rules: SEARCH must match the current file and should be unique; keep each edit to a few lines "
         "(include just enough context to be unique); use several edits for several places. To create a missing file "
         "(for example one that an import refers to), give the new file name in FILE: with an empty SEARCH section and its "
         "whole content as the replacement. Do not output the full answer again.")
