"""Restart periodic coupled MD at every boundary of a fixed multirate schedule.

The test checkpoint carries the dynamic state, initial polarity and next operation.
The model, feature channels and schedule are fixed by this module.
"""

import json
import os
import subprocess
import sys
from dataclasses import asdict
from pathlib import Path

import pytest

from tr_eif.configuration import parse_atomic_configuration
from tr_eif.energy import (
    ConservativeForceEvaluator,
    CoordinateDifferentiation,
    LinearInvariantEnergyFunctional,
    ReferenceEnergyModel,
)
from tr_eif.equivariant import (
    NodeFeatures,
    NodeFeatureVector,
    RadialMessageOperator,
    TernaryConditioning,
)
from tr_eif.md import MolecularDynamicsState
from tr_eif.md.coupled_execution import CoupledMolecularDynamicsState, execute_coupled_md_step
from tr_eif.observables import TraceRecord, TraceSequence, trace_sequence_to_json_bytes
from tr_eif.resonance import PhaseDynamicsParameters, ResonanceState
from tr_eif.ternary import (
    ResonanceProjection,
    TernaryExecutionGuard,
    TernaryExecutionState,
    TernaryExecutionVector,
    TernaryState,
    TernaryTargetThresholds,
)

NEG, ZERO, POS = TernaryState.NEGATIVE, TernaryState.NEUTRAL, TernaryState.POSITIVE
ENTER = TernaryExecutionGuard.neutral_entry_only()
HOLD = TernaryExecutionGuard.hold()
EXIT = TernaryExecutionGuard.neutral_exit_only()
GUARDS = {
    3: (ENTER, ENTER),
    4: (HOLD, HOLD),
    5: (EXIT, HOLD),
    6: (HOLD, EXIT),
    7: (ENTER, ENTER),
    8: (HOLD, HOLD),
    9: (HOLD, HOLD),
    10: (HOLD, EXIT),
    11: (EXIT, HOLD),
}
MODEL = ReferenceEnergyModel(
    RadialMessageOperator(distance_scale=2),
    TernaryConditioning(negative_scale=-2, neutral_scale=0.5, positive_scale=3),
    LinearInvariantEnergyFunctional(weights=(1, 0.5, -0.5)),
)
FEATURES = NodeFeatureVector((NodeFeatures((2,)), NodeFeatures((-3,))))
FORCE = ConservativeForceEvaluator(CoordinateDifferentiation(step=1e-5))
PARAMETERS = PhaseDynamicsParameters(coupling=(0.3, 0.15), phase_lag=(0.2, -0.1))


def _initial(start):
    config = parse_atomic_configuration(
        dict(
            species=("A", "B"),
            positions=((0, 0, 0), (7, 0, 0)),
            cell=((8, 2, 0), (0, 9, 1), (0, 0, 10)),
            periodic=(True,) * 3,
        )
    )
    md = MolecularDynamicsState(
        config, ((0.11, -0.07, 0.04), (-0.035, 0.1, -0.04)), (2, 3), step=7, time=0.25
    )
    return CoupledMolecularDynamicsState(
        md,
        ResonanceState((0, 0), (-1, 1)),
        TernaryExecutionVector.from_retained_states((start, start)),
        resonance_time=1.5,
        resonance_step_count=11,
        ternary_event_count=3,
    )


def _schedule():
    for n in range(1, 13):
        yield n, "phase"
        if n in GUARDS:
            yield n, "event"
        if n % 3 != 1:
            yield n, "motion"


PLAN = tuple(_schedule())


def _run(state, start, cursor, stop=None):
    steps = []
    for n, operation in PLAN[cursor:stop]:
        if operation == "phase":
            options = dict(phase_parameters=PARAMETERS, phase_time_step=0.5)
        elif operation == "event":
            options = dict(
                ternary_event=True,
                projection=ResonanceProjection(start, -0.5 * start),
                thresholds=TernaryTargetThresholds(-0.12, 0.12),
                guards=GUARDS[n],
            )
        else:
            options = dict(mechanical_time_step=1 / 256)
        step = execute_coupled_md_step(
            state, model=MODEL, force_evaluator=FORCE, base_features=FEATURES, cutoff=3.2, **options
        )
        steps.append(step)
        state = step.current
    return tuple(steps)


def _encode(data):
    return json.dumps(data, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()


def _checkpoint(start, cursor, state):
    return _encode(dict(start=start, cursor=cursor, state=asdict(state)))


def _restore(payload):
    saved = json.loads(payload)
    data = saved["state"]
    md, resonance = data["md_state"], data["resonance_state"]
    nodes = data["ternary_execution"]["states"]
    state = CoupledMolecularDynamicsState(
        MolecularDynamicsState(
            parse_atomic_configuration(md["configuration"]),
            tuple(map(tuple, md["velocities"])),
            tuple(md["masses"]),
            md["step"],
            md["time"],
        ),
        ResonanceState(tuple(resonance["phases"]), tuple(resonance["frequencies"])),
        TernaryExecutionVector(
            tuple(TernaryExecutionState(s["retained_state"], s["pending_target"]) for s in nodes)
        ),
        data["resonance_time"],
        data["resonance_step_count"],
        data["ternary_event_count"],
    )
    return state, TernaryState(saved["start"]), saved["cursor"]


def _trace(steps):
    records = []
    for step in steps:
        if step.mechanical_update is not None:
            current = step.current
            records.append(
                TraceRecord(
                    current.md_state.step,
                    current.md_state.time,
                    current.ternary_execution,
                    step.energy_after_mechanics,
                    step.mechanical_update.forces_after,
                )
            )
    return trace_sequence_to_json_bytes(TraceSequence(tuple(records)))


@pytest.fixture(scope="module", params=(NEG, POS))
def reference(request):
    start = request.param
    steps = _run(_initial(start), start, 0)
    for (_, operation), step in zip(PLAN, steps, strict=True):
        a, b = step.previous, step.current
        assert b.md_state.step == a.md_state.step + (operation == "motion")
        assert b.resonance_step_count == a.resonance_step_count + (operation == "phase")
        assert b.ternary_event_count == a.ternary_event_count + (operation == "event")
    end = steps[-1].current
    assert (end.md_state.step, end.resonance_step_count, end.ternary_event_count) == (15, 23, 12)
    assert end.md_state.time == 0.25 + 8 / 256 and end.resonance_time == 7.5
    assert end.ternary_execution == steps[0].previous.ternary_execution
    return start, steps


@pytest.mark.parametrize("cut", range(1, len(PLAN)))
def test_restart_at_every_boundary(reference, cut, tmp_path):
    start, steps = reference
    original = steps[cut - 1].current
    path = tmp_path / "checkpoint.json"
    path.write_bytes(_checkpoint(start, cut, original))
    state, polarity, cursor = _restore(path.read_bytes())
    assert polarity is start and cursor == cut
    assert state is not original and state == original
    assert _checkpoint(polarity, cursor, state) == path.read_bytes()
    resumed = _run(state, polarity, cursor)
    assert resumed == steps[cut:]
    assert _trace(steps[:cut] + resumed) == _trace(steps)


def test_chained_restarts(reference):
    start, steps = reference
    state, cursor = _initial(start), 0
    for stop, expected in enumerate(steps, 1):
        (step,) = _run(state, start, cursor, stop)
        assert step == expected
        state, start, cursor = _restore(_checkpoint(start, stop, step.current))
    assert state == steps[-1].current and cursor == len(PLAN)


@pytest.mark.parametrize("interval", (5, 10))
def test_restart_in_fresh_process(reference, interval):
    start, steps = reference
    cut = PLAN.index((interval, "event")) + 1
    state = steps[cut - 1].current
    pending = tuple(node.pending_target for node in state.ternary_execution.states)
    assert pending == ((None, TernaryState(-start)) if interval == 5 else (start, None))
    script = Path(__file__).resolve()
    src = str(script.parents[2] / "src")
    env = dict(os.environ, PYTHONPATH=os.pathsep.join((src, os.environ.get("PYTHONPATH", ""))))
    result = subprocess.run(
        [sys.executable, str(script)],
        input=_checkpoint(start, cut, state),
        capture_output=True,
        check=True,
        timeout=30,
        env=env,
    )
    assert result.stdout == _encode([asdict(step) for step in steps[cut:]])


def test_lost_pending_changes_the_next_exit(reference):
    start, steps = reference
    cut = PLAN.index((4, "event")) + 1
    data = json.loads(_checkpoint(start, cut, steps[cut - 1].current))
    node = data["state"]["ternary_execution"]["states"][0]
    assert node == {"retained_state": ZERO, "pending_target": -start}
    node["pending_target"] = None
    changed = _run(*_restore(_encode(data)))
    index = PLAN.index((5, "event")) - cut
    assert changed[index].current.ternary_execution.retained_states == (start, ZERO)
    assert steps[cut + index].current.ternary_execution.retained_states == (-start, ZERO)
    assert _trace(changed) != _trace(steps[cut:])


if __name__ == "__main__":
    suffix = _run(*_restore(sys.stdin.buffer.read()))
    sys.stdout.buffer.write(_encode([asdict(step) for step in suffix]))
