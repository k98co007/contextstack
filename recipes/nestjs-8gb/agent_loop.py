# SPDX-License-Identifier: MIT
"""A minimal NestJS coding agent on a local llama-server, using the context stack.

    python agent_loop.py jobs.txt            # one job per paragraph (blank-line separated)
    python agent_loop.py                     # interactive: type a job, end with an empty line

Per job: push the job frame -> answer -> compile/validate -> repair in sub-frames (<= 3) -> short note -> pop.
The knowledge base stays first and is never edited (always served from the prompt cache); notes are appended after it and
compacted into a code index (exact file tree + TypeScript declarations) when they grow past the budget.
Final answers are written to ./out/<job>.md.
"""
from __future__ import annotations

import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", ".."))           # repository root (contextstack package)
sys.path.insert(0, os.path.join(HERE, "checkers"))

from contextstack.backends.llamacpp import LlamaServerStack  # noqa: E402
from contextstack.compact.dts_index import CodeIndex, dts_compactor  # noqa: E402
from check import check  # noqa: E402

URL = os.environ.get("LLAMA_URL", "http://127.0.0.1:8080")
NOTE_ASK = ("Job done. Write a note for later jobs, at most 200 tokens: the exact relative file paths, exported "
            "classes/functions with their exact signatures, entity/table/column names and key decisions of your final answer "
            "above. No code blocks.")


def make_checker():
    def run(answer: str):
        r = check(answer, "auto")
        return r["errors"] if r["status"] == "errors" else []
    return run


def interactive_jobs():
    """Read jobs from stdin: lines until an empty line; an empty job (or EOF) ends the session."""
    while True:
        lines = []
        try:
            while True:
                line = input("> " if not lines else ". ")
                if not line.strip():
                    break
                lines.append(line)
        except EOFError:
            pass
        if not lines:
            return
        yield "\n".join(lines)


def main():
    kb_path = os.path.join(HERE, "kb", "kb.txt")
    if not os.path.exists(kb_path):
        sys.exit("kb/kb.txt not found: run `python kb/build_kb.py` first")
    kb = open(kb_path, encoding="utf-8").read()
    index = CodeIndex(full=8, ts_dir=os.path.join(HERE, "checkers"))
    stack = LlamaServerStack(kb, URL, compactor=dts_compactor(index), note_budget=5500, keep_recent=5)
    os.makedirs("out", exist_ok=True)

    if len(sys.argv) > 1:
        jobs = [j.strip() for j in re.split(r"\n\s*\n", open(sys.argv[1], encoding="utf-8").read()) if j.strip()]
    else:
        jobs = interactive_jobs()

    checker = make_checker()
    for n, job in enumerate(jobs, 1):
        name = f"job{n:03d}"
        index.touch(job)                                   # modules this job mentions get full declarations in the index
        answer, note = stack.call(job, summarize=NOTE_ASK, name=name, check=checker)
        index.register(name, answer, intent=(note or "")[:240])
        with open(os.path.join("out", name + ".md"), "w", encoding="utf-8") as f:
            f.write(answer)
        s = stack.stats[-1]
        print(f"\n=== {name}: {'ok' if not stack.last_rounds or not stack.last_rounds[-1] else 'errors remain'} "
              f"after {len(stack.last_rounds) - 1} repair(s); context {s.prompt_tokens} tokens, {s.cached} cached ===\n")
        print(answer)
    print(stack.totals())


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
