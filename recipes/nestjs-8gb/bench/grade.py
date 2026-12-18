# SPDX-License-Identifier: MIT
"""Grading. Normal jobs: the objective checker. Dependent jobs: the new answer is compiled TOGETHER with the model's own
earlier final answers; only errors in the new file count, and redefining an earlier entity/service/helper instead of
importing it is an error."""
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "checkers"))
from check import check  # noqa: E402

from jobs import CHECK_KIND, DEP, NEW  # noqa: E402

TS_BLOCK = re.compile(r"```(?:ts|typescript)[^\n]*\n([\s\S]*?)```")
REDEFINES = (r"@Entity\(|class\s+UsersService\b|class\s+(CreateUserDto|PaginationDto|AllExceptionsFilter)\b|"
             r"function\s+(getOrSet|countBooksByAuthor|ok|err|map)\b|const\s+(getOrSet|ok|err|map)\s*=|type\s+Result\b")
OWN = {"D1-book-stats": "countBooksByAuthor"}          # the function a job is asked to write is not a redefinition


def as_file(md, name):
    """An earlier answer as checker input; unlabelled ts blocks are merged into the default file `name`."""
    labelled = (re.search(r"([\w./-]+\.ts)\b[^\n]*\n```(?:ts|typescript)", md)
                or re.search(r"```(?:ts|typescript)[^\n]*\n\s*//\s*[\w./-]+\.ts\s*\n", md))
    if labelled:
        return md
    return f"{name}\n```ts\n" + "\n".join(TS_BLOCK.findall(md)) + "```\n"


def grade(job, answer, finals):
    """-> {"status": "ok" | "errors" | "n/a", "errors": [...]}"""
    if job in NEW:
        return check(answer, "ts")
    if job not in DEP:
        kind = CHECK_KIND.get(job[:2])
        return check(answer, kind) if kind else {"status": "n/a", "errors": []}
    _, fname, deps = DEP[job][:3]
    extra = DEP[job][3] if len(DEP[job]) > 3 else None
    parts = [as_file(finals.get(j, ""), default) for j, default in deps]
    res = check("\n\n".join(parts + [answer]), "ts")
    errs = [e for e in res["errors"] if e.startswith(fname)]
    if not TS_BLOCK.search(answer):
        errs.append("no ```ts code block found")
    own = OWN.get(job)
    body = re.sub(r"function\s+" + own + r"\b", "", answer) if own else answer
    if re.search(REDEFINES, body) or (extra and re.search(extra, answer)):
        errs.append("redefines an earlier entity/service/helper instead of importing it")
    return {"status": "errors" if errs else "ok", "errors": errs[:15]}
