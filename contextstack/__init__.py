"""contextstack: use an LLM's context like a call stack (push / pop) instead of an append-only log.

Two backends:
  * contextstack.ContextStack            - HF transformers (needs torch), imported lazily
  * contextstack.backends.LlamaServerStack - llama.cpp llama-server over HTTP (no torch needed)
"""

__all__ = ["ContextStack", "Frame"]
__version__ = "0.1.0"


def __getattr__(name):
    # Import the torch-based core only when it is used, so the llama-server
    # backend works in an environment without torch.
    if name in ("ContextStack", "Frame"):
        from . import core
        return getattr(core, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
