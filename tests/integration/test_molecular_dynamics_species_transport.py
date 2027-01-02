"""Species transport from analytical and coupled rank-two TR-EIF trajectories."""

from dataclasses import FrozenInstanceError, replace
from fractions import Fraction
from functools import partial
from itertools import pairwise

import pytest
import test_flibe_rank_two_tr_eip_stress as flibe
import test_molecular_dynamics_rank_two_coupled_execution as generic
import test_molecular_dynamics_transport as md

from tr_eif.energy import ForceState
from tr_eif.equivariant import E3Transformation
from tr_eif.md.species_transport import TransportFrame, evaluate_species_transport
from tr_eif.md.trajectory import MolecularDynamicsTrajectory
from tr_eif.md.transport import mean_squared_displacement, velocity_autocorrelation
from tr_eif.ternary import TernaryExecutionGuard as Guard
from tr_eif.ternary import TernaryState as State

DT = 0.25
WINDOWS = [(0, 9), (3, 7), (4, 6), (2, 9)]
LAGS = [(a, b, k) for a, b in WINDOWS for k in range(1, b - a)]


@pytest.fixture(scope="module")
def trajectory():
    """Constant forces, unequal masses and a continuous crossing of x = 10."""
    states = []
    for i in range(9):
        t = i * DT
        states.append(
            md._state(
                positions=((9.5 + 3 * t, t * t, 0), (t, -t, t * t - 2 * t), (-t, 0, 2 * t - t * t)),
                velocities=((3, 2 * t, 0), (1, -1, 2 * t - 2), (-1, 0, 2 - 2 * t)),
                species=("A", "B", "A"),
                masses=(1, 2, 4),
                step=10 + i,
                time=5 + t,
                periodic=True,
            )
        )
    forces = ForceState(((0, 2, 0), (0, 0, 4), (0, 0, -8)))
    return MolecularDynamicsTrajectory(
        tuple(
            replace(md._step(a, b), forces_before=forces, forces_after=forces)
            for a, b in pairwise(states)
        )
    )


def _evaluate(trajectory, species="A", **kwargs):
    options = {"trajectory_id": "analytical", "time_step": DT} | kwargs
    return evaluate_species_transport(trajectory, species, **options)


def _component(state, values, index, axis, frame):
    value = Fraction(values[index][axis])
    if frame is TransportFrame.CENTER_OF_MASS:
        total = sum(
            Fraction(m) * Fraction(v[axis]) for m, v in zip(state.masses, values, strict=True)
        )
        value -= total / sum(map(Fraction, state.masses))
    return value


@pytest.mark.parametrize("species,indices", [("A", (0, 2)), ("B", (1,))])
@pytest.mark.parametrize("frame", list(TransportFrame))
@pytest.mark.parametrize("stride", [1, 2, 3, 14])
@pytest.mark.parametrize("start,stop,limit", LAGS)
def test_exact_transport(trajectory, species, indices, frame, stride, start, stop, limit):
    result = _evaluate(
        trajectory,
        species,
        frame=frame,
        start=start,
        stop=stop,
        origin_stride=stride,
        maximum_lag_steps=limit,
    )
    assert result.trajectory_id == "analytical"
    assert result.species == species and result.atom_indices == indices
    assert result.periodic == (True, True, True) and result.frame is frame
    assert (result.start, result.stop, result.origin_stride) == (start, stop, stride)
    assert result.msd.times == result.vacf.times == tuple(k * DT for k in range(limit + 1))
    states = trajectory.states
    for lag in range(limit + 1):
        squared = product = count = 0
        for i in range(start, stop):
            if (i - start) % stride or i + lag >= stop:
                continue
            count += 1
            a, b = states[i], states[i + lag]
            for j in indices:
                for d in range(3):
                    x = _component(a, a.configuration.positions, j, d, frame)
                    y = _component(b, b.configuration.positions, j, d, frame)
                    u = _component(a, a.velocities, j, d, frame)
                    v = _component(b, b.velocities, j, d, frame)
                    squared += (y - x) ** 2
                    product += u * v
        assert result.origin_count_by_lag[lag] == count
        samples = count * len(indices)
        assert result.msd.values[lag] == pytest.approx(
            float(squared / samples), rel=1e-13, abs=1e-13
        )
        assert result.vacf.values[lag] == pytest.approx(
            float(product / samples), rel=1e-13, abs=1e-13
        )


def test_single_origin_recovers_all_atom_series():
    trajectory = md._trajectory()
    a, b = (_evaluate(trajectory, s, origin_stride=3) for s in ("A", "B"))
    assert a.frame is TransportFrame.LABORATORY
    assert a.origin_count_by_lag == b.origin_count_by_lag == (1, 1, 1)
    assert a.vacf.values[-1] == -1 and b.vacf.values[-1] == -2
    for x, y, reference in (
        (a.msd, b.msd, mean_squared_displacement(trajectory)),
        (a.vacf, b.vacf, velocity_autocorrelation(trajectory)),
    ):
        assert x.times == y.times == reference.times
        assert (
            tuple((p + q) / 2 for p, q in zip(x.values, y.values, strict=True)) == reference.values
        )


@pytest.mark.parametrize(
    "change", ["wrap", "velocity", "force", "species", "mass", "cell", "axes", "time"]
)
def test_corrupt_last_step(trajectory, change):
    step = trajectory.steps[-1]
    state = step.current
    cfg = state.configuration
    if change == "wrap":
        x, y, z = cfg.positions[0]
        cfg = replace(cfg, positions=((x - 10, y, z), *cfg.positions[1:]))
    elif change == "velocity":
        state = replace(state, velocities=tuple(reversed(state.velocities)))
    elif change == "force":
        step = replace(step, forces_after=ForceState(((0, 0, 0),) * 3))
    elif change == "species":
        cfg = replace(cfg, species=("B", "A", "A"))
    elif change == "mass":
        state = replace(state, masses=(1, 3, 4))
    elif change == "cell":
        cfg = replace(cfg, cell=((11, 0, 0), *cfg.cell[1:]))
    elif change == "axes":
        cfg = replace(cfg, periodic=(True, False, True))
    else:
        state = replace(state, time=state.time + DT)
    last = replace(step, current=replace(state, configuration=cfg))
    altered = MolecularDynamicsTrajectory((*trajectory.steps[:-1], last))
    with pytest.raises(ValueError):
        _evaluate(altered)
    assert _evaluate(altered, stop=8) == _evaluate(trajectory, stop=8)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"species": None},
        {"trajectory_id": 7},
        {"frame": "LABORATORY"},
        {"time_step": False},
        {"start": 1.5},
        {"stop": True},
        {"origin_stride": False},
        {"maximum_lag_steps": 1.0},
    ],
)
def test_invalid_types(trajectory, kwargs):
    with pytest.raises(TypeError):
        _evaluate(trajectory, **kwargs)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"species": "Z"},
        {"species": ""},
        {"trajectory_id": " id"},
        {"time_step": 0},
        {"time_step": float("nan")},
        {"time_step": float("inf")},
        {"time_step": 2 * DT},
        {"start": -1},
        {"start": 8},
        {"stop": 10},
        {"start": 3, "stop": 3},
        {"origin_stride": 0},
        {"maximum_lag_steps": 0},
        {"start": 2, "stop": 6, "maximum_lag_steps": 4},
    ],
)
def test_invalid_values(trajectory, kwargs):
    with pytest.raises(ValueError):
        _evaluate(trajectory, **kwargs)


def test_record_contract(trajectory):
    with pytest.raises(TypeError):
        _evaluate(trajectory.states)
    row = _evaluate(trajectory, maximum_lag_steps=2)
    with pytest.raises(FrozenInstanceError):
        row.start = 1
    with pytest.raises(TypeError):
        replace(row, msd=row.vacf)
    for indices in ((), (-1,), (True,), (0, 0), (2, 1)):
        with pytest.raises(ValueError):
            replace(row, atom_indices=indices)
    for changes in (
        {"periodic": (True, True, 1)},
        {"msd": replace(row.msd, values=(1, 2, 3))},
        {"vacf": replace(row.vacf, values=(-1, 2, 3))},
        {"vacf": replace(row.vacf, times=(0, 1, 2))},
        {"msd": replace(row.msd, times=(0, 1, 3)), "vacf": replace(row.vacf, times=(0, 1, 3))},
    ):
        with pytest.raises(ValueError):
            replace(row, **changes)


def _coupled(layer, start, transform=None):
    """Advance one phase interval and three guarded mechanical intervals."""
    target = State(-start.value)
    if layer is generic:
        state, inputs = generic._fixture(transform, initial_state=start)
        event = generic._event(generic.POSITIVE if target is State.POSITIVE else generic.NEGATIVE)
    else:
        state, inputs = flibe._fixture(transform=transform, initial=start)
        inputs["interpretation"] = flibe._interpretation(reverse=target is State.NEGATIVE)
        event = {"ternary_event": True}

    def run(current, **schedule):
        result = layer._run(current, inputs, **schedule)
        return result if layer is generic else result.coupled_step

    phase = run(state, phase_parameters=layer.PHASE_PARAMETERS, phase_time_step=layer.PHASE_DT)
    assert phase.mechanical_update is None and phase.current.md_state == state.md_state
    assert phase.current.resonance_state != state.resonance_state
    assert phase.current.ternary_execution == state.ternary_execution
    assert phase.event_potential_energy_change != 0.0
    size = state.md_state.atom_count

    def advance(current, guard, retained, pending):
        step = run(
            current, **event, guards=(guard,) * size, mechanical_time_step=layer.MECHANICAL_DT
        )
        execution = step.current.ternary_execution
        assert step.requested_target is target
        assert execution.retained_states == (retained,) * size
        assert all(node.pending_target is pending for node in execution.states)
        assert step.current.resonance_state == phase.current.resonance_state
        assert step.current.resonance_step_count == state.resonance_step_count + 1
        assert step.current.ternary_event_count == current.ternary_event_count + 1
        assert step.current.md_state.step == current.md_state.step + 1
        return step

    entry = advance(phase.current, Guard.neutral_entry_only(), State.NEUTRAL, target)
    neutral = advance(entry.current, Guard.hold(), State.NEUTRAL, target)
    held = advance(neutral.current, Guard.hold(), State.NEUTRAL, target)
    released = advance(neutral.current, Guard.neutral_exit_only(), target, None)
    assert held.event_potential_energy_change == 0.0
    assert released.event_potential_energy_change != 0.0
    assert held.mechanical_update.forces_before != released.mechanical_update.forces_before
    prefix = (entry.mechanical_update, neutral.mechanical_update)
    return tuple(
        MolecularDynamicsTrajectory((*prefix, step.mechanical_update)) for step in (held, released)
    )


@pytest.mark.parametrize("layer", [generic, flibe], ids=["generic", "periodic-tr-eip"])
@pytest.mark.parametrize("start", [State.NEGATIVE, State.POSITIVE])
def test_coupled_replay_and_e3(layer, start):
    paths = _coupled(layer, start)
    assert paths == _coupled(layer, start)
    transformed = [
        _coupled(layer, start, E3Transformation(matrix, (1.0, -2.0, 0.5)))
        for matrix in (layer.ROTATION, layer.REFLECTION)
    ]
    for frame in TransportFrame:
        for species in sorted(set(paths[0].initial.configuration.species)):
            observe = partial(
                evaluate_species_transport,
                species=species,
                trajectory_id=layer.__name__,
                time_step=layer.MECHANICAL_DT,
                frame=frame,
            )
            held, released = map(observe, paths)
            assert held.msd.values[-1] != pytest.approx(
                released.msd.values[-1], rel=1e-6, abs=1e-25
            )
            assert held.vacf.values[-1] != pytest.approx(
                released.vacf.values[-1], rel=1e-6, abs=1e-22
            )
            for i, a in enumerate((held, released)):
                assert a == observe(paths[i])
                assert a.origin_count_by_lag == (4, 3, 2, 1)
                assert a.msd.values[-1] > 0 and a.vacf.values[0] > 0
                for other in transformed:
                    b = observe(other[i])
                    assert b.msd.values == pytest.approx(a.msd.values, rel=1e-6, abs=1e-25)
                    assert b.vacf.values == pytest.approx(a.vacf.values, rel=1e-6, abs=1e-22)
