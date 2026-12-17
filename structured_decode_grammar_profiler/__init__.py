"""Structured Decode Grammar Profiler: FSM/CFG token-mask and dead-end profiler."""
from .core import (
    GrammarProfileError,
    GrammarProfileReport,
    GrammarSpec,
    StateProfile,
    profile_grammar,
)

__version__ = "0.1.0"
__all__ = [
    "GrammarProfileError",
    "GrammarProfileReport",
    "GrammarSpec",
    "StateProfile",
    "profile_grammar",
]
