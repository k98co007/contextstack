# SPDX-License-Identifier: MIT
"""Code-index compaction: replace old notes with facts taken from the code the model actually wrote.

For each finished job ("module") the index keeps:
  * its files with their exact relative paths (a file tree: wrong import paths were the main error left in long sessions),
  * the TypeScript declarations of those files (exported names and exact signatures), emitted by the TypeScript
    compiler when Node + `typescript` are available, otherwise a regex fallback over `export` lines,
  * one intent line (taken from the model's own note).

Two levels keep the index bounded in very long sessions: the `full` most recently used modules show their full
declarations, every other module shows only its export names. A module counts as "used" when it is registered or
when its export names or file names appear in a new prompt (`touch`). Only modules whose notes were folded
(`fold`, done by the compactor) are rendered: the others are still present as verbatim notes.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

FENCE = re.compile(r"```([\w-]*)[^\n]*\n([\s\S]*?)```")
PATH_BEFORE = re.compile(r"([\w./-]+\.tsx?)\b")
PATH_INSIDE = re.compile(r"^\s*//\s*([\w./-]+\.tsx?)\s*$", re.M)
EXPORT = re.compile(r"^export\s+(?:declare\s+)?(?:default\s+)?(?:abstract\s+)?(?:async\s+)?(class|function|interface|type|const|let|enum)\s+(\w+)", re.M)
EMIT_JS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "emit_dts.js")


def extract_files(markdown: str, default_name: str = "unnamed.ts") -> List[Tuple[str, str]]:
    """```ts blocks of an answer -> [(relative path, code)]; the path is the line before the fence or a `// path` comment."""
    files = []
    for m in FENCE.finditer(markdown):
        if m.group(1).lower() not in ("ts", "typescript", "tsx"):
            continue
        before = [l for l in markdown[max(0, m.start() - 200):m.start()].split("\n") if l.strip()]
        pm = PATH_BEFORE.search(before[-1]) if before else None
        inner = PATH_INSIDE.search(m.group(2))
        path = pm.group(1) if pm else inner.group(1) if inner else None
        if path is None:
            path = default_name if not files else default_name.replace(".ts", f"{len(files)}.ts")
        files.append((path[2:] if path.startswith("./") else path, m.group(2)))
    return files


def declarations(files: Sequence[Tuple[str, str]], ts_dir: Optional[str] = None, node: str = "node") -> Optional[Dict[str, str]]:
    """{path: .d.ts text} via the TypeScript compiler, or None when Node/typescript are not available."""
    if not files or shutil.which(node) is None:
        return None
    env = dict(os.environ, CONTEXTSTACK_TS_DIR=ts_dir or os.environ.get("CONTEXTSTACK_TS_DIR", os.getcwd()))
    try:
        r = subprocess.run([node, EMIT_JS], input=json.dumps([{"path": p, "code": c} for p, c in files]),
                           capture_output=True, text=True, encoding="utf-8", env=env, timeout=120)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if r.returncode != 0:
        return None
    return json.loads(r.stdout)


def fallback_declarations(code: str) -> str:
    """Signature heads of exported declarations (no compiler): `export class X`, `export function f(a: T): R` ..."""
    out = []
    for line in code.splitlines():
        s = line.rstrip()
        if not s.startswith("export "):
            continue
        if re.match(r"export\s+(const|let)\b", s):
            s = re.sub(r"\s*=(?!>).*$", "", s)                 # drop the initializer, keep `export const x: T`
        else:
            s = re.sub(r"\s*\{[^{}]*\}?\s*;?\s*$", "", s)     # drop a trailing body / opening brace
        out.append(s)
    return "\n".join(out)


def one_line(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[*`#]", "", text or "")).strip()


@dataclass
class Module:
    name: str
    files: Dict[str, str] = field(default_factory=dict)    # path -> declarations
    intent: str = ""
    last_used: int = 0
    folded: bool = False        # only folded modules are rendered; recent ones are still in the verbatim notes

    @property
    def exports(self) -> List[str]:
        return sorted({m.group(2) for d in self.files.values() for m in EXPORT.finditer(d)})


class CodeIndex:
    def __init__(self, full: int = 8, ts_dir: Optional[str] = None, use_compiler: bool = True):
        self.modules: Dict[str, Module] = {}
        self.full, self.ts_dir, self.use_compiler = full, ts_dir, use_compiler
        self.clock = 0

    def register(self, name: str, answer: str, intent: str = "") -> Module:
        """Record the final answer of a finished job."""
        self.clock += 1
        safe = re.sub(r"[^\w.-]", "-", name)
        files = extract_files(answer, default_name=safe + ".ts")
        decl = declarations(files, self.ts_dir) if self.use_compiler else None
        mod = self.modules.get(name) or Module(name)
        mod.files = {p: (decl or {}).get(p) or fallback_declarations(c) for p, c in files}
        mod.intent = one_line(intent) or mod.intent
        mod.last_used = self.clock
        self.modules[name] = mod
        return mod

    def set_intent(self, name: str, intent: str) -> None:
        mod = self.modules.setdefault(name, Module(name))
        mod.intent = one_line(intent)

    def touch(self, text: str) -> List[str]:
        """Mark modules whose export names or file names occur in `text` as recently used."""
        self.clock += 1
        hit = []
        for mod in self.modules.values():
            stems = {os.path.splitext(os.path.basename(p))[0] for p in mod.files}
            if any(re.search(rf"\b{re.escape(w)}\b", text) for w in list(mod.exports) + list(stems)):
                mod.last_used = self.clock
                hit.append(mod.name)
        return hit

    def fold(self, names) -> None:
        for n in names:
            self.modules.setdefault(n, Module(n)).folded = True

    def file_tree(self) -> str:
        rows = sorted((p, m.name) for m in self.modules.values() if m.folded for p in m.files)
        return "\n".join(f"- {p}  ({n})" for p, n in rows)

    def render(self) -> str:
        mods = [m for m in self.modules.values() if m.folded]
        if not mods:
            return ""
        recent = sorted(mods, key=lambda m: -m.last_used)[:self.full]
        recent_names = {m.name for m in recent}
        parts = ["Files written so far (exact relative paths; import with './' + path without .ts):", self.file_tree() or "(none)"]
        for mod in mods:
            head = f"### {mod.name}" + (f" - {mod.intent}" if mod.intent else "")
            if not mod.files:
                parts.append(head)
            elif mod.name in recent_names:
                decl = "\n".join(f"// {p}\n{d}" for p, d in mod.files.items())
                parts.append(f"{head}\n```ts\n{decl}\n```")
            else:
                parts.append(f"{head}\nexports: {', '.join(mod.exports) or '(none)'}  files: {', '.join(mod.files)}")
        return "\n\n".join(parts)


def dts_compactor(index: CodeIndex, intent_chars: int = 240):
    """Compactor for LlamaServerStack: old notes only contribute their intent line; facts come from `index`."""
    def compact(stack, current_index: str, old_notes) -> str:
        for name, text in old_notes:
            if name not in index.modules or not index.modules[name].intent:
                index.set_intent(name, text[:intent_chars * 2])
                index.modules[name].intent = index.modules[name].intent[:intent_chars]
        index.fold([n for n, _ in old_notes])
        return index.render()
    return compact
