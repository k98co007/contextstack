"""Stack-shaped context management on top of a Hugging Face causal LM.

The usual chat loop treats the context as a log: every turn is appended and
nothing ever leaves.  ``ContextStack`` treats it as a call stack:

* ``push(text)``  opens a frame.  The current KV-cache length is remembered.
* tokens produced inside the frame (prompt, reasoning, tool output) are
  appended as usual.
* ``pop(result)`` closes the frame.  The KV cache is cut back to the length
  it had at ``push`` and only ``result`` (a short return value) is appended.

Because everything before the frame is byte-for-byte unchanged, nothing has
to be recomputed: popping costs a cache truncation plus a prefill of the
return value.  After ``pop`` the model's state is *exactly* the state it
would have had if it had only ever seen ``prefix + result`` (verified in the
tests), so discarded work cannot leak into later steps.

Caches that cannot be truncated (sliding-window layers, recurrent/SSM
layers in hybrid models) fall back to a snapshot taken at ``push`` time.
"""
from __future__ import annotations

import copy
import inspect
from dataclasses import dataclass, field
from typing import Callable, List, Optional, Sequence

import torch
from transformers import DynamicCache


@dataclass
class Frame:
    name: str
    start: int                      # committed length when the frame was pushed
    snapshot: Optional[DynamicCache] = None   # only for non-croppable caches
    peak: int = 0                   # largest length reached inside the frame


@dataclass
class Stats:
    prefill_tokens: int = 0         # tokens run through the model (compute)
    generated_tokens: int = 0
    pops: int = 0
    max_len: int = 0


class ContextStack:
    """Push/pop context manager for a causal LM.

    Parameters
    ----------
    model:  a transformers causal LM.
    encode: text -> list[int].  Segments are encoded separately and
            concatenated, so the token sequence is always prefix-stable.
    decode: list[int] -> text (only needed for ``generate``).
    """

    def __init__(self, model, encode: Callable[[str], List[int]] | None = None,
                 decode: Callable[[Sequence[int]], str] | None = None,
                 eos_token_id: int | None = None):
        self.model = model.eval()
        self.encode = encode
        self.decode = decode
        self.eos_token_id = eos_token_id
        self.cache = DynamicCache(config=model.config)
        self.tokens: List[int] = []
        self.frames: List[Frame] = []
        self.stats = Stats()
        self._last_logits: Optional[torch.Tensor] = None
        params = inspect.signature(model.forward).parameters
        self._cache_kw = "cache" if "cache" in params else "past_key_values"

    # ------------------------------------------------------------------ basics
    @property
    def depth(self) -> int:
        return len(self.frames)

    def __len__(self) -> int:
        return len(self.tokens)

    def _crop(self, drop: int, new_len: int) -> None:
        # transformers >= 5.2x: crop(-n) removes n tokens; older: crop(max_length)
        if "tokens_to_remove" in inspect.signature(self.cache.crop).parameters:
            self.cache.crop(-drop)
        else:
            self.cache.crop(new_len)

    def _croppable(self) -> bool:
        layers = getattr(self.cache, "layers", None)
        if not layers:
            return True
        return all(getattr(l, "is_croppable", True) and not getattr(l, "is_sliding", False)
                   for l in layers)

    @torch.no_grad()
    def append_ids(self, ids: Sequence[int]) -> torch.Tensor:
        """Prefill ``ids`` on top of the current state; returns last logits."""
        if not ids:
            return self._last_logits
        x = torch.tensor([list(ids)], dtype=torch.long, device=self.model.device)
        out = self.model(input_ids=x, use_cache=True, **{self._cache_kw: self.cache})
        self.tokens.extend(int(i) for i in ids)
        self.stats.prefill_tokens += len(ids)
        self._touch()
        self._last_logits = out.logits[0, -1].float()
        return self._last_logits

    def append(self, text: str) -> torch.Tensor:
        return self.append_ids(self.encode(text))

    def _touch(self):
        n = len(self.tokens)
        self.stats.max_len = max(self.stats.max_len, n)
        for f in self.frames:
            f.peak = max(f.peak, n)

    # -------------------------------------------------------------- push / pop
    def push(self, text: str | Sequence[int] = "", name: str = "") -> Frame:
        """Open a frame. ``text`` (e.g. the sub-task prompt) goes *inside* it."""
        if self._last_logits is None and self.tokens == []:
            raise RuntimeError("append a base prompt before the first push")
        snap = None if self._croppable() else copy.deepcopy(self.cache)
        frame = Frame(name=name or f"frame{self.depth}", start=len(self.tokens),
                      snapshot=snap, peak=len(self.tokens))
        frame._logits = self._last_logits          # state to restore on pop
        self.frames.append(frame)
        if isinstance(text, str):
            if text:
                self.append(text)
        else:
            self.append_ids(text)
        return frame

    def pop(self, result: str | Sequence[int] = "") -> Frame:
        """Close the top frame, keep only ``result`` from it."""
        if not self.frames:
            raise RuntimeError("pop on empty stack")
        frame = self.frames.pop()
        drop = len(self.tokens) - frame.start
        if frame.snapshot is not None:
            self.cache = frame.snapshot
        elif drop:
            self._crop(drop, frame.start)
        del self.tokens[frame.start:]
        self._last_logits = frame._logits
        self.stats.pops += 1
        if isinstance(result, str):
            if result:
                self.append(result)
        else:
            self.append_ids(result)
        return frame

    def rollback(self) -> Frame:
        """Abort the top frame and keep nothing from it."""
        return self.pop("")

    # -------------------------------------------------------------- generation
    @torch.no_grad()
    def generate(self, max_new_tokens: int = 128, stop: Sequence[str] = (),
                 temperature: float = 0.0) -> str:
        """Greedy/temperature sampling that writes into the current frame."""
        assert self._last_logits is not None, "nothing to continue from"
        out_ids: List[int] = []
        logits = self._last_logits
        for _ in range(max_new_tokens):
            if temperature > 0:
                nxt = int(torch.multinomial(torch.softmax(logits / temperature, -1), 1))
            else:
                nxt = int(torch.argmax(logits))
            if self.eos_token_id is not None and nxt == self.eos_token_id:
                break
            out_ids.append(nxt)
            logits = self.append_ids([nxt])
            self.stats.prefill_tokens -= 1
            self.stats.generated_tokens += 1
            if stop and self.decode is not None:
                text = self.decode(out_ids)
                if any(s in text for s in stop):
                    break
        return self.decode(out_ids) if self.decode else out_ids

    # ------------------------------------------------------- persist / fork
    def save(self, path) -> None:
        """Persist the committed state (tokens + KV) so a *new session* can start
        from it without re-reading the shared prefix (KB, skills, system prompt)."""
        if self.frames:
            raise RuntimeError("save only at depth 0")
        torch.save({"tokens": self.tokens, "cache": self.cache,
                    "logits": self._last_logits}, path)

    @classmethod
    def load(cls, model, path, **kw) -> "ContextStack":
        st = torch.load(path, weights_only=False, map_location=model.device)
        cs = cls(model, **kw)
        cs.tokens, cs.cache, cs._last_logits = list(st["tokens"]), st["cache"], st["logits"]
        return cs

    def fork(self) -> "ContextStack":
        """In-memory copy of the committed state (an independent new session)."""
        if self.frames:
            raise RuntimeError("fork only at depth 0")
        cs = ContextStack(self.model, self.encode, self.decode, self.eos_token_id)
        cs.tokens, cs.cache, cs._last_logits = list(self.tokens), copy.deepcopy(self.cache), self._last_logits
        return cs

    # --------------------------------------------------------------- context
    def call(self, prompt: str, summarize: Callable[[str], str] | None = None,
             **gen_kwargs) -> str:
        """push(prompt) -> generate -> pop(summary).  Returns the full answer."""
        self.push(prompt)
        answer = self.generate(**gen_kwargs)
        self.pop(summarize(answer) if summarize else answer)
        return answer
