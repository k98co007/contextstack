# SPDX-License-Identifier: MIT
"""Build the shared knowledge base (KB) that sits at the bottom of the context stack.

    python kb/build_kb.py [--out kb/kb.txt] [--max-chars 60000]

KB = team conventions (conventions.md) + short reference notes (notes/*.md) + official documentation pages,
downloaded here from the projects' own repositories (they are not shipped with this recipe; each keeps its own licence:
TypeORM and NestJS docs MIT, OpenSearch documentation and the Liquibase test harness Apache-2.0).

~60k characters is ~15.5k tokens with the Qwen tokenizer. The KB is read once per server start and then served from the
prompt cache, so its size costs time only on the first call; keep it well under half of the context window.
"""
from __future__ import annotations

import argparse
import os
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
RAW = "https://raw.githubusercontent.com/{repo}/{ref}/{path}"
# (repo, branch, path) - official docs for the libraries the jobs use. Pin `ref` to a commit for byte-identical KBs.
DOCS = [
    ("typeorm/typeorm", "master", "apps/website/docs/relations/6-relations-faq.md"),
    ("typeorm/typeorm", "master", "apps/website/docs/working-with-entity-manager/2-working-with-repository.md"),
    ("typeorm/typeorm", "master", "apps/website/docs/guides/1-active-record-data-mapper.md"),
    ("typeorm/typeorm", "master", "apps/website/docs/query-runner.md"),
    ("typeorm/typeorm", "master", "apps/website/docs/data-source/1-data-source.md"),
    ("nestjs/docs.nestjs.com", "master", "content/microservices/pipes.md"),
    ("nestjs/docs.nestjs.com", "master", "content/data/overview.md"),
    ("nestjs/docs.nestjs.com", "master", "content/fundamentals/lazy-loading-modules.md"),
    ("opensearch-project/documentation-website", "main", "_query-dsl/term-vs-full-text.md"),
    ("opensearch-project/documentation-website", "main", "_query-dsl/full-text/index.md"),
    ("opensearch-project/documentation-website", "main", "_mappings/supported-field-types/string.md"),
    ("opensearch-project/documentation-website", "main", "_mappings/mapping-parameters/copy-to.md"),
    ("opensearch-project/documentation-website", "main", "_mappings/mapping-parameters/normalizer.md"),
    ("liquibase/liquibase-test-harness", "main",
     "src/main/resources/liquibase/harness/change/changelogs/postgresql/createTableWithNumericColumn.xml"),
    ("nestjs/docs.nestjs.com", "master", "content/recipes/router-module.md"),
    ("opensearch-project/documentation-website", "main", "_mappings/mapping-parameters/store.md"),
    ("nestjs/docs.nestjs.com", "master", "content/faq/nest-vs-fastify-express-hono.md"),
]


def fetch(repo: str, ref: str, path: str) -> str:
    with urllib.request.urlopen(RAW.format(repo=repo, ref=ref, path=path), timeout=60) as r:
        return r.read().decode("utf-8", errors="replace")


def build(max_chars: int = 60000, docs=DOCS) -> str:
    read = lambda p: open(os.path.join(HERE, p), encoding="utf-8").read().strip()  # noqa: E731
    out = read("conventions.md") + "\n\n## Reference notes\n\n"
    out += "\n\n".join(read(os.path.join("notes", n)) for n in ("redis.md", "liquibase.md", "git.md"))
    out += "\n\n## Documentation excerpts\n"
    for repo, ref, path in docs:
        try:
            text = fetch(repo, ref, path)
        except OSError as e:
            print(f"skip {repo}/{path}: {e}")
            continue
        if len(out) + len(text) >= max_chars:
            continue
        out += f"\n### {path.rsplit('/', 1)[-1]} ({repo})\n{text}\n"
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(HERE, "kb.txt"))
    ap.add_argument("--max-chars", type=int, default=60000)
    a = ap.parse_args()
    kb = build(a.max_chars)
    with open(a.out, "w", encoding="utf-8") as f:
        f.write(kb)
    print(f"{a.out}: {len(kb)} chars")
