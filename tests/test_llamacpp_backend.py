# SPDX-License-Identifier: MIT
"""LlamaServerStack against a fake llama-server (no model, no network): stack semantics, end-only edits, cache stats,
notes and compaction, persistence. Run: python -m pytest tests/test_llamacpp_backend.py"""
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from contextstack.backends.llamacpp import LlamaServerStack, ServerError, llm_compactor  # noqa: E402
from contextstack.compact.dts_index import CodeIndex, dts_compactor, extract_files, fallback_declarations  # noqa: E402


class FakeServer:
    """Imitates llama-server: one slot whose KV cache holds the last prompt; tokens = whitespace-separated words."""

    def __init__(self, n_ctx=10_000, replies=None):
        self.cache, self.n_ctx, self.requests = [], n_ctx, []
        self.replies = list(replies or [])

    @staticmethod
    def render(messages):
        return " ".join(f"<{m['role']}> {m['content']}" for m in messages).split()

    def post(self, path, body):
        if path == "/tokenize":
            return {"tokens": body["content"].split()}
        if path == "/apply-template":
            return {"prompt": " ".join(self.render(body["messages"]))}
        assert path == "/v1/chat/completions"
        self.requests.append(body)
        toks = self.render(body["messages"])
        if len(toks) > self.n_ctx:
            raise ServerError(json.dumps({"error": {"type": "exceed_context_size_error"}}))
        common = 0
        for a, b in zip(self.cache, toks):
            if a != b:
                break
            common += 1
        self.cache = toks
        reply = self.replies.pop(0) if self.replies else f"reply{len(self.requests)}"
        return {"choices": [{"message": {"content": reply}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": len(toks)},
                "timings": {"prompt_n": len(toks) - common, "predicted_n": len(reply.split()), "prompt_ms": 1, "predicted_ms": 1}}


def make(system="KB " * 50, **kw):
    srv = FakeServer(**{k: kw.pop(k) for k in ("n_ctx", "replies") if k in kw})
    st = LlamaServerStack(system, **kw)
    st.client = srv
    return st, srv


def test_push_pop_nesting_and_return_values():
    st, _ = make()
    st.push("job A", name="A")
    st.push("sub-task", name="A.1")
    assert st.depth == 2
    st.pop("sub result")                       # goes to the parent frame
    assert st.frames[-1].messages[-1] == {"role": "user", "content": "sub result"}
    st.pop("A summary")                        # top level -> note
    assert st.depth == 0 and st.notes == [("A", "A summary")]
    assert "### A\nA summary" in st.render()[0]["content"]
    with pytest.raises(IndexError):
        st.pop()


def test_generate_appends_and_reuses_prefix_cache():
    st, srv = make()
    st.push("first job", name="j1")
    st.generate()
    first = st.stats[-1]
    assert first.cached == 0 and first.evaluated == first.prompt_tokens
    st.append("follow-up")
    st.generate()
    second = st.stats[-1]
    # only the tail (previous reply + follow-up) is new; the base text and job prompt come from the cache
    assert second.cached >= first.prompt_tokens
    assert second.evaluated < 10
    assert st.frames[-1].messages[-1]["role"] == "assistant"


def test_pop_keeps_base_cached_for_next_job():
    st, srv = make()
    st.call("job one", name="one", summarize="summarize please")
    st.call("job two", name="two", summarize=None)
    s = st.stats[-1]
    kb_tokens = len(("<system> " + st.system).split())
    # the knowledge base is reused from the cache; only the new note and the new job are evaluated
    assert s.cached >= kb_tokens
    assert s.evaluated <= s.prompt_tokens - kb_tokens
    assert st.notes[0][0] == "one"


def test_call_returns_answer_and_summary():
    st, _ = make(replies=["the answer", "the note"])
    answer, note = st.call("do it", name="job")
    assert (answer, note) == ("the answer", "the note")
    assert st.notes == [("job", "the note")] and st.depth == 0


def test_call_repairs_in_subframes_and_keeps_only_final_answer():
    st, srv = make(replies=["bad v1", "bad v2", "good v3", "the note"])
    check = lambda a: [] if a.startswith("good") else [f"error in {a}"]  # noqa: E731
    answer, note = st.call("job", name="j", check=check)
    assert answer == "good v3" and note == "the note"
    assert st.last_rounds == [["error in bad v1"], ["error in bad v2"], []]
    # the second repair saw the first fix, never the original failed attempt's errors twice
    second_repair = srv.requests[2]["messages"]
    assert second_repair[-2] == {"role": "assistant", "content": "bad v2"}
    assert "error in bad v2" in second_repair[-1]["content"]
    # the summary request saw only the prompt and the final answer
    summary_req = srv.requests[3]["messages"]
    assert [m["content"] for m in summary_req[1:3]] == ["job", "good v3"]
    assert not any("bad" in m["content"] for m in summary_req)


def test_call_stops_after_max_repairs():
    st, _ = make(replies=["bad"] * 5)
    answer, _ = st.call("job", name="j", summarize=None, check=lambda a: ["still bad"], max_repairs=2)
    assert len(st.last_rounds) == 3 and st.depth == 0


def test_compaction_folds_old_notes_and_keeps_recent():
    calls = []

    def fake_compactor(stack, index, old):
        calls.append([n for n, _ in old])
        return (index + " " if index else "") + "INDEX(" + ",".join(n for n, _ in old) + ")"

    st, _ = make(compactor=fake_compactor, note_budget=30, keep_recent=2)
    for i in range(8):
        st.add_note(f"n{i}", "word " * 6)
    assert calls, "compaction should have run"
    assert len(st.notes) <= 3 and st.notes[-1][0] == "n7"
    assert st.index.startswith("INDEX(n0")
    assert "Index of earlier work" in st.render()[0]["content"]
    assert st.compactions and st.compactions[0]["tokens_after"] < st.compactions[0]["tokens_before"]


def test_llm_compactor_uses_model_without_touching_frames():
    st, srv = make(replies=["merged index"], note_budget=5, keep_recent=1)
    st.compactor = llm_compactor()
    st.push("open job", name="open")
    st.add_note("a", "alpha beta gamma delta")
    st.add_note("b", "epsilon zeta eta theta")
    assert st.index == "merged index"
    assert st.frames[-1].messages == [{"role": "user", "content": "open job"}]
    assert srv.requests[-1]["messages"][0]["content"] == st.system


def test_context_overflow_is_recorded():
    st, _ = make(n_ctx=60)
    st.push("x " * 100)
    with pytest.raises(ServerError):
        st.generate()
    assert st.stats[-1].finish == "error" and st.totals()["errors"] == 1


def test_save_load_and_fork(tmp_path):
    st, _ = make()
    st.call("job", name="j", summarize="sum")
    st.push("open", name="o")
    p = tmp_path / "s.json"
    st.save(str(p))
    st2 = LlamaServerStack.load(str(p))
    assert st2.render() == st.render()
    f = st.fork()
    f.append("only in fork")
    assert st.render() != f.render() and st.depth == f.depth


# ---------------------------------------------------------------- code index (no compiler needed)
ANSWER = """Here are the files.

users.service.ts
```ts
import { Injectable } from '@nestjs/common';
export interface User { id: number; email: string }
export class UsersService {
  findOne(id: number): User { throw new Error(); }
}
```

dto/create-user.dto.ts
```ts
export class CreateUserDto { email!: string; name!: string }
```
"""


def test_extract_files_keeps_exact_paths():
    files = extract_files(ANSWER)
    assert [p for p, _ in files] == ["users.service.ts", "dto/create-user.dto.ts"]
    unnamed = extract_files("```ts\nexport const a = 1;\n```", default_name="job.ts")
    assert unnamed[0][0] == "job.ts"


def test_fallback_declarations():
    d = fallback_declarations("export function f(a: number): string {\n  return '';\n}\nconst x = 1;\nexport const y = () => 2;")
    assert "export function f(a: number): string" in d and "const x" not in d and "export const y" in d


def test_code_index_file_tree_and_two_levels():
    idx = CodeIndex(full=1, use_compiler=False)
    idx.register("02-users", ANSWER, intent="users module")
    idx.register("05-cache", "cache.ts\n```ts\nexport async function getOrSet<T>(key: string, ttl: number, load: () => Promise<T>): Promise<T> {}\n```")
    assert idx.render() == ""                     # nothing folded yet: the notes still carry these modules
    idx.fold(["02-users", "05-cache"])
    text = idx.render()
    assert "- dto/create-user.dto.ts  (02-users)" in text and "- cache.ts  (05-cache)" in text
    # most recent module in full, the other as names only
    assert "export async function getOrSet<T>" in text
    assert "exports: CreateUserDto, User, UsersService" in text
    # a prompt that mentions UsersService brings the users module back to full declarations
    assert idx.touch("wrap the UsersService in a facade") == ["02-users"]
    text = idx.render()
    assert "export class UsersService" in text and "exports: getOrSet" in text


def test_dts_compactor_takes_intent_from_notes():
    idx = CodeIndex(use_compiler=False)
    idx.register("02-users", ANSWER)
    comp = dts_compactor(idx)
    idx.register("06-later", "x.ts\n```ts\nexport const x = 1;\n```")
    out = comp(None, "", [("02-users", "**Note:**\n users CRUD with in-memory store"), ("04-sql", "keyset pagination index")])
    assert "### 02-users - Note: users CRUD" in out and "### 04-sql - keyset pagination index" in out
    assert "06-later" not in out                  # not folded yet
