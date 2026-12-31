# FLiBe Validation Matrix

## 1. Scope

This matrix connects Phase 10 of the TR-EIF master plan to the FLiBe sources, implementation and tests. Phase 11 lists the benchmark procedures. Section 63 identifies the CI runs.

The status columns reproduce the entries in the [matrix at revision 650f3c6](https://github.com/maximumberlin76-gif/TR-EIF---Ternary-Resonant-Equivariant-Interatomic-Framework/blob/650f3c677753932ff3bf8e512e4f0316fc4ced01/docs/validation/flibe_validation_matrix.md). Section 14 reports the Fayfar scattering and AIMD comparisons, the Fu high-temperature NMR (HT-NMR) calculations and the Gardner solid Li2BeF4 diffraction and density results.

Section 14 also reports the Smith Be-F network fractions for seven liquid LiF-BeF2 compositions.

| Resource | Repository path |
| --- | --- |
| Source register | `docs/references/flibe_sources.md` |
| Numerical tables | `data/reference/` |
| FLiBe package | `src/tr_eif/flibe/` |
| Benchmarks | `benchmarks/flibe/` |

## 2. Validation Status Vocabulary

| Label | Meaning in the matrix |
| --- | --- |
| `EXECUTABLE_QUALIFIED` | Committed tests exercise the implementation contract. |
| `SOURCE_REGISTERED` | The register identifies a source for the observable. |
| `SOURCE_REGISTERED_PARTIAL` | The register identifies sources for a subset of the listed quantities. |
| `CONTRACT_QUALIFIED` | Tests exercise the comparison procedure. The matrix tracks source data separately. |
| `BENCHMARK_IMPLEMENTED` | The repository contains the benchmark. |
| `BENCHMARK_CI_QUALIFIED` | A committed test runs the benchmark in CI. |
| `REQUIRES_SOURCE` | The entry calls for additional physical or first-principles data. |
| `REQUIRES_TEST` | The entry calls for a test or CI execution path. |
| `NOT_IMPLEMENTED` | The listed implementation is absent from the specified revision. |

Validation labels are metadata. The execution state space is defined in Section 5.

`EXECUTABLE_QUALIFIED ≠ 1`, `REQUIRES_SOURCE ≠ -1`, `REQUIRES_TEST ≠ 0`

## 3. Architectural Identity

`TR-EIP ⊂ TR-EIF`

`TR-EIF framework → TR-EIP model family → FLiBe TR-EIP realization → executable components`

FRP is a separate, read-only reference for explicitly confirmed semantic correspondences.

`FRP ≠ TR-EIF` and `FRP ≠ TR-EIP`

## 4. Core FLiBe Semantic Boundaries

- `formal ionic charge ≠ ternary polarity`
- `graph coordination ≠ chemical bond`
- `graph coordination ≠ experimental coordination`
- `thermodynamic temperature ≠ oscillator phase`
- `thermodynamic temperature ≠ oscillator frequency`
- `resonance descriptor ≠ thermodynamic property`
- `resonance region ≠ ternary state`
- `ternary state ≠ energy`
- `ternary state ≠ force`
- `validation status ≠ ternary state`
- `missing data ≠ active neutral 0`
- `2 LiF : 1 BeF2 ≠ 67 mol% LiF : 33 mol% BeF2`

## 5. Active Neutral Requirement

`T = {-1, 0, 1}`

State `0` is active neutral. Its roles include balancing, routing, damping, mediation, transition staging, retention and controlled neutralization.

| Prohibited direct transition | Required route |
| --- | --- |
| `-1 → 1` | `-1 → 0 → 1` |
| `1 → -1` | `1 → 0 → -1` |

Each leg is a separate execution event. A pending target and the retained state occupy separate fields.

## 6. Phase 10 Master-Plan Matrix

| Item | Requirement | Artifacts and tests | Status at `650f3c6` |
| --- | --- | --- | --- |
| 10.1 | Composition and species | Section 7 | `EXECUTABLE_QUALIFIED` |
| 10.2 | Primary thermodynamic sources | Sections 9–12 | `SOURCE_REGISTERED` |
| 10.3 | Structural reference data | Sections 13–14 | `SOURCE_REGISTERED` |
| 10.4 | Transport reference data | Sections 15–16 | `SOURCE_REGISTERED_PARTIAL` |
| 10.5 | Training and validation configurations | Sections 17–18 | `EXECUTABLE_QUALIFIED` |
| 10.6 | FLiBe-specific resonance descriptors | Sections 19–21 | `EXECUTABLE_QUALIFIED` |
| 10.7 | FLiBe-specific TR-EIP realization | Sections 22–25 | `EXECUTABLE_QUALIFIED` |
| 10.8 | Molecular-dynamics validation | Sections 26–27 | `EXECUTABLE_QUALIFIED` |
| 10.9 | Multiscale coolant closure | Sections 28–30 | `EXECUTABLE_QUALIFIED` |
| 10.10 | Experimental and first-principles comparison | Sections 31–33 and 50 | `CONTRACT_QUALIFIED` |

## 7. Phase 10.1 Composition and Species

| Module in `src/tr_eif/flibe/` | Test in `tests/invariants/` | Quantity |
| --- | --- | --- |
| `species.py` | `test_flibe_species_invariants.py` | Species identity |
| `composition.py` | `test_flibe_composition_invariants.py` | Composition |
| `configuration.py` | `test_flibe_configuration_invariants.py` | Species counts |
| `charge.py` | `test_flibe_charge_invariants.py` | Formal charge |
| `mass.py` | `test_flibe_mass_invariants.py` | Mass |

## 8. Exact Composition Boundary

`2:1 ≠ 67:33`

The exact formula-unit ratio `2 LiF : 1 BeF2` gives mole fractions `2/3` and `1/3`. The nominal ratio `67:33` and the measured composition of each sample retain their own source coordinates. Any mapping between compositions records its basis.

## 9. Phase 10.2 Primary Thermodynamic Sources

| Quantity | Identifiers in the source register |
| --- | --- |
| Phase equilibrium | `FLIBE-PRIMARY-ROY-1950-PHASE`, `FLIBE-PRIMARY-ROY-1954-PHASE` |
| Liquidus | `FLIBE-PRIMARY-ROMBERGER-1972-LIQUIDUS` |
| Density and viscosity | `FLIBE-PRIMARY-CANTOR-WARD-MOYNIHAN-1969` |
| Density correlation | `FLIBE-REFERENCE-JANZ-1974-DENSITY` |
| Enthalpy and heat capacity | `FLIBE-PRIMARY-DOUGLAS-PAYNE-1969` |
| Thermophysical measurements | `FLIBE-PRIMARY-REDKIN-2021-THERMOPHYSICAL` |
| ORNL measurements and estimates | `FLIBE-SOURCE-CANTOR-1968-ORNL-TM-2316` |

| Module | Test in `tests/invariants/` |
| --- | --- |
| `thermodynamic_state.py` | `test_flibe_thermodynamic_state_invariants.py` |
| `density.py` | `test_flibe_density_invariants.py` |
| `units.py` | `test_flibe_units_invariants.py` |

## 10. Thermodynamic-State Boundary

`FLiBeThermodynamicState` stores temperature and pressure. Oscillator phase, frequency, phase order, ternary state and validation status have separate representations.

## 11. Density Validation Boundary

Density evaluations retain the origin of the relation or data. The categories include source relations, calibrated relations, benchmark fixtures and test fixtures.

## 12. Registered Density Reproduction Reference

`benchmarks/flibe/reference_property_reproduction.py` evaluates the `FLIBE-REFERENCE-JANZ-1974-DENSITY` correlation with its source composition, temperature interval, units and `DERIVED` provenance.

## 13. Phase 10.3 Structural Reference Data

| Identifier in the [source register](../references/flibe_sources.md#11-structural-reference-data) | Method and material |
| --- | --- |
| `FLIBE-PRIMARY-FAYFAR-2024-TOTAL-SCATTERING` | Neutron and X-ray scattering, AIMD and NNMD for liquid FLiBe |
| `FLIBE-PRIMARY-FU-2023-NMR` | NMR of melts and solidified salts |
| `FLIBE-PRIMARY-GARDNER-2025-SOLID-DIFFRACTION` | Neutron and X-ray diffraction of solid Li2BeF4 |
| `FLIBE-COMPUTATIONAL-SALANNE-2006-NETWORK` | Computational study of Be-F network formation |

`src/tr_eif/flibe/coordination.py` computes graph-relative coordination. Its tests are in `tests/invariants/test_flibe_coordination_invariants.py`.

### Fayfar 2024 scattering and simulation records

Fayfar et al., [PRX Energy 3, 013001 (2024)](https://doi.org/10.1103/PRXEnergy.3.013001), Table I and footnote a, p. 013001-8, report the values and uncertainties. Sections II A–D describe the methods.

| Artifact | Integration test | Cases at `650f3c6` |
| --- | --- | ---: |
| [Table I data](../../data/reference/flibe_fayfar_2024_local_structure.json) | [Values, uncertainties and source coordinates](../../tests/integration/test_flibe_fayfar_2024_local_structure.py) | 33 |
| [Record loader](../../src/tr_eif/flibe/registered_structure_sources.py) | [Record identity, units, integrity and replay](../../tests/integration/test_flibe_registered_structure_sources.py) | 353 |
| [Experimental and AIMD diagnostic](../../benchmarks/flibe/experimental_aimd_structure_diagnostic.py) | [Selection, differences, provenance and replay](../../tests/integration/test_flibe_experimental_aimd_structure_diagnostic.py) | 61 |

`load_flibe_structure_source_records` uses `dataset_id/pair/state_id` as the record identifier. It stores the row index and file SHA-256 separately.

### Fu 2023 HT-NMR records

X. Fu, Y. Liu, H. Huang, H. Wu, J. Sun, L. Han, M. Ge, Y. Qian and H. Liu, [Phys. Chem. Chem. Phys. 25, 19446–19452 (2023)](https://doi.org/10.1039/D3CP01096A), describe the measurements on p. 19447. The [Supporting Information](https://www.rsc.org/suppdata/d3/cp/d3cp01096a/d3cp01096a1.pdf) contains the fitted spectra in Figs. S7–S8 and the numerical data in Tables S1–S6. The registered publication license is [CC BY-NC 3.0](https://creativecommons.org/licenses/by-nc/3.0/).

| Artifact | Integration test | Cases at `b234f48` |
| --- | --- | ---: |
| [Tables S1–S6](../../data/reference/flibe_fu_2023_ht_nmr.json) | [Source values, coordinates and averages](../../tests/integration/test_flibe_fu_2023_ht_nmr.py) | 44 |
| [HT-NMR record loader](../../src/tr_eif/flibe/registered_nmr_sources.py) | [Record identity, calibration, integrity and replay](../../tests/integration/test_flibe_registered_nmr_sources.py) | 340 |
| [Chemical shift diagnostic](../../benchmarks/flibe/experimental_nmr_shift_diagnostic.py) | [Signal contributions, differences, rounding and replay](../../tests/integration/test_flibe_experimental_nmr_shift_diagnostic.py) | 115 |

`load_flibe_nmr_source_records` identifies each spectrum by `dataset_id/state_id/nucleus`. The zero-based `row_index` and `source_file_sha256` refer to the input file.

### Gardner 2025 solid diffraction records

Gardner et al., [J. Appl. Cryst. 58, 435–446 (2025)](https://doi.org/10.1107/S1600576725000548), report the solid Li2BeF4 data in the abstract and the captions to Figures 1, 5, 8 and 9.

| Artifact | Integration test | Cases at `796c2b7` |
| --- | --- | ---: |
| [Solid diffraction data](../../data/reference/flibe_gardner_2025_solid_diffraction.json) | [Source values, units and locations](../../tests/integration/test_flibe_gardner_2025_solid_diffraction.py) | 12 |
| [Solid diffraction record loader](../../src/tr_eif/flibe/registered_solid_diffraction_sources.py) | [Record identity, integrity and replay](../../tests/integration/test_flibe_registered_solid_diffraction_sources.py) | 126 |
| [Solid diffraction diagnostic](../../benchmarks/flibe/experimental_solid_diffraction_diagnostic.py) | [Cell contents, expansion, density and replay](../../tests/integration/test_flibe_experimental_solid_diffraction_diagnostic.py) | 25 |

`load_flibe_solid_diffraction_source_record` reads one record with dataset ID `tr-eif.flibe.gardner-2025.solid-diffraction.v1`. The source file SHA-256 is `1d7a921728b4004eddfaedd58d55cea6c5844e512aab419cc22b9e09a085de3f`.

### Smith 2020 Be-F network records

A. L. Smith, E. Capelli, R. J. M. Konings and A. E. Gheribi, [Journal of Molecular Liquids 299 (2020) 112165](https://doi.org/10.1016/j.molliq.2019.112165), report molecular dynamics simulations of liquid LiF-BeF2 using a polarizable ion model (PIM). The dataset transcribes selected cells from Table 2 and distances from Section 4.1.3 of the [article](https://pure.tudelft.nl/ws/files/69747573/1_s2.0_S0167732219340024_main.pdf). It records digitized fractions from Figure 7(c,d). The publication license is [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

| Artifact | Integration test | Cases at `abac53d` |
| --- | --- | ---: |
| [Simulation cells and polymer fractions](../../data/reference/flibe_smith_2020_be_f_network.json) | [Source values, coordinates and units](../../tests/integration/test_flibe_smith_2020_be_f_network.py) | 26 |
| [Be-F network record loader](../../src/tr_eif/flibe/registered_be_f_network_sources.py) | [Row identity, integrity and replay](../../tests/integration/test_flibe_registered_be_f_network_sources.py) | 244 |
| [Be-F network diagnostic](../../benchmarks/flibe/pim_be_f_network_diagnostic.py) | [Ion counts, charge, marker positions and fractions](../../tests/integration/test_flibe_pim_be_f_network_diagnostic.py) | 36 |

`load_flibe_be_f_network_source_record` joins the cells and markers by the one-based data row in Table 2. The dataset ID is `tr-eif.flibe.smith-2020.be-f-network.v1`. The source file SHA-256 is `3b2dcad1a442edf2f0b687d4918e324def55c0d3cc472edb5bd9ededd11ada1e`.

## 14. Structural Numerical Dataset

### Fayfar 2024 liquid structure

The dataset `tr-eif.flibe.fayfar-2024.local-structure.v1` contains seven method and temperature states of liquid `2 LiF : 1 BeF2`. Each state contains one record per pair, `F-Be`, `F-F` and `F-Li`.

| Method | State IDs | Temperature (°C) | Records | With coordination | `evidence_kind` |
| --- | --- | --- | ---: | ---: | --- |
| Neutron scattering | `n550`, `n700` | 550, 700 | 6 | 2 | `EXPERIMENTAL` |
| X-ray scattering | `x510` | 510 | 3 | 0 | `EXPERIMENTAL` |
| Ab initio molecular dynamics (AIMD) | `a510`, `a700` | 510, 700 | 6 | 4 | `FIRST_PRINCIPLES` |
| Neural-network molecular dynamics (NNMD) | `m510`, `m700` | 510, 700 | 6 | 4 | `null` |

All 21 records contain a first-peak position and uncertainty. Ten contain a coordination number and uncertainty. The other eleven store `null` for both coordination fields. Each state records `PRIMARY_SOURCE` provenance.

### Selection and output

| JSON field | Value |
| --- | --- |
| `comparison_id` | `tr-eif.flibe.fayfar-2024.experimental-aimd-structure.v1` |
| `selection` | `EXACT_PAIR_AND_TEMPERATURE` |
| `status` | `DIAGNOSTIC_ONLY` |
| `source.source_file_sha256` | `6f6feef0ad86b0e7db9296f2ddcc5343bd6a2b701a68422e587155966b50cf43` |

`run_comparison` pairs `x510` with `a510` and `n700` with `a700` by atom pair. It checks the central and neighboring species, composition, physical state and normalization. The three `n550` records appear in `experimental_without_aimd` and the six NNMD records in `nnmd`. The procedure uses the reported temperatures without interpolation.

### First-peak positions

`Δ = AIMD − experiment`. Each ± value is the absolute uncertainty reported for that method.

| Temperature (°C) | Pair | Experiment (Å) | AIMD (Å) | Δ (Å) |
| ---: | --- | ---: | ---: | ---: |
| 510 | F-Be | 1.51 ± 0.01 | 1.552 ± 0.001 | +0.042 |
| 510 | F-F | 2.47 ± 0.01 | 2.576 ± 0.004 | +0.106 |
| 510 | F-Li | 1.92 ± 0.02 | 1.854 ± 0.002 | −0.066 |
| 700 | F-Be | 1.53 ± 0.01 | 1.548 ± 0.001 | +0.018 |
| 700 | F-F | 2.53 ± 0.01 | 2.585 ± 0.005 | +0.055 |
| 700 | F-Li | 1.95 ± 0.02 | 1.850 ± 0.002 | −0.100 |

The experimental fits use components of the total pair distribution. AIMD fits use partial pair distributions. The diagnostic compares the definition strings and returns `peak_definition_match = false` for all six pairs.

### Coordination numbers

At 700 °C the mean F count per Be is 3.67 ± 0.15 for neutron scattering and 3.99 ± 0.05 for AIMD. The dimensionless difference is +0.32. The diagnostic returns `coordination_definition_match = false` for this pair. The other five rows contain `null` for both the difference and the definition flag.

The neutron estimate integrates the fitted component after removal of its scattering weight. AIMD and NNMD integrate the partial pair distribution with the neighbor number density in Eq. (5). The upper limits are 2.35 Å for F-Be and 2.75 Å for F-Li. The F-F limit is `null`.

### Pressure

The reported AIMD cell pressures are −500 MPa at 510 °C and −300 MPa at 700 °C. Experimental pressure is `null` in the table. The output contains six `pressure_match = null` entries, `pressure_matches = 0` and `unresolved_pressures = 6`.

### Reproduction from the repository root

    PYTHONPATH=src python benchmarks/flibe/experimental_aimd_structure_diagnostic.py
    PYTHONPATH=src python -m pytest -q tests/integration/test_flibe_fayfar_2024_local_structure.py tests/integration/test_flibe_registered_structure_sources.py tests/integration/test_flibe_experimental_aimd_structure_diagnostic.py

### Fu 2023 liquid HT-NMR shifts

The dataset `tr-eif.flibe.fu-2023.ht-nmr.v1` contains 16 spectra at eight composition and temperature pairs. Each spectrum has four fitted signals in source order. The records use `EXPERIMENTAL` and `PRIMARY_SOURCE`. The BeF2 percentages follow the source labels. Pressure and the tabulated shift and integral uncertainties are `null`.

| Nucleus | Frequency (MHz) | Shift reference | Reference (ppm) | Shifts | Integrals | Averages |
| --- | ---: | --- | ---: | --- | --- | --- |
| `19F` | 376.61 | C2H4O2F3N | −74.5 | S1 | S2 | S3 |
| `9Be` | 56.24 | Solid BeF2 | 0 | S4 | S5 | S6 |

For each spectrum, `run_comparison` multiplies each fitted shift by its printed integral and sums the four products. The integrals sum to 0.9999 in five spectra, 1.0000 in ten and 1.0001 in one. The calculation uses these weights directly. The table gives the unrounded sums and the averages from Tables S3 and S6 in ppm.

| State | BeF2 (%) | T (°C) | 19F sum | 19F S3 | 9Be sum | 9Be S6 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `b15` | 15 | 810 | -196.157368 | -196.157 | -1.685005 | -1.68501 |
| `b17` | 17 | 795 | -195.470437 | -195.47 | -1.544190 | -1.54419 |
| `b22` | 22 | 750 | -194.832358 | -194.832 | -1.549832 | -1.54983 |
| `b25` | 25 | 680 | -194.452268 | -194.452 | -1.592563 | -1.59256 |
| `b27` | 27 | 654 | -193.806168 | -193.806 | -1.893639 | -1.89364 |
| `b32` | 32 | 554 | -193.501256 | -193.501 | -2.196295 | -2.1963 |
| `b35` | 35 | 506 | -193.741971 | -193.742 | -2.232186 | -2.23219 |
| `b37` | 37 | 499 | -193.218614 | -193.219 | -2.665178 | -2.66518 |

The signed difference is `weighted_shift_ppm - reported_average_ppm`. Each statistic uses eight unrounded differences for one nucleus. The match count compares the sum rounded with `ROUND_HALF_UP` to the tabulated average. The quantum and differences are in ppm.

| Nucleus | Rounding quantum | Mean difference | Mean absolute difference | Maximum absolute difference | Matches |
| --- | ---: | ---: | ---: | ---: | ---: |
| `19F` | 0.001 | -0.000180 | 0.00028375 | 0.000437 | 8/8 |
| `9Be` | 0.00001 | 0.0000015 | 0.00000275 | 0.000005 | 8/8 |

For `b15/9Be` the integral sum is 0.9999. The weighted shift is −1.685005 ppm, the reported average is −1.68501 ppm and the signed difference is +0.000005 ppm. The rounded shift is −1.68501 ppm.

The JSON report `tr-eif.flibe.fu-2023.ht-nmr-shifts.v1` groups spectra by nucleus and sorts each series by BeF2 percentage. It stores spectral decimals as fixed-point strings and identifies the source file by SHA-256 `cc8084c95c3fa10d541897fbae129d94f339f2d79f3c7e5c2365e57feeea5015`.

### Reproducing the HT-NMR report from the repository root

    PYTHONPATH=src python benchmarks/flibe/experimental_nmr_shift_diagnostic.py
    PYTHONPATH=src python -m pytest -q tests/integration/test_flibe_fu_2023_ht_nmr.py tests/integration/test_flibe_registered_nmr_sources.py tests/integration/test_flibe_experimental_nmr_shift_diagnostic.py

### Gardner 2025 solid diffraction and density

The record identifies solid `Li2BeF4` with a formula-unit ratio of `2 LiF : 1 BeF2`. It lists neutron diffraction (`ND`) and X-ray diffraction (`XRD`) as `EXPERIMENTAL` methods with `PRIMARY_SOURCE` provenance. The pressure field is `null`.

| Source location | Registered quantity | Calculation |
| --- | --- | --- |
| Figure 1 | 126 atoms per unit cell | 18 formula units containing 36 Li, 18 Be and 72 F atoms in total |
| Figure 5 | ND and XRD lattice parameters `a` and `c` and unit-cell volume | Relative change `(f(T) - f(T0)) / f(T0)` for each quantity, with `T0 = 20 °C` |
| Abstract | ND thermal expansion along `c` exceeds that along `a` by 54% | Ratio of the two thermal expansions `1 + 54/100 = 1.54` |
| Figure 8 | Molar volumes from ND and XRD | `density = molar_mass / molar_volume` |

The Figure 8 calculation uses the reported assumptions `7Li/6Li > 99 (1)`, `x(BeF2) = 0.3333` and a mixture molar mass of 33.012 g/mol. The record stores the mole fraction separately from the formula-unit ratio.

The abstract gives the solid density fit `density_kg_m3 = intercept + slope * temperature_c`. Its lower limit has the label `room temperature` and a numeric value of `null`. The upper limit is 459 °C (732.15 K). The coefficient covariance is `null`.

| Coefficient | Source notation | Value | Uncertainty | Unit |
| --- | --- | ---: | ---: | --- |
| Intercept | `2182(3)` | 2182 | 3 | kg/m³ |
| Slope | `-0.115(2)` | -0.115 | 0.002 | kg/(m³ °C) |

The diagnostic reconstructs each coefficient and its uncertainty from the printed notation. All four differences from the registered numeric fields are zero. The coefficients have `PRIMARY_SOURCE` provenance. Both evaluations of the same fit have `DERIVED` provenance.

| Density calculation at 459 °C | Result (kg/m³) |
| --- | ---: |
| Slope times temperature | -52.785 |
| From printed notation | 2129.215 |
| From the record loader | 2129.215 |
| Printed notation minus loader | 0.000 |

Figure 9 reports a separate estimate of the volume change on melting. Droplet images on graphite in argon cover 370–471 °C. The diagnostic converts the reported solid-to-liquid volume expansion bound `< 5%` to the dimensionless bound `< 0.05`.

The JSON report `tr-eif.flibe.gardner-2025.solid-diffraction-diagnostic.v1` separates `registered` and `derived` quantities and writes decimal values as fixed-point strings.

### Reproducing the solid diffraction report from the repository root

    PYTHONPATH=src python benchmarks/flibe/experimental_solid_diffraction_diagnostic.py
    PYTHONPATH=src python -m pytest -q tests/integration/test_flibe_gardner_2025_solid_diffraction.py tests/integration/test_flibe_registered_solid_diffraction_sources.py tests/integration/test_flibe_experimental_solid_diffraction_diagnostic.py

### Smith 2020 liquid Be-F network

The seven simulation cells cover liquid LiF-BeF2 at 1135 K. The model includes fluoride polarization. The time step was 0.5 fs. The method record identifies the [Table 1 pair coefficients](../../data/reference/flibe_smith_2020_pim_pair_coefficients.json). The authors equilibrated the cells for 1000 ps in NPT at a target pressure of 0 Pa, then for 200 ps in NVT. The record stores `null` for the state pressure and the production duration per cell.

Table 2 (p. 3) supplies the composition labels and ion counts with `PRIMARY_SOURCE` provenance. The diagnostic uses the printed labels for the horizontal coordinates in Figure 7. It computes the exact BeF2 mole fraction of each cell as `N_Be / (N_Li + N_Be)`.

| Table 2 row | Printed `x_BeF2` | F | Be | Li | Total ions | Exact `x_BeF2` |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 6 | 0.25 | 305 | 61 | 183 | 549 | 1/4 |
| 7 | 0.301 | 311 | 72 | 167 | 550 | 72/239 |
| 9 | 0.35 | 316 | 82 | 152 | 550 | 41/117 |
| 10 | 0.397 | 320 | 91 | 138 | 549 | 91/229 |
| 11 | 0.451 | 325 | 101 | 123 | 549 | 101/224 |
| 12 | 0.5 | 330 | 110 | 110 | 550 | 1/2 |
| 14 | 0.553 | 334 | 119 | 96 | 549 | 119/215 |

For all seven cells, `N_F + N_Be + N_Li` equals the reported ion total. The net formal charge in elementary charge units, `N_Li + 2 * N_Be - N_F`, is zero in each cell.

For row 12, Section 4.1.3 and Figure 6 give a Be-Be radial distribution function (RDF) peak at 3.03 Å and a Be-F distance of 1.57 Å. Both distances have `PRIMARY_SOURCE` provenance. The first shell contains F ions at distances strictly below the first local minimum of the Be-F RDF. The numeric position of that minimum and the reported distance uncertainties are `null`.

Two Be centers are linked when their first shells share an F ion. A polymer cluster contains more than four Be atoms. For each species, the fraction equals the number of its atoms in polymer clusters divided by its total atom count in the cell.

### Smith 2020 Figure 7 marker reconstruction

On page 9, Figure 7(c) shows the F fractions and Figure 7(d) shows the Be fractions. The dataset records the centers of the open purple squares to the nearest pixel on a 1191 × 1588 pixel image. Coordinates start at the center of the upper left pixel and increase to the right and downward. The dimensionless fractions have `DERIVED` provenance and `reported_uncertainty` is `null`.

| Table 2 row | F (x, y) in px | F fraction | Be (x, y) in px | Be fraction |
| ---: | ---: | ---: | ---: | ---: |
| 6 | (306, 792) | 0.03 | (782, 788) | 0.05 |
| 7 | (322, 773) | 0.11 | (798, 762) | 0.15 |
| 9 | (338, 736) | 0.25 | (814, 720) | 0.32 |
| 10 | (353, 685) | 0.46 | (829, 667) | 0.53 |
| 11 | (370, 631) | 0.67 | (846, 611) | 0.75 |
| 12 | (386, 585) | 0.86 | (862, 576) | 0.89 |
| 14 | (403, 562) | 0.95 | (879, 557) | 0.97 |

The horizontal calibration uses `x_px = left + x_BeF2 * (right - left)`. The endpoints in pixels are (226.4, 544.8) for F and (702.5, 1021.0) for Be. The diagnostic checks each marker against all 23 Table 2 labels at 1135 K with an inclusive tolerance of 1 px.

Both panels use `fraction = (799.6 - y_px) / (799.6 - 549.3)`. The diagnostic subtracts the registered fraction from the unrounded result. It also rounds the result to two decimal places using `ROUND_HALF_UP` and compares it with the registered fraction at the same row. The calculation uses only the seven selected compositions, without interpolation.

For the F marker in row 9, `y_px = 736` gives `636 / 2503`. Subtracting the registered fraction `0.25` gives `41 / 10012` before rounding. The reconstructed fraction rounds to `0.25`.

| Diagnostic quantity | Result |
| --- | ---: |
| Markers matching only their registered row | 14/14 |
| Largest absolute horizontal residual | 0.5248 px (F, row 14) |
| Largest absolute fraction residual before rounding | 0.0040950858969236915701158610 (F, row 9) |
| Rounded fractions equal to the registered values | 14/14 |

The JSON report `tr-eif.flibe.smith-2020.be-f-network-diagnostic.v1` stores the per-cell and per-marker results in `derived.cells`. It writes decimal values as fixed-point strings.

### Reproducing the Be-F network report from the repository root

    PYTHONPATH=src python benchmarks/flibe/pim_be_f_network_diagnostic.py
    PYTHONPATH=src python -m pytest -q tests/integration/test_flibe_smith_2020_be_f_network.py tests/integration/test_flibe_registered_be_f_network_sources.py tests/integration/test_flibe_pim_be_f_network_diagnostic.py

## 15. Phase 10.4 Transport Reference Data

| Quantity or method | Source identifier |
| --- | --- |
| Viscosity | `FLIBE-PRIMARY-CANTOR-WARD-MOYNIHAN-1969-VISCOSITY` |
| Thermal conductivity | `FLIBE-PRIMARY-COOKE-1971-THERMAL-CONDUCTIVITY` |
| Variable-gap method | `FLIBE-METHOD-COOKE-1973-VARIABLE-GAP` |
| Electrical conductivity | `FLIBE-PRIMARY-ROBBINS-BRAUNSTEIN-1970-ELECTRICAL-CONDUCTIVITY` |
| Deuterium diffusivity and solubility | `FLIBE-PRIMARY-ANDERL-2004-DEUTERIUM-TRANSPORT` |
| Tritium diffusivity, permeability and solubility | `FLIBE-PRIMARY-CALDERONI-2008-TRITIUM-PERMEATION` |

## 16. Transport Observable Separation

- `viscosity ≠ thermal conductivity`
- `thermal conductivity ≠ electrical conductivity`
- `species diffusivity ≠ permeability`
- `permeability ≠ solubility`
- `hydrogen-isotope diffusivity ≠ Li/Be/F self-diffusivity`

Each record identifies the transported species, observable and experimental or computational method.

## 17. Phase 10.5 Training and Validation Configurations

`dataset_configuration.py` defines `FLiBeDatasetSplit`, `FLiBeDatasetConfiguration` and `validate_flibe_split_isolation`.

`tests/invariants/test_flibe_dataset_configuration_invariants.py` checks identifiers, provenance, source IDs, split labels, isolation and deterministic validation.

`TRAINING/VALIDATION/TEST ≠ -1/0/1`

## 18. Dataset Leakage Invariant

The split contract keeps each configuration, group, trajectory and known parent-derived family within one dataset role.

## 19. Phase 10.6 FLiBe-Specific Resonance Descriptors

| Module | Interfaces | Test in `tests/invariants/` |
| --- | --- | --- |
| `resonance_parameterization.py` | `FLiBeResonanceParameterization`, `ConstantFLiBeResonanceParameters`, `evaluate_resonance_parameters` | `test_flibe_resonance_parameterization_invariants.py` |
| `resonance_descriptor.py` | `FLiBeResonanceDescriptor`, `build_flibe_resonance_descriptor` | `test_flibe_resonance_descriptor_invariants.py` |

The descriptor distinguishes configuration, graph-relative coordination, thermodynamic state, continuous resonance state and provenance.

## 20. FLiBe Resonance Coordinate

The base channels are `phase_order` and `frequency_spread`. Density, temperature, pressure, coordination and ternary state have separate representations.

## 21. Resonance Provenance Boundary

`ParameterProvenance` identifies the origin of the parameters used by the resonance model.

## 22. Phase 10.7 FLiBe-Specific TR-EIP Realization

`tr_eip.py` defines `FLiBeTREIPModel`, `FLiBeTREIPResult` and `append_flibe_resonance_channels`.

`FLiBe atomic geometry → E(3)-equivariant representation → continuous resonance scalar channels → retained -1/0/1 conditioning → conservative scalar energy`

`tests/integration/test_flibe_tr_eip.py` exercises the paths in Sections 23–25.

## 23. Independent Resonance Pathway

`test_resonance_state_changes_energy_with_fixed_ternary_state` compares energies while varying the resonance state at fixed retained ternary state.

## 24. Independent Ternary Pathway

`test_ternary_state_changes_energy_with_fixed_resonance_state` compares energies while varying the retained ternary state at fixed resonance state.

## 25. Active-Neutral TR-EIP Path

`test_active_neutral_has_explicit_nonpassive_conditioning` checks the conditioning for retained `0`. The pending-target test checks that conditioning uses the retained state.

`active neutral ≠ passive absence`

## 26. Phase 10.8 Molecular-Dynamics Validation

`tests/integration/test_flibe_molecular_dynamics_validation.py` uses the TR-EIF MD layer with FLiBe TR-EIP energy and forces. It checks species, composition, atom count, retained state, pending target, resonance state, force changes, post-step resonance rebinding and energy drift.

## 27. MD Comparison Domains

The frozen-state fixture checks `abs(drift) < 1.0e-9` for the change in total energy. Transport, first-principles trajectories, bulk thermodynamics and phase equilibrium have separate observables and source coordinates.

## 28. Phase 10.9 Multiscale Coolant Closure

`multiscale_coolant.py` defines `FLiBeMultiscaleCoolantModel`. Its integration path includes partitioning, reduction, geometry, hierarchy, mesoscale and continuum closures, transport transfer, thermodynamic consistency, uncertainty propagation and engineering boundaries.

- `tests/invariants/test_flibe_multiscale_coolant_invariants.py`
- `tests/integration/test_flibe_multiscale_coolant_closure.py`

## 29. Multiscale Physical Closure

Material-specific coefficients and constitutive relations retain their sources, applicable domains and cross-scale comparison records.

## 30. Ternary Multiscale Boundary

The transfer rule excludes arithmetic averaging of ternary states. The arithmetic result `mean(-1, 1) = 0` and execution of active neutral `0` have distinct definitions.

## 31. Phase 10.10 Experimental and First-Principles Comparison

`reference_comparison.py` defines `FLiBeEvidenceKind`, `FLiBeReferenceObservable`, `FLiBeReferenceComparison` and `compare_flibe_experimental_first_principles`.

`tests/integration/test_flibe_reference_comparison.py` exercises the comparison contract. The input kinds are `EXPERIMENTAL` and `FIRST_PRINCIPLES`.

The contract checks equality of `observable_id`, `composition`, `thermodynamic_state`, `physical_state_id`, `value_unit`, `normalization_id`, `axis`, `axis_unit` and `sample_count`.

The residual convention is `first_principles - experimental`. Outputs include absolute residuals, MAE, RMSE and maximum absolute error.

## 32. Phase 10.10 Source Coordinates

| Source group | Procedure | Coordinates recorded |
| --- | --- | --- |
| Vidrio and Baral | Density diagnostics and correspondence checks | Composition, temperature, pressure and physical-state availability |
| Fayfar | Pair and temperature selection in Section 14 | Species, liquid state, composition, temperature, pressure fields, normalization and observable definitions |

`FLiBeStructureSourceState` retains the signed AIMD cell pressures and the experimental `null` values. `FLiBeThermodynamicState` in `thermodynamic_state.py` accepts finite nonnegative pressure. The Fayfar structural diagnostic returns its differences in the `comparisons` array.

## 33. First-Principles Evidence Boundary

First-principles records identify the method, exchange-correlation treatment, basis or plane-wave settings, convergence controls, composition, state and sampling protocol as applicable.

## 34. Phase 10 Revision Record

Section 6 reproduces the ten implementation and source entries. The matrix at `650f3c6` records Phase 10.3 as `SOURCE_REGISTERED`. For Phase 10.10 it records `CONTRACT_QUALIFIED` for the comparison contract and `REQUIRES_SOURCE` for the scientific comparison.

## 35. Phase 11 Benchmark Matrix

| Item | Requirement | Artifact in `benchmarks/flibe/` | Test in `tests/` | Status at `650f3c6` |
| --- | --- | --- | --- | --- |
| 11.1 | Correctness | `reference_correctness.py` | `determinism/test_flibe_reference_correctness_benchmark.py` | `BENCHMARK_CI_QUALIFIED` |
| 11.2 | Determinism | Repeated benchmark execution | Determinism tests | `BENCHMARK_CI_QUALIFIED` |
| 11.3 | Equivariance | `reference_equivariance.py` | `equivariance/test_flibe_reference_equivariance_benchmark.py` | `BENCHMARK_CI_QUALIFIED` |
| 11.4 | Conservation | `reference_conservation.py` | `conservation/test_flibe_reference_conservation_benchmark.py` | `BENCHMARK_CI_QUALIFIED` |
| 11.5 | Numerical convergence | `reference_numerical_convergence.py` | `numerical/test_flibe_reference_numerical_convergence_benchmark.py` | `BENCHMARK_CI_QUALIFIED` |
| 11.6 | Scaling | `reference_scaling.py` | `determinism/test_flibe_reference_scaling_benchmark.py` | `BENCHMARK_CI_QUALIFIED` |
| 11.7 | Memory | `reference_memory.py` | `numerical/test_flibe_reference_memory_benchmark.py` | `BENCHMARK_CI_QUALIFIED` |
| 11.8 | Runtime | `reference_runtime.py` | `numerical/test_flibe_reference_runtime_benchmark.py` | `BENCHMARK_CI_QUALIFIED` |
| 11.9 | Property reproduction | `reference_property_reproduction.py` | `numerical/test_flibe_reference_property_reproduction_benchmark.py` | `BENCHMARK_CI_QUALIFIED` |
| 11.10 | Cross-model comparison | `reference_cross_model_energy.py` | `integration/test_flibe_reference_cross_model_energy.py` | `BENCHMARK_CI_QUALIFIED` |

The matrix history records `BENCHMARK_IMPLEMENTED` and `REQUIRES_TEST` for 11.9 and `NOT_IMPLEMENTED` for 11.10 before the inventory at `2f29fb821445f95ec4637953d7eded863f04ef46`, Python CI #237 and Schema Validation #204.

## 36. Phase 11.1 Correctness

The reference fixture uses `BENCHMARK` provenance. Checks cover configuration and graph counts, composition, resonance coordinates, retained ternary state, feature width, atomic energies and total energy.

## 37. Phase 11.2 Determinism

Repeated executions compare deterministic JSON output byte for byte. Runtime and memory measurements retain their execution context.

## 38. Phase 11.3 Equivariance

The benchmark applies translation, proper rotation, reflection and an additional axis rotation. It checks graph counts, resonance coordinates, scalar energy invariance and force equivariance.

## 39. Phase 11.4 Conservation

The MD fixture records kinetic, potential and total energy, final signed drift, maximum absolute drift, retained ternary state and resonance coordinates. The fixture specifies the drift bound.

## 40. Phase 11.5 Numerical Convergence

The benchmark refines the coordinate step for second-order central differences and records the reference step, maximum force-component error, reduction ratios and final error.

## 41. Phase 11.6 Scaling

Isolated replicas provide the atom, edge and atomic-energy counts, total energy, energy per replica, composition, resonance coordinates, ternary cardinality and feature width.

## 42. Phase 11.7 Memory Use

`python-tracemalloc` records current and peak traced allocations and peak bytes per atom.

## 43. Phase 11.8 Runtime

After warm-up, repeated `time.perf_counter_ns` measurements yield minimum, median and maximum times and median time per atom.

## 44. Phase 11.9 Property Reproduction

The test runs the Janz density benchmark in a separate interpreter. It uses `density_kg_m3 = 2413.0 - 0.488 * temperature_k` for 67 mol% LiF and 33 mol% BeF2 over 800–1080 K. It checks source composition, temperature interval, density metadata, reference samples, monotonicity, rejection outside the interval and deterministic serialization.

## 45. Property-Specific Comparisons

Density, viscosity, thermal conductivity, electrical conductivity, diffusivity, phase equilibrium and structural observables each retain their own source, domain, units and comparison procedure.

## 46. Phase 11.10 Cross-Model Comparison

`ReferenceEnergyModel` (`REFERENCE-ONE-CHANNEL`) and `FLiBeTREIPModel` (`TR-EIP-RESONANCE-THREE-CHANNEL`) use the same seven-atom Li2BeF4 analytical fixture.

The benchmark records atomic and total energies, signed energy difference, analytical forces, deterministic replay, E(3) energy invariance and force covariance. The test runs a separate process and independently reconstructs the expected energies and forces.

## 47. Cross-Model Comparison Requirements

The comparison uses identical or explicitly mapped atomic configurations, composition, thermodynamic state, observable, units, normalization, model domain and sampling conditions.

## 48. Cross-Model Identity Boundary

The record distinguishes numerical agreement, residuals, observable equivalence under a declared mapping and model identity.

`matching output ≠ identical model`

## 49. Experimental Evidence Matrix

| Observable | Registered source or data | Procedure or source location |
| --- | --- | --- |
| Phase equilibrium | Roy and Romberger | Source register, Section 3 |
| Density | Vidrio et al. (2022), 61 measurements | Section 50 |
| Viscosity | Cantor, Ward and Moynihan | Source register, Sections 5 and 10 |
| Enthalpy and heat capacity | Douglas and Payne, Redkin et al. | Source register, Section 6 |
| Total scattering | Fayfar et al. (2024), six neutron and three X-ray records | Section 14 |
| NMR local structure | Fu et al. (2023), 16 liquid spectra and 64 fitted signals | [Shift calculation](#fu-2023-liquid-ht-nmr-shifts) and source register, Section 11 |
| Solid diffraction | Gardner et al. (2025), solid Li2BeF4 | [Diffraction and density](#gardner-2025-solid-diffraction-and-density) and source register, Section 11 |
| Thermal conductivity | Cooke | Source register, Section 10 |
| Electrical conductivity | Robbins and Braunstein | Source register, Section 10 |
| Deuterium transport | Anderl et al. | Source register, Section 10 |
| Tritium transport | Calderoni et al. | Source register, Section 10 |

## 50. First-Principles Evidence Matrix

### Liquid structure

The Fayfar AIMD states use a periodic 91-atom cell containing 26 Li, 13 Be and 52 F atoms. Six records cover 510 °C and 700 °C. The report retains the electronic-structure settings, cell dimensions, density, sampling protocol and signed cell pressure.

### Density

| Source | Table | Records | Composition |
| --- | --- | ---: | --- |
| Vidrio et al. (2022) | [Experimental density](../../data/reference/flibe_vidrio_2022_density_measurements.json) | 61 | ICP-MS measurement of 33.58 ± 0.05 mol% BeF2 |
| Baral et al. (2021) | [AIMD density](../../data/reference/flibe_baral_2021_aimd_density.json) | 9 | Li2BeF4, 504 atoms |

`benchmarks/flibe/experimental_aimd_density_cross_source_diagnostic.py` uses piecewise linear interpolation within experimental series. The density records retain dataset IDs, values, reported uncertainties and the available state coordinates.

| Module | Test in `tests/integration/` |
| --- | --- |
| `registered_density_sources.py` | `test_flibe_registered_density_sources.py` |
| `registered_density_cross_model.py` | `test_flibe_registered_density_cross_model.py` |
| `rank_two_tr_eip_registered_density_correspondence.py` | `test_flibe_rank_two_tr_eip_registered_density_correspondence.py` |

`benchmarks/flibe/rank_two_tr_eip_registered_density_state_gate.py` records a seven-atom analytical MD fixture, post-barostat density, kinetic temperature, observed signed pressure, source rows, correspondence flags and source fingerprints. The observed pressure and barostat target remain separate. The test is `tests/integration/test_flibe_rank_two_tr_eip_registered_density_state_gate.py`.

## 51. Computational Structural Evidence

The Fayfar NNMD states each contain 208 Li, 104 Be and 416 F atoms. The report stores the two 728-atom states in `states` and six observations in `nnmd`. Their `evidence_kind` is `null`.

`FLIBE-COMPUTATIONAL-SALANNE-2006-NETWORK` identifies the computational reference for Be-F network formation. Experimental, first-principles, NNMD and TR-EIP records retain their method identities.

The [Smith network dataset](#smith-2020-be-f-network-records) uses DOI `10.1016/j.molliq.2019.112165` as its source ID. Its method is `PIM_MD` and its `evidence_kind` is `null`. The [Figure 7 diagnostic](#smith-2020-figure-7-marker-reconstruction) reconstructs the fractions from the registered marker coordinates. Smith et al. cite [Salanne et al.](https://doi.org/10.1021/jp061002u) in Section 4.1.3, reference 26. The dataset records that citation in `related_source`.

## 52. Provenance Admission Matrix

| Label | Role in the matrix |
| --- | --- |
| `PRIMARY_SOURCE` | Directly reported quantity under the recorded conditions |
| `DERIVED` | Explicit transformation of source data |
| `CALIBRATED` | Quantity obtained by a declared calibration |
| `AUTHOR_DEFINED` | Framework-defined construction |
| `BENCHMARK` | Fixed benchmark fixture or result |
| `TEST_FIXTURE` | Synthetic test data |
| `REQUIRES_SOURCE` | Source requirement |
| `REQUIRES_TEST` | Test requirement |

## 53. Source Admission Requirements

Each record identifies the observable, composition, transported species where applicable, temperature, applicable pressure, physical state, method, value or functional form, unit, source ID and location, provenance, reported uncertainty and domain.

The record distinguishes measured, fitted, derived and computational values and identifies any interpolation or extrapolation.

## 54. Comparison Admission Requirements

The comparison checks the observable, composition, thermodynamic and physical states, units, normalization, axis, sample coordinates and sample count. A mapping between different domains records the transformation and its application to the input coordinates.

## 55. Unit Boundary

Each conversion records the source unit, target unit and conversion relation.

## 56. Interpolation Boundary

Interpolation uses an explicit relation permitted within the source domain. Interpolated values carry `DERIVED` provenance.

## 57. Extrapolation Boundary

Values calculated outside the source domain carry an explicit extrapolation designation and retain the original domain limits.

## 58. Experimental and Computational Separation

`experimental ≠ computational`

Each value retains its method and evidence class.

## 59. FLiBe TR-EIP Validation Chain

`FLiBeConfiguration → graph-relative coordination → FLiBeResonanceDescriptor → continuous resonance channels → retained -1/0/1 conditioning → E(3)-equivariant message passing → conservative energy → force/stress or MD → multiscale closure where selected → structured validation`

## 60. Semantic Invariants

- `thermodynamic temperature ≠ resonance frequency`
- `resonance region ≠ ternary state`
- `graph coordination ≠ chemical bond`
- `formal ionic charge ≠ ternary polarity`
- `active neutral 0 ≠ missing`
- `zero energy ≠ active neutral`
- `validation PASS ≠ ternary 1`
- `validation FAIL ≠ ternary -1`

## 61. Validation and Execution State

A comparison records its result separately and preserves the retained ternary state and pending target.

## 62. Benchmark Provenance

Test execution preserves the provenance of `BENCHMARK`, `TEST_FIXTURE` and `PRIMARY_SOURCE` records.

## 63. CI Matrix

### Fayfar 2024 integration tests

Revision `650f3c677753932ff3bf8e512e4f0316fc4ced01`

| Run | Recorded result |
| --- | --- |
| [Python CI #272](https://github.com/maximumberlin76-gif/TR-EIF---Ternary-Resonant-Equivariant-Interatomic-Framework/actions/runs/52156517645) | Four jobs passed. Full self-test reported 10,965 passed and four warnings. |
| [Schema Validation #239](https://github.com/maximumberlin76-gif/TR-EIF---Ternary-Resonant-Equivariant-Interatomic-Framework/actions/runs/52156517523) | 46 passed |

The Python jobs cover the smoke test, structured output, deterministic validation bench and full self-test. The three Fayfar modules in Section 13 account for 447 cases within the full self-test.

The diagnostic test compares JSON bytes from two Python processes with different hash seeds. It checks all 20 nonzero cyclic shifts of the source rows, including the updated row indices and source fingerprint.

### Fu 2023 HT-NMR integration tests

Revision [`b234f484ee76f22c5a7e071632adf4b42949f7a8`](https://github.com/maximumberlin76-gif/TR-EIF---Ternary-Resonant-Equivariant-Interatomic-Framework/commit/b234f484ee76f22c5a7e071632adf4b42949f7a8)

| Run | Job | Recorded result |
| --- | --- | --- |
| [Python CI #280](https://github.com/maximumberlin76-gif/TR-EIF---Ternary-Resonant-Equivariant-Interatomic-Framework/actions/runs/52322036020) | Smoke test | Passed |
| Python CI #280 | Structured output | 14 passed |
| Python CI #280 | Deterministic validation bench | 2,673 passed |
| Python CI #280 | [Full self-test](https://github.com/maximumberlin76-gif/TR-EIF---Ternary-Resonant-Equivariant-Interatomic-Framework/actions/runs/52322036020/job/161818972591) | 11,464 passed, 0 skipped, 4 warnings |
| [Schema Validation #247](https://github.com/maximumberlin76-gif/TR-EIF---Ternary-Resonant-Equivariant-Interatomic-Framework/actions/runs/52322036009) | Complete schema validation | 46 passed |

The `full-self-test.xml` report includes 499 HT-NMR cases across the three Fu modules in Section 13. The four `PytestRemovedIn10Warning` entries concern generator arguments to `parametrize` in [the pressure-coupled E(3) tests](../../tests/integration/test_flibe_rank_two_tr_eip_pressure_coupled_e3.py).

The diagnostic tests recompute all 64 contributions using rational arithmetic. They check the original row order and 15 nonzero cyclic shifts, track the row indices and source fingerprint, and compare the JSON bytes from processes with `PYTHONHASHSEED` values 1 and 73.

### Gardner 2025 solid diffraction integration tests

Revision [`796c2b74fae9a1818d9dd22d37d7c0417dd627ee`](https://github.com/maximumberlin76-gif/TR-EIF---Ternary-Resonant-Equivariant-Interatomic-Framework/commit/796c2b74fae9a1818d9dd22d37d7c0417dd627ee)

| Run | Job | Recorded result |
| --- | --- | --- |
| [Python CI #287](https://github.com/maximumberlin76-gif/TR-EIF---Ternary-Resonant-Equivariant-Interatomic-Framework/actions/runs/52403651193) | Smoke test | Passed |
| Python CI #287 | Structured output | 14 passed |
| Python CI #287 | Deterministic validation bench | 2,673 passed |
| Python CI #287 | [Full self-test](https://github.com/maximumberlin76-gif/TR-EIF---Ternary-Resonant-Equivariant-Interatomic-Framework/actions/runs/52403651193/job/162098154295) | 11,627 passed, 0 skipped, 4 warnings |
| [Schema Validation #254](https://github.com/maximumberlin76-gif/TR-EIF---Ternary-Resonant-Equivariant-Interatomic-Framework/actions/runs/52403651131) | Complete schema validation | 46 passed |

The three Gardner modules in Section 13 account for 163 cases in `full-self-test.xml`. The four `PytestRemovedIn10Warning` entries concern generator arguments to `parametrize` in [the pressure-coupled E(3) tests](../../tests/integration/test_flibe_rank_two_tr_eip_pressure_coupled_e3.py).

The diagnostic tests use rational arithmetic to check the density at 459 °C. Test fixtures vary the printed coefficients at 400 °C and 459 °C to check the sign of the differences. The replay test compares JSON bytes from processes with `PYTHONHASHSEED` values 1 and 73.

### Smith 2020 Be-F network integration tests

Revision [`abac53d0958d9d6fe6a54a9f0104c25220e5d082`](https://github.com/maximumberlin76-gif/TR-EIF---Ternary-Resonant-Equivariant-Interatomic-Framework/commit/abac53d0958d9d6fe6a54a9f0104c25220e5d082)

| Run | Job | Recorded result |
| --- | --- | --- |
| [Python CI #295](https://github.com/maximumberlin76-gif/TR-EIF---Ternary-Resonant-Equivariant-Interatomic-Framework/actions/runs/52863874050) | Smoke test | Passed |
| Python CI #295 | Structured output | 14 passed |
| Python CI #295 | Deterministic validation bench | 2,673 passed |
| Python CI #295 | [Full self-test](https://github.com/maximumberlin76-gif/TR-EIF---Ternary-Resonant-Equivariant-Interatomic-Framework/actions/runs/52863874050/job/163652006774) | 11,933 passed, 0 skipped, 4 warnings |
| [Schema Validation #262](https://github.com/maximumberlin76-gif/TR-EIF---Ternary-Resonant-Equivariant-Interatomic-Framework/actions/runs/52863874102) | Complete schema validation | 46 passed |

The three Smith network modules in Section 13 account for 306 cases in `full-self-test.xml`. The four `PytestRemovedIn10Warning` entries concern generator arguments to `parametrize` in [the pressure-coupled E(3) tests](../../tests/integration/test_flibe_rank_two_tr_eip_pressure_coupled_e3.py).

The diagnostic tests use rational arithmetic to check the cell compositions and marker fractions. They exercise neighboring composition labels, the one-pixel tolerance, half-up rounding, changes in ion counts and reordered rows. The replay test compares JSON bytes from processes with `PYTHONHASHSEED` values 1 and 73.

## 64. Clean-Runner Evidence

The CI record associates each workflow, job, test count, warning count and result with the tested commit.

## 65. Local Snapshot Evidence

The repository ZIP is the reference snapshot for local review. Local checks and CI runs retain separate revision and execution records. Differences between snapshots are tracked by file and revision.

At `b234f48`, the local HT-NMR run returned 499 passed. The test names and parameter IDs matched the HT-NMR entries in the Python CI #280 report. The diagnostic produced identical UTF-8 JSON bytes on Python 3.12.16 and 3.13.5 with LF line endings and a final newline. The output SHA-256 was `d9f8a14a18ad45bdbf7b06d02f07a4d7cd054faa232eab2b82fc8444afe8f4e5`.

At `796c2b7`, all 163 local Gardner cases passed. Their test names and parameter IDs matched the Gardner entries in Python CI #287. Python 3.12.16 and 3.13.5 produced identical UTF-8 JSON bytes with LF line endings and a final newline. The output SHA-256 was `7e34aadbb2ff5c2e72cb068c7fd81714efd81e1184f92e7f82dc1077572474a3`.

At `abac53d`, all 306 local Smith network cases passed on Python 3.12.16 and 3.13.5. Their test names and parameter IDs matched the Smith network entries in Python CI #295. Both interpreters produced identical UTF-8 JSON bytes with LF line endings and a final newline. The output SHA-256 was `bf8ef47be6ef9be978def13de4fff62040dd10dacaedf0a837332176dc8c2991`.

## 66. Source and Comparison Inventory

| Item | Recorded data at `650f3c6` |
| --- | --- |
| 10.3 | `data/reference/` contains the Fayfar liquid structure table. The Fu NMR and Gardner solid diffraction entries appear in the source register. |
| 10.4 | Section 10.2 of the source register lists hydrogen-isotope transport data. It lists no experimental self-diffusion coefficients for Li, Be or F. |
| 10.10 | Section 31 lists the contract fields. Sections 14, 32 and 50 report the coordinates used by the structural and density procedures. |

At `b234f48`, Phase 10.3 also includes the Fu liquid HT-NMR dataset, record loader and chemical shift diagnostic in Sections 13–14. Section 63 identifies the test runs.

At `796c2b7`, Phase 10.3 includes the Gardner solid diffraction dataset, record loader and diagnostic in Sections 13–14. Section 63 identifies the test runs.

At `abac53d`, Phase 10.3 includes the Smith Be-F network dataset, record loader and diagnostic in Sections 13–14. Section 51 identifies the computational method and related source. Section 63 identifies the test runs.

## 67. Revision Rule

A change of status references the corresponding artifact and revision. The criterion for `BENCHMARK_CI_QUALIFIED` is execution of the benchmark by a committed test in CI. A source comparison records the independent inputs, coordinates, procedure and results.

## 68. Evidence Identity

- `similar evidence ≠ required evidence`
- `related test ≠ missing qualification test`
- `comparison contract ≠ completed comparison`

## 69. Phase Closure Rule

The master plan specifies the evidence for each item. Phase closure requires the records for every required item, with separate entries for implementation and physical data where both apply.

## 70. Phase 10 Revision Index

Section 6 lists items 10.1–10.10. Section 34 identifies the status entries for structural data and experimental comparisons. Section 66 indexes the corresponding source records.

## 71. Phase 11 Revision Index

Section 35 lists items 11.1–11.10. Sections 36–46 describe the benchmark procedures, including the Janz density correlation and the seven-atom energy and force comparison.

## 72. Phase 12 Release Review

The release review covers scientific claims, citations, schemas, reproducibility, benchmark records, source records and unresolved entries. Each entry retains its recorded status and revision.

## 73. Core FLiBe Validation Invariants

1. Exact composition identity.
2. Explicit species identity.
3. Formal charge separation from ternary state.
4. Thermodynamic state separation from resonance state.
5. Resonance state separation from ternary state.
6. Active neutral `0` as an executed state.
7. Prohibition of direct committed opposite-polarity transitions.
8. Pending target separation.
9. E(3) geometry preservation.
10. Conservative energy semantics.
11. Force-gradient semantics.
12. Stress-convention semantics.
13. No hidden resonance evolution in generic MD.
14. No hidden ternary evolution in generic MD.
15. No arithmetic ternary averaging across scales.
16. Source provenance preservation.
17. Experimental and computational evidence separation.
18. Benchmark and test-fixture separation from physical evidence.
19. Dataset split isolation.
20. Validation status separation from ternary state.
21. Source-domain enforcement.
22. Unit compatibility.
23. Comparison-domain compatibility.
24. Similarity does not establish identity.

## 74. Related Artifacts

- [Scientific validation plan](scientific_validation_plan.md)
- [Mathematical validation plan](mathematical_validation_plan.md)
- [Numerical validation plan](numerical_validation_plan.md)
- [Invariant validation plan](invariant_validation_plan.md)
- [Reproducibility plan](reproducibility_plan.md)
- [FLiBe source register](../references/flibe_sources.md)

## 75. Summary

The matrix records source provenance, executable tests and scientific comparisons separately. For Fayfar Table I, the diagnostic reads 21 records across seven states and returns six first-peak differences and one coordination-number difference.

For Fu Tables S1–S6, the diagnostic computes 16 weighted shifts from 64 fitted signals. The rounded values match all eight averages in Table S3 and all eight in Table S6.

For Gardner solid Li2BeF4, the diagnostic derives 18 formula units per cell and a thermal expansion ratio of 1.54. At 459 °C, both representations of the reported density fit give 2129.215 kg/m³.

For the seven Smith simulation cells at 1135 K, the ion counts sum to the reported totals and the net formal charge is zero in each cell. All 14 markers match their Table 2 rows uniquely. The reconstructed F and Be fractions match all 14 registered values after rounding to two decimal places.
