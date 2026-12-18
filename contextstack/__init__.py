"""contextstack: use an LLM's context like a call stack (push / pop) instead of an append-only log."""
from .core import ContextStack, Frame

__all__ = ["ContextStack", "Frame"]
__version__ = "0.1.0"
