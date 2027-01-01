"""Species-resolved transport observables for TR-EIF mechanical trajectories.

Volume 05, Chapter 09, Sections 7, 8, 11 and 14. Lag times, MSD and VACF
use the trajectory's native units of time, length squared and speed squared.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from itertools import pairwise
from math import fsum, isfinite

from tr_eif.configuration import PeriodicAxes, Vector3

from .dynamics import accelerations_from_forces
from .execution import MolecularDynamicsStepResult
from .integrator import velocity_verlet_positions, velocity_verlet_velocities
from .trajectory import MolecularDynamicsTrajectory
from .transport import MeanSquaredDisplacementSeries, VelocityAutocorrelationSeries


class TransportFrame(StrEnum):
    LABORATORY = "LABORATORY"
    CENTER_OF_MASS = "CENTER_OF_MASS"


def _validate_selection(
    trajectory_id: str,
    species: str,
    frame: TransportFrame,
    start: int,
    stop: int,
    stride: int,
    max_lag: int,
) -> None:
    for name, value in (("trajectory_id", trajectory_id), ("species", species)):
        if not isinstance(value, str):
            raise TypeError(f"{name} must be a string.")
        if not value or value != value.strip():
            raise ValueError(f"{name} must be nonempty and trimmed.")
    if not isinstance(frame, TransportFrame):
        raise TypeError("frame must be a TransportFrame.")
    if any(type(n) is not int for n in (start, stop, stride, max_lag)):
        raise TypeError("Window indices, origin stride and lag must be integers.")
    if start < 0 or stride < 1 or not 1 <= max_lag < stop - start:
        raise ValueError("Invalid state window, origin stride or maximum lag.")


@dataclass(frozen=True, slots=True)
class SpeciesTransport:
    """One species in a half-open state window with lag-dependent sampling."""

    trajectory_id: str
    species: str
    atom_indices: tuple[int, ...]
    periodic: PeriodicAxes
    frame: TransportFrame
    start: int
    stop: int
    origin_stride: int
    msd: MeanSquaredDisplacementSeries
    vacf: VelocityAutocorrelationSeries

    def __post_init__(self) -> None:
        if not isinstance(self.msd, MeanSquaredDisplacementSeries) or not isinstance(
            self.vacf, VelocityAutocorrelationSeries
        ):
            raise TypeError("Expected MSD and VACF series.")
        times = self.msd.times
        _validate_selection(
            self.trajectory_id,
            self.species,
            self.frame,
            self.start,
            self.stop,
            self.origin_stride,
            len(times) - 1,
        )
        indices = self.atom_indices
        if not isinstance(indices, tuple) or not indices:
            raise ValueError("A nonempty tuple of atom indices is required.")
        if any(type(i) is not int or i < 0 for i in indices) or any(
            a >= b for a, b in pairwise(indices)
        ):
            raise ValueError("Atom indices must be distinct, increasing and nonnegative.")
        if (
            not isinstance(self.periodic, tuple)
            or len(self.periodic) != 3
            or any(type(flag) is not bool for flag in self.periodic)
        ):
            raise ValueError("Expected three periodic-axis flags.")
        if times != self.vacf.times or any(t != k * times[1] for k, t in enumerate(times)):
            raise ValueError("MSD and VACF must share one uniform lag axis from zero.")
        if self.msd.values[0] != 0.0 or self.vacf.values[0] < 0.0:
            raise ValueError("Zero lag requires zero MSD and nonnegative VACF.")

    @property
    def origin_count_by_lag(self) -> tuple[int, ...]:
        """Number of contributing time origins for each stored lag."""
        return tuple(
            len(range(self.start, self.stop - k, self.origin_stride))
            for k in range(self.msd.state_count)
        )


def _check_periodic_step(step: MolecularDynamicsStepResult, dt: float) -> None:
    """Replay the native fixed-cell Verlet update in continuous coordinates."""
    a, b = step.previous, step.current
    before = accelerations_from_forces(step.forces_before, a.masses)
    after = accelerations_from_forces(step.forces_after, a.masses)
    positions = velocity_verlet_positions(a.configuration.positions, a.velocities, before, dt)
    velocities = velocity_verlet_velocities(a.velocities, before, after, dt)
    if positions != b.configuration.positions or velocities != b.velocities:
        raise ValueError(f"Step {b.step} differs from continuous periodic Verlet replay.")


def _components(
    vectors: tuple[Vector3, ...],
    indices: tuple[int, ...],
    masses: tuple[float, ...],
    frame: TransportFrame,
) -> tuple[float, ...]:
    """Select Cartesian components after any whole-system frame change."""
    if frame is TransportFrame.LABORATORY:
        return tuple(x for i in indices for x in vectors[i])
    # Center relative to one atom to reduce cancellation under a common translation.
    total = fsum(masses)
    ref = vectors[0]
    offset = tuple(
        fsum(m * (v[d] - ref[d]) for m, v in zip(masses, vectors, strict=True)) / total
        for d in range(3)
    )
    return tuple(vectors[i][d] - ref[d] - offset[d] for i in indices for d in range(3))


def evaluate_species_transport(
    trajectory: MolecularDynamicsTrajectory,
    species: str,
    *,
    trajectory_id: str,
    time_step: float,
    frame: TransportFrame = TransportFrame.LABORATORY,
    start: int = 0,
    stop: int | None = None,
    origin_stride: int = 1,
    maximum_lag_steps: int | None = None,
) -> SpeciesTransport:
    """Average squared displacements and velocity dot products over atoms and origins.

    Use consecutive mechanical states in [start, stop). At lag k the origins
    are range(start, stop - k, origin_stride). A stride at least as large as
    the window selects a single origin. Atom identity follows stored indices.
    The center-of-mass frame uses all atoms at each endpoint.

    Supply the original mechanical time step. Periodic windows require exact
    native velocity-Verlet replay with acceleration given by force over mass.
    """
    if not isinstance(trajectory, MolecularDynamicsTrajectory):
        raise TypeError("trajectory must be a MolecularDynamicsTrajectory.")
    if isinstance(time_step, bool) or not isinstance(time_step, (int, float)):
        raise TypeError("time_step must be a real number.")
    dt = float(time_step)
    if not isfinite(dt) or dt <= 0:
        raise ValueError("time_step must be finite and positive.")
    states = trajectory.states
    if stop is None:
        stop = len(states)
    if maximum_lag_steps is None:
        if type(start) is not int or type(stop) is not int:
            raise TypeError("Window indices must be integers.")
        maximum_lag_steps = stop - start - 1
    _validate_selection(
        trajectory_id, species, frame, start, stop, origin_stride, maximum_lag_steps
    )
    if stop > len(states):
        raise ValueError("Window exceeds the trajectory.")

    initial = states[start]
    cfg = initial.configuration
    indices = tuple(i for i, symbol in enumerate(cfg.species) if symbol == species)
    if not indices:
        raise ValueError(f"Species {species!r} is absent from the trajectory.")
    for step in trajectory.steps[start : stop - 1]:
        current = step.current
        c = current.configuration
        if c.species != cfg.species or current.masses != initial.masses:
            raise ValueError("Species order and masses must remain fixed.")
        if c.cell != cfg.cell or c.periodic != cfg.periodic:
            raise ValueError("Cell and periodic axes must remain fixed.")
        if current.time != step.previous.time + dt:
            raise ValueError("Mechanical times must follow the supplied time step.")
        if cfg.is_periodic:
            _check_periodic_step(step, dt)

    window = states[start:stop]
    positions = [_components(s.configuration.positions, indices, s.masses, frame) for s in window]
    velocities = [_components(s.velocities, indices, s.masses, frame) for s in window]
    times = tuple(k * dt for k in range(maximum_lag_steps + 1))
    msd, vacf = [], []
    for k in range(len(times)):
        origins = range(0, len(window) - k, origin_stride)
        count = len(indices) * len(origins)
        squared = fsum(
            (b - a) ** 2
            for i in origins
            for a, b in zip(positions[i], positions[i + k], strict=True)
        )
        product = fsum(
            a * b for i in origins for a, b in zip(velocities[i], velocities[i + k], strict=True)
        )
        msd.append(squared / count)
        vacf.append(product / count)

    return SpeciesTransport(
        trajectory_id,
        species,
        indices,
        cfg.periodic,
        frame,
        start,
        stop,
        origin_stride,
        MeanSquaredDisplacementSeries(times, tuple(msd)),
        VelocityAutocorrelationSeries(times, tuple(vacf)),
    )
