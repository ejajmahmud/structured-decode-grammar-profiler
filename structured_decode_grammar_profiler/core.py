"""Profiles constrained decoding grammars for dead-end states, jump-forward steps, and mask latency."""
import time
from collections import deque
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Set, Tuple


class GrammarProfileError(ValueError):
    """Raised when grammar specification or vocabulary is invalid."""


@dataclass(frozen=True)
class GrammarSpec:
    """Finite-state grammar representation over token strings."""

    start_state: str
    accept_states: Tuple[str, ...]
    transitions: Dict[str, Dict[str, str]]


@dataclass(frozen=True)
class StateProfile:
    """Mask density and reachability profile for an individual grammar state."""

    state: str
    valid_token_count: int
    vocab_coverage_ratio: float
    is_reachable: bool
    can_reach_accept: bool
    is_deterministic_jump: bool
    mask_build_us: float


@dataclass(frozen=True)
class GrammarProfileReport:
    """Comprehensive constrained-decoding grammar efficiency and safety report."""

    total_states: int
    vocab_size: int
    reachable_states: Tuple[str, ...]
    unreachable_states: Tuple[str, ...]
    dead_end_states: Tuple[str, ...]
    jump_forward_states: Tuple[str, ...]
    jump_forward_ratio: float
    avg_branching_factor: float
    avg_vocab_coverage: float
    avg_mask_build_us: float
    state_profiles: Tuple[StateProfile, ...]


def _collect_all_states(spec: GrammarSpec) -> Set[str]:
    states: Set[str] = {spec.start_state}
    states.update(spec.accept_states)
    for src, edges in spec.transitions.items():
        states.add(src)
        for dst in edges.values():
            states.add(dst)
    return states


def _forward_bfs(spec: GrammarSpec) -> Set[str]:
    visited: Set[str] = {spec.start_state}
    q: deque = deque([spec.start_state])
    while q:
        cur = q.popleft()
        for dst in spec.transitions.get(cur, {}).values():
            if dst not in visited:
                visited.add(dst)
                q.append(dst)
    return visited


def _reverse_bfs(spec: GrammarSpec) -> Set[str]:
    rev: Dict[str, List[str]] = {}
    for src, edges in spec.transitions.items():
        for dst in edges.values():
            rev.setdefault(dst, []).append(src)
    co_reach: Set[str] = set(spec.accept_states)
    q: deque = deque(spec.accept_states)
    while q:
        cur = q.popleft()
        for prev in rev.get(cur, []):
            if prev not in co_reach:
                co_reach.add(prev)
                q.append(prev)
    return co_reach


def profile_grammar(
    spec: GrammarSpec,
    vocab: Sequence[str],
    mask_iterations: int = 200,
) -> GrammarProfileReport:
    """Compile token masks per state and profile reachability, dead-ends, and mask latency."""
    if not spec.start_state or not spec.start_state.strip():
        raise GrammarProfileError("start_state must be non-empty.")
    if not spec.accept_states:
        raise GrammarProfileError("At least one accept_state is required.")
    if not vocab:
        raise GrammarProfileError("vocab must be non-empty.")
    if mask_iterations <= 0:
        raise GrammarProfileError("mask_iterations must be positive.")

    vocab_index: Dict[str, int] = {}
    for idx, tok in enumerate(vocab):
        if tok not in vocab_index:
            vocab_index[tok] = idx
    vocab_size = len(vocab_index)

    all_states = sorted(_collect_all_states(spec))
    reachable = _forward_bfs(spec)
    co_reachable = _reverse_bfs(spec)
    accept_set = set(spec.accept_states)

    unreachable = tuple(s for s in all_states if s not in reachable)
    dead_ends = tuple(
        s for s in all_states if s in reachable and s not in co_reachable
    )

    profiles: List[StateProfile] = []
    jump_states: List[str] = []
    active_non_accept = 0

    for state in all_states:
        edges = spec.transitions.get(state, {})
        valid_ids = [vocab_index[tok] for tok in edges.keys() if tok in vocab_index]

        t0 = time.perf_counter()
        for _ in range(mask_iterations):
            mask_bits = 0
            for tid in valid_ids:
                mask_bits |= 1 << tid
            _ = mask_bits
        elapsed_us = ((time.perf_counter() - t0) * 1_000_000.0) / mask_iterations

        valid_cnt = len(valid_ids)
        is_jump = (state in reachable) and (state not in accept_set) and (valid_cnt == 1)
        if state in reachable and state not in accept_set:
            active_non_accept += 1
        if is_jump:
            jump_states.append(state)

        profiles.append(
            StateProfile(
                state=state,
                valid_token_count=valid_cnt,
                vocab_coverage_ratio=round(valid_cnt / vocab_size, 4),
                is_reachable=state in reachable,
                can_reach_accept=state in co_reachable,
                is_deterministic_jump=is_jump,
                mask_build_us=round(elapsed_us, 4),
            )
        )

    non_accept_profiles = [p for p in profiles if p.is_reachable and p.state not in accept_set]
    avg_branch = (
        sum(p.valid_token_count for p in non_accept_profiles) / len(non_accept_profiles)
        if non_accept_profiles
        else 0.0
    )
    avg_cov = (
        sum(p.vocab_coverage_ratio for p in non_accept_profiles) / len(non_accept_profiles)
        if non_accept_profiles
        else 0.0
    )
    avg_us = sum(p.mask_build_us for p in profiles) / len(profiles) if profiles else 0.0
    jump_ratio = len(jump_states) / active_non_accept if active_non_accept > 0 else 0.0

    return GrammarProfileReport(
        total_states=len(all_states),
        vocab_size=vocab_size,
        reachable_states=tuple(sorted(reachable)),
        unreachable_states=unreachable,
        dead_end_states=dead_ends,
        jump_forward_states=tuple(jump_states),
        jump_forward_ratio=round(jump_ratio, 4),
        avg_branching_factor=round(avg_branch, 4),
        avg_vocab_coverage=round(avg_cov, 4),
        avg_mask_build_us=round(avg_us, 4),
        state_profiles=tuple(profiles),
    )
