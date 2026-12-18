"""Correctness tests on tiny randomly-initialised models (no download needed)."""
import torch
import pytest
from transformers import LlamaConfig, LlamaForCausalLM, DynamicCache

from contextstack import ContextStack

torch.manual_seed(0)
V = 256


def tiny_llama():
    cfg = LlamaConfig(vocab_size=V, hidden_size=64, intermediate_size=128,
                      num_hidden_layers=2, num_attention_heads=4, num_key_value_heads=2,
                      max_position_embeddings=1024)
    return LlamaForCausalLM(cfg).eval()


def fresh_logits(model, ids):
    with torch.no_grad():
        return model(input_ids=torch.tensor([ids])).logits[0, -1].float()


def rnd(n):
    return torch.randint(0, V, (n,)).tolist()


@pytest.fixture(scope="module")
def model():
    return tiny_llama()


def test_pop_equals_fresh_prefill(model):
    """After pop(result) the state equals a fresh run on prefix+result."""
    base, sub, work, result = rnd(20), rnd(10), rnd(50), rnd(5)
    cs = ContextStack(model)
    cs.append_ids(base)
    cs.push(sub)
    cs.append_ids(work)
    logits = cs.pop(result) and cs._last_logits
    assert cs.tokens == base + result
    assert cs.cache.get_seq_length() == len(base) + len(result)
    torch.testing.assert_close(logits, fresh_logits(model, base + result), atol=1e-4, rtol=1e-4)


def test_nested_frames(model):
    base = rnd(16)
    cs = ContextStack(model)
    cs.append_ids(base)
    cs.push(rnd(8)); cs.append_ids(rnd(30))
    r_inner = rnd(4)
    cs.push(rnd(8)); cs.append_ids(rnd(30)); cs.pop(r_inner)
    after_inner = list(cs.tokens)
    cs.append_ids(rnd(10))
    r_outer = rnd(3)
    cs.pop(r_outer)
    assert cs.depth == 0
    assert cs.tokens == base + r_outer
    torch.testing.assert_close(cs._last_logits, fresh_logits(model, base + r_outer), atol=1e-4, rtol=1e-4)
    assert len(after_inner) < 16 + 8 + 30 + 8 + 30


def test_rollback_leaves_no_trace(model):
    """An aborted frame must not influence later tokens (cf. rollback-consistency attacks)."""
    base, follow = rnd(20), rnd(7)
    cs = ContextStack(model)
    cs.append_ids(base)
    before = cs._last_logits.clone()
    cs.push(rnd(40)); cs.append_ids(rnd(40))
    cs.rollback()
    torch.testing.assert_close(cs._last_logits, before)
    cs.append_ids(follow)
    torch.testing.assert_close(cs._last_logits, fresh_logits(model, base + follow), atol=1e-4, rtol=1e-4)


def test_repeated_similar_tasks_stay_flat(model):
    """N similar tasks: log grows O(N*task), stack stays O(base + N*result)."""
    base = rnd(32)
    log = ContextStack(model); log.append_ids(base)
    stk = ContextStack(model); stk.append_ids(base)
    for _ in range(10):
        task, work, res = rnd(16), rnd(64), rnd(4)
        log.append_ids(task + work + res)
        stk.push(task); stk.append_ids(work); stk.pop(res)
    assert len(log) == 32 + 10 * 84
    assert len(stk) == 32 + 10 * 4


def test_sliding_window_uses_snapshot():
    """Non-croppable caches (sliding window) fall back to snapshots and stay exact."""
    from transformers import MistralConfig, MistralForCausalLM
    cfg = MistralConfig(vocab_size=V, hidden_size=64, intermediate_size=128,
                        num_hidden_layers=2, num_attention_heads=4, num_key_value_heads=2,
                        sliding_window=24, max_position_embeddings=1024)
    m = MistralForCausalLM(cfg).eval()
    base, res = rnd(30), rnd(5)
    cs = ContextStack(m)
    cs.append_ids(base)
    cs.push(rnd(10)); cs.append_ids(rnd(40))
    if cs.frames[-1].snapshot is None:
        pytest.skip("this transformers version exposes a croppable cache for sliding window")
    cs.pop(res)
    torch.testing.assert_close(cs._last_logits, fresh_logits(m, base + res), atol=1e-4, rtol=1e-4)


def test_save_load_new_session_is_exact(model, tmp_path):
    """A new session loaded from a saved KB prefix behaves like a fresh prefill of it."""
    kb, job = rnd(64), rnd(12)
    cs = ContextStack(model); cs.append_ids(kb)
    cs.save(tmp_path / "kb.pt")
    new = ContextStack.load(model, tmp_path / "kb.pt")
    new.append_ids(job)
    assert new.stats.prefill_tokens == len(job)
    torch.testing.assert_close(new._last_logits, fresh_logits(model, kb + job), atol=1e-4, rtol=1e-4)
    f = cs.fork(); f.append_ids(job)
    torch.testing.assert_close(f._last_logits, new._last_logits, atol=1e-5, rtol=1e-5)
