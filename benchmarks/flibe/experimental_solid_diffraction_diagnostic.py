"""Reproduce the Gardner 2025 solid FLiBe density at the upper fit limit.

The calculation reads the printed coefficients and their last-digit uncertainties.
Signed differences use the reconstructed value minus the registered value.
The JSON report represents decimals as fixed-point strings.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict
from decimal import Context, Decimal, localcontext
from enum import Enum
from pathlib import Path

from tr_eif.flibe.registered_solid_diffraction_sources import (
    DensityCoefficient,
    FLiBeRegisteredSolidDiffractionRecord,
    SolidDensityRelation,
    load_flibe_solid_diffraction_source_record,
)
from tr_eif.flibe.units import ParameterProvenance

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "data/reference/flibe_gardner_2025_solid_diffraction.json"


def _json_value(value):
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, dict):
        return {key: _json_value(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [_json_value(item) for item in value]
    return value


def _cell(record: FLiBeRegisteredSolidDiffractionRecord) -> dict[str, object]:
    """Count atoms using the LiF and BeF2 amounts in the reported formula."""
    lif, bef2 = record.reported_formula_unit_ratio
    atoms = {"Li": lif, "Be": bef2, "F": lif + 2 * bef2}
    count = record.unit_cell_model.atom_count
    units, remainder = divmod(count, sum(atoms.values()))
    if remainder:
        raise ValueError("Cell atom count is incompatible with the reported formula.")
    return {
        "atoms_per_formula_unit": atoms,
        "formula_units_per_cell": units,
        "atoms_per_cell": {symbol: n * units for symbol, n in atoms.items()},
    }


def _coefficient(coefficient: DensityCoefficient) -> tuple[Decimal, dict[str, object]]:
    """Expand the digits in parentheses at the precision of the printed number."""
    match = re.fullmatch(r"([+-]?\d+(?:\.\d+)?)\((\d+)\)", coefficient.source_notation)
    if match is None:
        raise ValueError(f"Invalid coefficient notation: {coefficient.source_notation!r}")
    value = Decimal(match[1])
    uncertainty = Decimal(match[2]).scaleb(value.as_tuple().exponent)
    return value, {
        "source_notation": coefficient.source_notation,
        "unit": coefficient.unit,
        "value": value,
        "uncertainty": uncertainty,
        "value_minus_registered": value - coefficient.value,
        "uncertainty_minus_registered": uncertainty - coefficient.uncertainty,
    }


def _density(fit: SolidDensityRelation) -> dict[str, object]:
    intercept, intercept_report = _coefficient(fit.intercept)
    slope, slope_report = _coefficient(fit.slope)
    temperature = fit.temperature_max_c
    term = slope * temperature
    reconstructed = intercept + term
    registered = fit.density_at_upper_limit_kg_m3
    return {
        "provenance": fit.evaluation_provenance,
        "temperature_c": temperature,
        "temperature_k": Decimal(temperature) + Decimal("273.15"),
        "intercept": intercept_report,
        "slope": slope_report,
        "slope_times_temperature_kg_m3": term,
        "from_notation_kg_m3": reconstructed,
        "from_loader_kg_m3": registered,
        "notation_minus_loader_kg_m3": reconstructed - registered,
    }


def run_comparison(path: str | Path = SOURCE) -> dict[str, object]:
    """Build the solid diffraction report from the registered Gardner v1 file."""
    record = load_flibe_solid_diffraction_source_record(path)
    lif, bef2 = record.reported_formula_unit_ratio
    excess = record.anisotropy.c_axis_expansion_excess_relative_to_a_percent
    bound = record.melting_volume_change.volume_expansion
    if bound.unit != "%":
        raise ValueError("Expected the melting volume expansion bound in percent.")

    with localcontext(Context(prec=28)):
        report = {
            "comparison_id": "tr-eif.flibe.gardner-2025.solid-diffraction-diagnostic.v1",
            "source": {
                "dataset_id": record.dataset_id,
                "source_id": record.source_id,
                "doi": record.doi,
                "citation": record.citation,
                "authors": record.authors,
                "publication_url": record.publication_url,
                "supplement_url": record.supplement_url,
                "source_location": record.source_location,
                "transcription": record.transcription,
                "source_file_sha256": record.source_file_sha256,
            },
            "domain": {
                "material": record.material,
                "formula": record.formula,
                "physical_state_id": record.physical_state_id,
                "reported_formula_unit_ratio": {"LiF": lif, "BeF2": bef2},
                "temperature_unit": record.temperature_unit,
                "pressure_pa": record.pressure_pa,
            },
            "methods": [asdict(method) for method in record.methods],
            "registered": {
                "unit_cell_model": asdict(record.unit_cell_model),
                "thermal_strain": asdict(record.thermal_strain),
                "anisotropy": asdict(record.anisotropy),
                "solid_density_calculation": asdict(record.solid_density_calculation),
                "density_relation": asdict(record.density_relation),
                "melting_volume_change": asdict(record.melting_volume_change),
            },
            "derived": {
                "provenance": ParameterProvenance.DERIVED,
                "unit_cell": _cell(record),
                "c_to_a_thermal_expansion_ratio": 1 + Decimal(excess) / 100,
                "density_at_upper_limit": _density(record.density_relation),
                "melting_volume_expansion_fraction": {
                    "operator": bound.operator,
                    "value": Decimal(bound.value) / 100,
                    "unit": "1",
                },
            },
        }
    return _json_value(report)


if __name__ == "__main__":
    print(json.dumps(run_comparison(), sort_keys=True, indent=2, allow_nan=False))
