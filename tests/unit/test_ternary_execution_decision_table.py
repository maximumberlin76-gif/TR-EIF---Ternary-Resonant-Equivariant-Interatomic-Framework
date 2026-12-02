
"""Exhaustive unit decision table for balanced-ternary execution eligibility.

Qualify all retained/requested state pairs under four execution guards,
then exercise retained active-neutral pending targets with held and eligible
exits. Vector checks compare independently executed nodes with the vector
operator, including mixed guards and pending-target precedence.
"""

from __future__ import annotations

from dataclasses import FrozenInstanceError
from itertools import product

import pytest

from tr_eif.ternary import (
    TernaryExecutionGuard,
    TernaryExecutionState,
    TernaryExecutionVector,
    TernaryState,
    execute_ternary_step,
    execute_ternary_vector_step,
    is_direct_opposite_transition,
)


STATES = (
    TernaryState.NEGATIVE,
    TernaryState.NEUTRAL,
    TernaryState.POSITIVE,
)
POLARITIES = (TernaryState.NEGATIVE, TernaryState.POSITIVE)
GUARDS = (
    ("unrestricted", TernaryExecutionGuard.unrestricted()),
    ("hold", TernaryExecutionGuard.hold()),
    ("neutral_entry_only", TernaryExecutionGuard.neutral_entry_only()),
    ("neutral_exit_only", TernaryExecutionGuard.neutral_exit_only()),
)


def _reference_decision(retained, requested, guard):
    """Independent eligibility truth table for one requested target."""
    opposite = (int(retained) * int(requested) == -1)
    target = TernaryState.NEUTRAL if opposite else requested
    pending = requested if opposite else None
    enters = retained is not TernaryState.NEUTRAL and target is TernaryState.NEUTRAL
    leaves = retained is TernaryState.NEUTRAL and target is not TernaryState.NEUTRAL
    authorized = (
        (not enters or guard.allow_neutral_entry)
        and (not leaves or guard.allow_neutral_exit)
    )
    return authorized, target, pending


@pytest.mark.parametrize("guard_name,guard", GUARDS)
@pytest.mark.parametrize("retained", STATES)
@pytest.mark.parametrize("requested", STATES)
def test_requested_state_guard_decision_table(
    retained: TernaryState,
    requested: TernaryState,
    guard_name: str,
    guard: TernaryExecutionGuard,
) -> None:
    """Every one of the 36 state-pair/guard cases follows its declared route."""
    assert guard_name
    previous = TernaryExecutionState(retained_state=retained)
    committed, target, pending = _reference_decision(retained, requested, guard)

    step = execute_ternary_step(previous, requested, guard)

    assert step.previous is previous
    assert step.committed is committed
    assert previous.retained_state is retained
    assert previous.pending_target is None
    if not committed:
        assert step.route is None
        assert step.current is previous
        return

    assert step.route is not None
    assert step.route.transition.source is retained
    assert step.route.transition.target is target
    assert step.route.executed_state is target
    assert step.route.pending_target is pending
    assert step.current.retained_state is target
    assert step.current.pending_target is pending
    assert step.current.has_pending_target is (pending is not None)
    assert not is_direct_opposite_transition(retained, target)
    if int(retained) * int(requested) == -1:
        assert step.current.retained_state is TernaryState.NEUTRAL
        assert step.current.pending_target is requested


@pytest.mark.parametrize("pending", POLARITIES)
@pytest.mark.parametrize("guard_name,guard", GUARDS)
@pytest.mark.parametrize("request_mode", ("none", "same", "conflict"))
def test_pending_state_request_precedence(
    pending: TernaryState,
    guard_name: str,
    guard: TernaryExecutionGuard,
    request_mode: str,
) -> None:
    """An existing pending target cannot be overwritten by a new request."""
    assert guard_name
    state = TernaryExecutionState(
        retained_state=TernaryState.NEUTRAL,
        pending_target=pending,
    )
    requested = {
        "none": None,
        "same": pending,
        "conflict": TernaryState(-int(pending)),
    }[request_mode]

    if request_mode == "conflict":
        with pytest.raises(ValueError, match="pending target"):
            execute_ternary_step(state, requested, guard)
        assert state.pending_target is pending
        assert state.retained_state is TernaryState.NEUTRAL
        return

    result = execute_ternary_step(state, requested, guard)
    assert result.previous is state
    if not guard.allow_neutral_exit:
        assert not result.committed
        assert result.route is None
        assert result.current is state
    else:
        assert result.committed
        assert result.route is not None
        assert result.route.transition.source is TernaryState.NEUTRAL
        assert result.route.transition.target is pending
        assert result.current.retained_state is pending
        assert result.current.pending_target is None
    assert state.retained_state is TernaryState.NEUTRAL
    assert state.pending_target is pending


@pytest.mark.parametrize("polarity", POLARITIES)
def test_repeated_neutral_hold_preserves_pending_until_separate_commit(
    polarity: TernaryState,
) -> None:
    """Held neutral state retains the pending polarity for multiple attempts."""
    initial = TernaryExecutionState(retained_state=polarity)
    opposite = TernaryState(-int(polarity))
    first = execute_ternary_step(
        initial, opposite, TernaryExecutionGuard.neutral_entry_only()
    )
    assert first.committed
    assert first.current.retained_state is TernaryState.NEUTRAL
    assert first.current.pending_target is opposite
    held = first.current
    for _ in range(5):
        result = execute_ternary_step(held, guard=TernaryExecutionGuard.hold())
        assert not result.committed
        assert result.route is None
        assert result.current is held
        assert held.pending_target is opposite
    final = execute_ternary_step(held, guard=TernaryExecutionGuard.neutral_exit_only())
    assert final.committed
    assert final.current.retained_state is opposite
    assert final.current.pending_target is None
    assert final.previous is held


@pytest.mark.parametrize("retained", STATES)
def test_target_is_required_without_pending_state(retained: TernaryState) -> None:
    with pytest.raises(ValueError, match="required"):
        execute_ternary_step(TernaryExecutionState(retained_state=retained))


@pytest.mark.parametrize("value,error", (
    (True, TypeError),
    (False, TypeError),
    (-2, ValueError),
    (2, ValueError),
    (0.5, TypeError),
    ("0", TypeError),
))
def test_invalid_target_cannot_commit(value, error) -> None:
    initial = TernaryExecutionState(retained_state=TernaryState.NEGATIVE)
    with pytest.raises(error):
        execute_ternary_step(initial, requested_target=value)
    assert initial.retained_state is TernaryState.NEGATIVE
    assert initial.pending_target is None


@pytest.mark.parametrize("retained", POLARITIES)
@pytest.mark.parametrize("pending", POLARITIES)
def test_pending_requires_retained_active_neutral(retained, pending) -> None:
    with pytest.raises(ValueError, match="active neutral"):
        TernaryExecutionState(retained_state=retained, pending_target=pending)


@pytest.mark.parametrize("field,value", (
    ("allow_neutral_entry", 1),
    ("allow_neutral_exit", None),
))
def test_execution_guard_rejects_nonboolean_flags(field, value) -> None:
    params = {"allow_neutral_entry": True, "allow_neutral_exit": True}
    params[field] = value
    with pytest.raises(TypeError):
        TernaryExecutionGuard(**params)


def test_retained_state_and_guard_records_are_immutable() -> None:
    state = TernaryExecutionState(retained_state=TernaryState.NEUTRAL)
    guard = TernaryExecutionGuard.hold()
    with pytest.raises(FrozenInstanceError):
        state.retained_state = TernaryState.POSITIVE
    with pytest.raises(FrozenInstanceError):
        guard.allow_neutral_exit = True


@pytest.mark.parametrize("enabled", tuple(product((False, True), repeat=4)))
def test_vector_guard_decisions_match_independent_scalar_steps(enabled) -> None:
    """A blocked node cannot block a different eligible node's transition."""
    initial = TernaryExecutionVector.from_retained_states((
        TernaryState.NEGATIVE,
        TernaryState.POSITIVE,
        TernaryState.NEUTRAL,
        TernaryState.NEUTRAL,
    ))
    targets = (
        TernaryState.POSITIVE,
        TernaryState.NEGATIVE,
        TernaryState.NEGATIVE,
        TernaryState.POSITIVE,
    )
    guards = tuple(
        TernaryExecutionGuard.unrestricted()
        if allow else TernaryExecutionGuard.hold()
        for allow in enabled
    )
    scalar = tuple(
        execute_ternary_step(state, target, guard)
        for state, target, guard in zip(initial.states, targets, guards, strict=True)
    )
    result = execute_ternary_vector_step(initial, targets, guards)
    assert result.previous is initial
    assert result.node_steps == scalar
    assert result.current.states == tuple(step.current for step in scalar)
    assert result.committed_count == sum(step.committed for step in scalar)
    assert result.held_count == len(scalar) - result.committed_count
    assert initial.retained_states == (
        TernaryState.NEGATIVE,
        TernaryState.POSITIVE,
        TernaryState.NEUTRAL,
        TernaryState.NEUTRAL,
    )
    for node in result.node_steps:
        if node.route is not None:
            assert not is_direct_opposite_transition(
                node.route.transition.source, node.route.transition.target,
            )


def test_vector_mixed_pending_requires_requests_for_nonpending_nodes() -> None:
    """Implicit pending execution cannot supply new requests on other nodes."""
    state = TernaryExecutionVector(states=(
        TernaryExecutionState(TernaryState.NEUTRAL, TernaryState.POSITIVE),
        TernaryExecutionState(TernaryState.NEGATIVE),
    ))
    with pytest.raises(ValueError, match="Every node"):
        execute_ternary_vector_step(state)
    result = execute_ternary_vector_step(
        state,
        requested_targets=(TernaryState.POSITIVE, TernaryState.POSITIVE),
        guards=(
            TernaryExecutionGuard.hold(),
            TernaryExecutionGuard.neutral_entry_only(),
        ),
    )
    assert result.committed_count == 1
    assert result.held_count == 1
    assert result.current.states[0] == state.states[0]
    assert result.current.states[1].retained_state is TernaryState.NEUTRAL
    assert result.current.states[1].pending_target is TernaryState.POSITIVE


def test_vector_pending_conflict_aborts_request() -> None:
    state = TernaryExecutionVector(states=(
        TernaryExecutionState(TernaryState.NEUTRAL, TernaryState.POSITIVE),
        TernaryExecutionState(TernaryState.NEGATIVE),
    ))
    with pytest.raises(ValueError, match="pending target"):
        execute_ternary_vector_step(
            state,
            requested_targets=(TernaryState.NEGATIVE, TernaryState.POSITIVE),
        )
    assert state.states[0].pending_target is TernaryState.POSITIVE
    assert state.states[1].retained_state is TernaryState.NEGATIVE
