# SPDX-License-Identifier: MIT
"""ContextStack backend for llama.cpp's `llama-server` (OpenAI-compatible HTTP API).

The context is rendered as ONE chat, always in this order:

    system = [base text, never edited] + [compacted index] + [recent notes]
    then the messages of the open frames, outermost first

`push()` opens a frame at the end, `pop(result)` closes the top frame and hands `result` to its parent frame (or,
for a top-level frame, stores it as a note). Only the END of the rendered token sequence ever changes between calls,
so llama-server's prompt cache (`cache_prompt`, on by default) keeps the common prefix: a call costs only its new tokens.
The one exception is compaction, which rewrites the notes region once (the base text stays cached).

Every call records how many prompt tokens the server evaluated and how many came from its cache (`stack.stats`).
"""
from __future__ import annotations

import copy
import json
import time
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass, field
from typing import Callable, List, Optional, Sequence, Tuple

Message = dict          # {"role": "system" | "user" | "assistant", "content": str}
Note = Tuple[str, str]  # (name, text)

DEFAULT_PARAMS = dict(  # model-card sampling for Qwen-family instruct mode, thinking off
    temperature=0.7, top_p=0.8, top_k=20, min_p=0.0, presence_penalty=1.5, repeat_penalty=1.0,
    chat_template_kwargs={"enable_thinking": False},
)
SUMMARIZE_DEFAULT = ("Write a note for later work, at most 200 tokens: exact file paths, exported names with their exact "
                     "signatures, entity/table/property names and key decisions of your answer above. No code blocks.")


@dataclass
class CallStats:
    tag: str
    prompt_tokens: int      # tokens in the rendered prompt
    evaluated: int          # tokens the server had to process (not in its cache)
    cached: int             # tokens reused from the prompt cache
    generated: int
    prompt_s: float
    gen_s: float
    finish: Optional[str]
    error: Optional[str] = None


@dataclass
class Frame:
    name: str
    messages: List[Message] = field(default_factory=list)


class ServerError(RuntimeError):
    pass


class LlamaServerClient:
    """Minimal JSON client. Replace `post` in tests to run without a server."""

    def __init__(self, url: str = "http://127.0.0.1:8080", timeout: float = 3600):
        self.url, self.timeout = url.rstrip("/"), timeout

    def post(self, path: str, body: dict) -> dict:
        req = urllib.request.Request(self.url + path, data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:   # e.g. exceed_context_size_error
            raise ServerError(e.read().decode(errors="replace")[:500]) from e


Compactor = Callable[["LlamaServerStack", str, Sequence[Note]], str]
"""compactor(stack, current_index, old_notes) -> new index text"""


class LlamaServerStack:
    def __init__(self, system: str = "", url: str = "http://127.0.0.1:8080", *, params: Optional[dict] = None,
                 client: Optional[LlamaServerClient] = None, compactor: Optional[Compactor] = None,
                 note_budget: int = 5500, keep_recent: int = 5, max_context: Optional[int] = None):
        self.system = system                    # immutable base (knowledge base, conventions)
        self.index = ""                         # compacted notes
        self.notes: List[Note] = []             # recent notes, verbatim
        self.frames: List[Frame] = []
        self.client = client or LlamaServerClient(url)
        self.params = dict(DEFAULT_PARAMS, **(params or {}))
        self.compactor, self.note_budget, self.keep_recent = compactor, note_budget, keep_recent
        self.max_context = max_context
        self.stats: List[CallStats] = []
        self.compactions: List[dict] = []
        self.last_rounds: List[List[str]] = []

    # ------------------------------------------------------------------ stack operations
    def push(self, text: Optional[str] = None, name: Optional[str] = None, role: str = "user") -> "LlamaServerStack":
        """Open a frame at the end of the context, optionally starting with a message."""
        self.frames.append(Frame(name or f"frame{len(self.frames)}"))
        if text is not None:
            self.append(text, role)
        return self

    def append(self, text: str, role: str = "user") -> "LlamaServerStack":
        """Add a message to the top frame (opens an anonymous frame if none is open)."""
        if not self.frames:
            self.push()
        self.frames[-1].messages.append({"role": role, "content": text})
        return self

    def pop(self, result: Optional[str] = None, role: str = "user") -> Frame:
        """Close the top frame. `result` goes to the parent frame as a message, or becomes a note at top level."""
        if not self.frames:
            raise IndexError("pop from an empty stack")
        frame = self.frames.pop()
        if result is not None:
            if self.frames:
                self.frames[-1].messages.append({"role": role, "content": result})
            else:
                self.add_note(frame.name, result)
        return frame

    @property
    def depth(self) -> int:
        return len(self.frames)

    # ------------------------------------------------------------------ notes
    def add_note(self, name: str, text: str) -> None:
        self.notes.append((name, text.strip()))
        self.maybe_compact()

    def notes_text(self) -> str:
        return "\n\n".join(f"### {n}\n{t}" for n, t in self.notes)

    def maybe_compact(self) -> bool:
        """Fold all but the most recent notes into the index when the notes exceed the budget."""
        if self.compactor is None or len(self.notes) <= self.keep_recent:
            return False
        if self.count_tokens(self.notes_text()) <= self.note_budget:
            return False
        t0, n0 = time.time(), len(self.stats)
        old, keep = self.notes[:-self.keep_recent], self.notes[-self.keep_recent:]
        before = self.count_tokens(self.index + "\n\n" + self.notes_text())
        self.index = self.compactor(self, self.index, old).strip()
        self.notes = keep
        self.compactions.append(dict(folded=len(old), tokens_before=before,
                                     tokens_after=self.count_tokens(self.index + "\n\n" + self.notes_text()),
                                     seconds=round(time.time() - t0, 2), calls=len(self.stats) - n0))
        return True

    # ------------------------------------------------------------------ rendering and generation
    def render(self) -> List[Message]:
        sys_ = self.system
        if self.index:
            sys_ += "\n\n## Index of earlier work (compacted)\n" + self.index
        if self.notes:
            sys_ += "\n\n## Notes from earlier work\n" + self.notes_text()
        return [{"role": "system", "content": sys_}] + [m for f in self.frames for m in f.messages]

    def count_tokens(self, text_or_messages) -> int:
        """Tokens of a string, or of a chat rendered with the server's own template."""
        if isinstance(text_or_messages, str):
            if not text_or_messages:
                return 0
            return len(self.client.post("/tokenize", {"content": text_or_messages})["tokens"])
        prompt = self.client.post("/apply-template", {"messages": text_or_messages,
                                                       "chat_template_kwargs": self.params.get("chat_template_kwargs", {})})["prompt"]
        return len(self.client.post("/tokenize", {"content": prompt})["tokens"])

    def complete(self, messages: List[Message], max_new_tokens: int = 4096, stop: Optional[Sequence[str]] = None,
                 tag: str = "") -> str:
        """One chat completion over explicit messages (does not touch the stack)."""
        body = dict(self.params, messages=messages, max_tokens=max_new_tokens, cache_prompt=True)
        if stop:
            body["stop"] = list(stop)
        try:
            r = self.client.post("/v1/chat/completions", body)
        except ServerError as e:
            self.stats.append(CallStats(tag, 0, 0, 0, 0, 0.0, 0.0, "error", str(e)))
            raise
        t, u = r.get("timings", {}), r.get("usage", {})
        prompt_tokens = u.get("prompt_tokens", 0)
        evaluated = t.get("prompt_n", prompt_tokens)
        self.stats.append(CallStats(tag, prompt_tokens, evaluated, prompt_tokens - evaluated, t.get("predicted_n", 0),
                                    t.get("prompt_ms", 0) / 1000, t.get("predicted_ms", 0) / 1000,
                                    r["choices"][0].get("finish_reason")))
        return r["choices"][0]["message"].get("content") or ""

    def generate(self, max_new_tokens: int = 4096, stop: Optional[Sequence[str]] = None, tag: str = "") -> str:
        """Generate the next assistant message from the whole stack and append it to the top frame."""
        text = self.complete(self.render(), max_new_tokens, stop, tag or (self.frames[-1].name if self.frames else ""))
        self.append(text, role="assistant")
        return text

    def call(self, prompt: str, summarize: Optional[str] = SUMMARIZE_DEFAULT, name: Optional[str] = None,
             max_new_tokens: int = 4096, summary_tokens: int = 350,
             check: Optional[Callable[[str], List[str]]] = None, max_repairs: int = 3,
             feedback: Optional[Callable[[List[str]], str]] = None) -> Tuple[str, Optional[str]]:
        """push(prompt) -> generate -> [repair loop] -> [ask for a short summary] -> pop(summary). Returns (answer, summary).

        With `check(answer) -> errors`, each failed answer is repaired in a sub-frame (failed answer + errors) that is popped
        afterwards, so the job frame finally holds only the prompt and the last answer: failed attempts never reach the notes.
        `self.last_rounds` holds the attempts' error lists."""
        self.push(prompt, name=name)
        answer = self.generate(max_new_tokens)
        self.last_rounds = []
        feedback = feedback or default_feedback
        while check is not None:
            errors = check(answer)
            self.last_rounds.append(errors)
            if not errors or len(self.last_rounds) > max_repairs:
                break
            self.push(feedback(errors), name=(name or "job") + ":repair")
            fixed = self.complete(self.render(), max_new_tokens, tag=(name or "") + ":repair")
            self.pop()
            self.frames[-1].messages[-1] = {"role": "assistant", "content": fixed}   # tail edit: only the answer changes
            answer = fixed
        summary = None
        if summarize:
            self.append(summarize)
            summary = self.generate(summary_tokens, tag=(name or "") + ":summary").strip()
        self.pop(summary)
        return answer, summary

    # ------------------------------------------------------------------ persistence
    def state(self) -> dict:
        return dict(system=self.system, index=self.index, notes=[list(n) for n in self.notes],
                    frames=[asdict(f) for f in self.frames])

    def save(self, path: str) -> None:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self.state(), f, ensure_ascii=False, indent=1)

    @classmethod
    def load(cls, path: str, **kwargs) -> "LlamaServerStack":
        with open(path, encoding="utf-8") as f:
            s = json.load(f)
        st = cls(s["system"], **kwargs)
        st.index, st.notes = s["index"], [tuple(n) for n in s["notes"]]
        st.frames = [Frame(f["name"], f["messages"]) for f in s["frames"]]
        return st

    def fork(self) -> "LlamaServerStack":
        """An independent copy sharing the client (the server cache still helps: same prefix)."""
        other = copy.copy(self)
        other.notes, other.frames = list(self.notes), copy.deepcopy(self.frames)
        other.stats, other.compactions = [], []
        return other

    # ------------------------------------------------------------------ reporting
    def totals(self) -> dict:
        s = self.stats
        prompt = sum(c.prompt_tokens for c in s)
        return dict(calls=len(s), prompt_tokens=prompt, evaluated=sum(c.evaluated for c in s),
                    cached=sum(c.cached for c in s), cache_hit=round(sum(c.cached for c in s) / prompt, 3) if prompt else 0.0,
                    generated=sum(c.generated for c in s),
                    gen_tps=round(sum(c.generated for c in s) / max(sum(c.gen_s for c in s), 1e-9), 2),
                    errors=sum(c.finish == "error" for c in s), compactions=len(self.compactions))


def default_feedback(errors: List[str]) -> str:
    return ("An automatic checker (compiler / validator) reported these problems with your answer:\n- " + "\n- ".join(errors) +
            "\n\nFix them and output the complete corrected answer again in the same format.")


def llm_compactor(max_tokens: int = 3000, target_tokens: int = 1800) -> Compactor:
    """Compaction by the model itself: merge the old index and notes into one index (lossy above `max_tokens`)."""
    ask = (f"Merge the existing index and the older notes below into ONE compact index for later work, at most {target_tokens} "
           "tokens. Group by module. For every file keep its exact relative path, exported names with exact signatures, "
           "property and method names and key decisions. Output only the index.")

    def compact(stack: LlamaServerStack, index: str, old: Sequence[Note]) -> str:
        body = "Existing index:\n" + (index or "(empty)") + "\n\nOlder notes:\n" + "\n\n".join(f"### {n}\n{t}" for n, t in old)
        return stack.complete([{"role": "system", "content": stack.system}, {"role": "user", "content": body + "\n\n" + ask}],
                              max_tokens, tag="compact")
    return compact
