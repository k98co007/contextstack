# SPDX-License-Identifier: MIT
"""Python entry point for the checkers.

    check(markdown, kind="auto") -> {"status": "ok" | "errors" | "n/a", "kind": ..., "errors": [...]}

kinds: ts (strict tsc with real typings), liquibase-yaml, liquibase-xml, opensearch-json, json, auto.
ts / YAML / JSON run in Node (`check.js`, run `npm install` in this folder once); Liquibase XML is checked here (stdlib only).
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
FENCE = re.compile(r"```([\w-]*)[^\n]*\n([\s\S]*?)```")
LB_NS = "http://www.liquibase.org/xml/ns/dbchangelog"
LB_CHANGES = {"createTable", "addColumn", "addForeignKeyConstraint", "createIndex", "addUniqueConstraint", "addNotNullConstraint",
              "dropTable", "dropColumn", "dropIndex", "dropForeignKeyConstraint", "sql", "sqlFile", "renameColumn", "renameTable",
              "modifyDataType", "addPrimaryKey", "addDefaultValue", "createSequence", "insert", "update", "delete", "tagDatabase",
              "addAutoIncrement", "dropNotNullConstraint", "dropUniqueConstraint", "createView", "dropView", "loadData",
              "dropPrimaryKey", "dropDefaultValue", "dropSequence", "output", "empty", "stop"}
LB_META = {"comment", "rollback", "preConditions", "validCheckSum"}


def liquibase_xml(markdown: str) -> list:
    blocks = [c for lang, c in FENCE.findall(markdown) if lang.lower() == "xml"]
    if not blocks:
        return ["no ```xml block found"]
    errors = []
    for b in blocks:
        try:
            root = ET.fromstring(b.strip())
        except ET.ParseError as e:
            errors.append(f"XML: {e}")
            continue
        tag = lambda el: el.tag.split("}")[-1]  # noqa: E731
        if tag(root) != "databaseChangeLog":
            errors.append("root element must be <databaseChangeLog>")
            continue
        if not root.tag.startswith("{" + LB_NS):
            errors.append(f"databaseChangeLog must use the namespace {LB_NS}")
        for i, cs in enumerate(el for el in root if tag(el) == "changeSet"):
            if not cs.get("id") or not cs.get("author"):
                errors.append(f"changeSet[{i}]: id and author attributes are required")
            changes = [el for el in cs if tag(el) not in LB_META]
            if not changes:
                errors.append(f"changeSet[{i}]: no changes")
            for ch in changes:
                if tag(ch) not in LB_CHANGES:
                    errors.append(f"changeSet[{i}]: unknown change type <{tag(ch)}>")
                elif tag(ch) in ("createTable", "addColumn"):
                    if not ch.get("tableName"):
                        errors.append(f"changeSet[{i}].{tag(ch)}: tableName required")
                    cols = [c for c in ch if tag(c) == "column"]
                    if not cols or any(not c.get("name") or not c.get("type") for c in cols):
                        errors.append(f"changeSet[{i}].{tag(ch)}: every <column> needs name and type")
    return errors[:15]


def check(markdown: str, kind: str = "auto", node: str = "node") -> dict:
    if kind == "auto" and not re.search(r"```(ts|typescript|tsx|ya?ml|json)\b", markdown) and re.search(r"```xml\b", markdown):
        kind = "liquibase-xml"
    if kind == "liquibase-xml":
        errs = liquibase_xml(markdown)
        return {"status": "errors" if errs else "ok", "kind": kind, "errors": errs}
    with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8") as f:
        f.write(markdown)
        path = f.name
    try:
        r = subprocess.run([node, os.path.join(HERE, "check.js"), kind, path], capture_output=True, text=True,
                           encoding="utf-8", cwd=HERE, timeout=300)
    finally:
        os.unlink(path)
    if r.returncode != 0:
        raise RuntimeError("checker failed (did you run `npm install` in checkers/?): " + r.stderr[-500:])
    return json.loads(r.stdout)


if __name__ == "__main__":
    import sys
    md = open(sys.argv[2] if len(sys.argv) > 2 else sys.argv[1], encoding="utf-8").read()
    print(json.dumps(check(md, sys.argv[1] if len(sys.argv) > 2 else "auto"), ensure_ascii=False))
