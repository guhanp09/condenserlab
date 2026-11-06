# CondenserLab engineering report

## 1. Executive summary

A compact pull-through condenser airflow assembly was developed with four reproducible shroud geometries. This report uses **analytical predictions**, not measured performance. All candidates tie in the lumped model. Retain baseline for simplicity. No geometric improvement or CFD ranking has been established.

Execution status: 4/4 CAD variants exported and checked. CFD comparison not used in this report. Three-level baseline/selected-candidate mesh verification not established for both designs. **No physical hardware was built or tested.**

**Numerical study incomplete:** the accepted coarse CFD subset contains baseline, tapered. See the [verified CFD supplement](verified_cfd_summary.md). Other designs/refinement levels failed the fixed numerical gates. No four-design CFD optimum or mesh independence is established.

## Key Quantitative Findings

- Baseline reference airflow: **0.239 m³/s**; core pressure loss **49.2 Pa** at 43°C reference air properties.
- Fan hydraulic power: **13.9 W**; estimated electrical input **39.7 W**, assuming combined efficiency 0.35.
- At 50°C ambient and fixed 60°C hot side, baseline heat rejection is **1568 W**; rejecting 2.5 kW requires **65.9°C** under the stated UA law.

These are model outputs based on assumed fan/core data. Table precision is for audit, not a claim of measurement accuracy.

## 2. Problem definition and boundary conditions

The enclosure is 424 × 424 × 400 mm, with a sealed 420 × 420 × 40 mm gross core and a 300 mm fan. Fan-tip radial clearance is 2 mm. The core begins 40 mm downstream of the enclosure inlet. The fan plane is at x=400 mm and the shroud begins at x=280 mm. Core-to-fan spacing is 320 mm from the trailing face. The air inlet and fan discharge are the two flow openings; a sealed baffle supports the shroud inlet.

The CFD domain uses **quarter symmetry** (y≥0, z≥0) and is a **ducted qualification model** with an 840 mm upstream extension. Two symmetry boundaries suppress asymmetric modes; full assembly flux and polygon areas are four times the quadrant quantities. It does not resolve a free outdoor jet, external crosswind, thermal buoyancy, or outdoor hot-air recirculation. The exit fan boundary represents an ideal puller without blades, hub blockage, swirl, or tip leakage. CAD tip gap is geometric clearance, not a validated leakage prediction. These restrictions limit transfer of the ranking to a commercial outdoor unit.

## 3. First-principles model

All dimensions, fan pressure-flow pairs, resistance data, UA and efficiency are explicitly **engineering assumptions**. None are attributed to a manufacturer. See [parameter and source register](../docs/assumptions.md) and [governing equations](../docs/physics.md). Configurations are SI; FreeCAD/STEP geometry is in mm, while meshing/STL coordinates are in m.

The fan operating point is the unique intersection of a monotone, piecewise-linear assumed fan curve with core and lumped entry/exit losses. The gross-area porous law is Δp=12U+18U|U| Pa at reference properties. Darcy–Forchheimer conversion is d=a/(μL), f=2b/(ρL), so the volumetric momentum sink is −(μd+ρf|U|/2)U. Intrinsic coefficients remain fixed when analytical air properties change. Fan hydraulic power is QvΔp; electrical power divides by an assumed combined 0.35 efficiency. Neither is measured power.

## 4. Mechanical design

A has a straight 120 mm shroud; B adds a 12 mm rounded entry; C contracts from a 360 mm inlet bore to 304 mm; D combines the enlarged inlet with the 12 mm lip (367 mm entry). The R12 mm lip sweeps 45° and is approximated by four straight axial segments, shared by CAD and mesh; its maximum circular chord error is 0.058 mm. B has a 311 mm entry. A full 90° blend was rejected because the simple body-fitted mesh could not satisfy its quality gates. Local radial refinement and axial grading resolve the retained blend. The taper is converging in the flow direction. All outlet bores, mounting flanges and fan speeds are common.

Native FeaturePython objects expose editable shroud dimensions. Source configuration regenerates the complete assembly. Validity, volume and physical-part interference checks are saved with each variant. Core and fan solids are labelled reference envelopes, and are excluded from wall-solid interpretation. Drawings specify envelope, bore, lip, length, material thickness and hole pattern. The frame and shroud are manufacturable from folded 2 mm sheet and printed radial-wall sections, respectively. The generic hole pattern must be adapted to purchased hardware before release.

![Actual CAD tessellation](figures/four_designs.png)

## 5. CFD methodology

The executable workflow targets Debian OpenCFD OpenFOAM **v1912**, steady incompressible `porousSimpleFoam`, k–ω SST and gross-area Darcy–Forchheimer porous resistance with the solver’s native explicit treatment. A structured O-grid is fitted to the square enclosure and circular shroud; it avoids STL snapping uncertainty and preserves the same axial contour used in FreeCAD. The porous region is not fin resolved. Transverse d and f are assumed 20 times the axial values; no individual fins are modelled.

Inlet total pressure is zero gauge. Each CFD trial uses a fixed fan suction pressure, converted from Pa to kinematic pressure by dividing by reference density. A safeguarded outer secant solve matches the resulting full-assembly airflow to the shared fan curve within 0.5% pressure error. Each pressure trial must pass the convergence/conservation gates independently. This is an ideal pressure fan representation, not a prescribed-flow boundary. Trial pressures, complete inputs, warm-start fields and solver logs are retained. Enclosure/shroud walls are no-slip; upstream extension walls are slip. Inlet turbulence is k=0.00375 m²/s² and ω=3 s⁻¹, representative of assumed 5% intensity at 1 m/s. Wall functions are used without sublayer resolution. Recorded y+ must be reviewed; low local y+ and separation introduce model uncertainty.

The mesh uses nominal 20, 14 and 10 mm spacings, with added axial resolution across the porous core. Cell counts and actual `checkMesh` logs are stored per run. Pressure uses an unlimited linear gradient to preserve the porous balance; velocity gradient limiting is applied separately. No conclusions rely on rejected development runs.

## 6. Verification

Software verification covers mass flow, dimensional conversion, fan equilibrium, energy conservation, epsilon limits, finite-capacity water/air heat exchange, invalid parameters, surface integration, result gates, ranking and experimental uncertainty. Run `condenserlab verify` for the current test count and results.

CFD acceptance requires `Mesh OK`, final first-solve initial residuals ≤10⁻⁵ for p, Ux, Uy, Uz, k and ω; maximum local velocity change, normalized by mean speed and extrapolated to 20 iterations, ≤0.5%; inlet/outlet imbalance ≤0.5%; final 20-iteration flow range ≤0.5%; core sampled flux within 1% of outlet; valid fan range; finite pressure loss; and final-time sampled fields. Core reverse flow above 0.1% blocks fresh-air thermal coupling. A solver exit alone is insufficient. Residuals, bounding events, warnings and conservation metrics are retained.

Mesh verification compares adjacent coarse/medium/fine airflow and core pressure loss, with a fixed 5% criterion. It is a refinement screening test, not a Richardson extrapolation or formal GCI estimate. A separate uniform-flow porous-duct check tests the implemented pressure law. Rejected attempts and their reasons are summarized in [execution notes](../docs/execution.md).

No accepted CFD comparison is used in this report.

## 7. Coupled thermal performance

Each quadrant CFD surface polygon, with its area multiplied by four for the mirrored full assembly, becomes a parallel heat-exchanger patch. A reported global normalization corrects the sub-1% sampled-flux reconstruction error to match conserved outlet mass flow; the relative distribution is preserved. Each patch uses its own superficial velocity and area. UA is apportioned by area and scaled with local mass flux to power 0.65; G=ΣCᵢ[1−exp(−UAᵢ/Cᵢ)]. Heat rejection is G(Th−Ta), and required hot temperature for duty is Ta+Q/G. The reference UA is assumed 230 W/K at 0.220 m³/s. A stagnant patch receives no forced-convection credit. Lateral heat spreading, hot-side resistance, finite refrigerant temperature glide and radiation are omitted.

The same volumetric flow distribution is reused at 35/43/50°C, with ideal-gas density, Sutherland viscosity for property calculations, and mass-flux UA correction. The small viscosity-driven change in fan operating flow is omitted in this post-processing comparison. The analytical sensitivity file evaluates fan/core perturbations; it is not a substitute for repeated CFD.

| ambient_c | heat_rejection_w | required_hot_c | effectiveness | effective_ua_w_k |
|---|---|---|---|---|
| 35 | 4.07e+03 | 50.4 | 0.592 | 247 |
| 43 | 2.71e+03 | 58.7 | 0.595 | 242 |
| 50 | 1.57e+03 | 65.9 | 0.598 | 239 |

![Thermal performance](figures/thermal_vs_ambient.png)

Air-heating feedback into CFD density, viscosity and fan pressure is omitted; this one-way approximation is another uncertainty when judging small geometric gains. The falling temperature approach, not a simulated compressor, controls the fixed-hot-temperature result. At fixed duty, the required hot-side temperature rises with ambient. This is air-side condenser analysis; **whole-system COP and seasonal efficiency are not predicted**.

## 8. Candidate comparison and uncertainty

| design | flow_m3_s | core_pressure_pa | uniformity_gamma | heat_rejection_w | estimated_electric_w | required_hot_c | heat_per_electric_w_change_pct |
|---|---|---|---|---|---|---|---|
| baseline | 0.239 | 49.2 | 1 | 2.71e+03 | 39.7 | 58.7 | 0 |
| rounded | 0.239 | 49.2 | 1 | 2.71e+03 | 39.7 | 58.7 | 0 |
| tapered | 0.239 | 49.2 | 1 | 2.71e+03 | 39.7 | 58.7 | 0 |
| combined | 0.239 | 49.2 | 1 | 2.71e+03 | 39.7 | 58.7 | 0 |

The nominal numerical leader and prototype selection are distinguished. `configs/selection.yaml` prefers lower manufacturing complexity within a 2% objective indifference band. This is an explicit engineering choice, not a confidence interval. The table also records the candidate efficiency that would tie the baseline; design-specific efficiency uncertainty can reverse the objective ranking.

The heat/electrical-watt objective is accompanied by fixed-duty required hot temperature and a Pareto flag. Pressure ≤180 Pa, fan input ≤120 W and heat rejection ≥1.5 kW at the 43°C reference case are explicit screening constraints. Manufacturing complexity is scored A=1, B=C=2, D=3. These are relative process judgments, not cost measurements.

Sensitivity cases perturb fan pressure ±10%, core coefficients ±20%, UA ±20%, efficiency 0.25–0.45 and the UA exponent 0.5–0.8. Distribution cases compare uniform flow and an extreme two-zone stagnation case at equal volume flow. For CFD sensitivities, analytical operating-point ratios scale the fixed CFD profile; these are labelled analytical sensitivity results. Fan power is evaluated from the assumed fan curve at that same integrated profile flow, with the scenario efficiency. It is not taken from a different analytical airflow. Shared uncertainties cannot establish the uncertainty of a small geometric difference. Mesh screening, turbulence choice, unmodelled fan details and geometry-specific experimental error remain separate uncertainties.

![Trade-offs](figures/candidate_tradeoff.png)

Recommendation: All candidates tie in the lumped model. Retain baseline for simplicity. No geometric improvement or CFD ranking has been established.

## 9. Prototype validation and manufacture

The low-voltage validation fixture uses a 120 mm DC fan, interchangeable printed shroud, generic 140 mm radiator interface, an open vented water loop, temperature sensors, airflow measurement, pressure taps and voltage/current measurement. A finite-capacity, both-fluids-unmixed crossflow epsilon–NTU approximation is implemented for this water-to-air mode; an isothermal refrigerant formula must not be reused for a finite water capacity rate. Radiator UA and resistance must be measured or fitted from independent calibration before prediction validation.

See [assembly guide](assembly_guide.md), [test protocol](../experiments/test_rig/protocol.md), [BOM](bom.csv), [rig drawing](../experiments/test_rig/sensor_layout.svg), and [data schema](../experiments/acquisition/schema.md). Measurement uncertainties are one-standard-deviation inputs. Water heat, air energy closure, electrical power, signed prediction errors, relative RMS errors and propagated uncertainties are calculated automatically. Differential temperature uncertainty is supplied directly so common calibration offsets are not blindly counted twice.

**Physical testing was not performed.** The only included readings are isolated, explicitly labelled synthetic software fixtures under `tests/fixtures/`. They are not engineering measurements or validation evidence. Indicative material cost is unreported because no defensible quotations were collected; the INR cost cells are blank.

## 10. Conclusions and evidence-backed achievements

1. A tested first-principles airflow/thermal model produces fan equilibrium and three high-ambient evaluations; evidence: `reports/results/analytical/baseline.json`, configuration hashes and the automated tests.
2. 4 full-scale parametric FreeCAD variants were actually generated, exported to STEP/SI STL and checked; evidence: `cad/exports/*/geometry_checks.json` and native `.FCStd` files.
3. The actual OpenFOAM manufactured porous-duct check gives 95.94 Pa against 96.00 Pa from the declared law (0.062% error); evidence: validation/analytical/porous_verification.json and porous_duct solver logs. This verifies the pressure-law implementation, not assembly accuracy.

Available figures: operating_point, thermal_vs_ambient, heat_vs_power, candidate_tradeoff, uniformity_vs_thermal, sensitivity, baseline_cad, four_designs, mesh_independence. Figures requiring additional verified cases: cfd_velocity, cfd_pressure, core_face_velocity, convergence.

The remaining restrictions are engineering limits of this study, not evidence of commercial product performance. See [limitations](limitations.md). Full run configurations, software environment and solver versions are retained with outputs.

## Accepted CFD evidence and unresolved verification

Actual accepted CFD results are reported separately in the [verified CFD supplement](verified_cfd_summary.md). They do not fill gaps in the analytical four-design table. Consult the [execution status](execution_status.json) for rejected and incomplete runs. No mesh-independent four-design optimum is claimed.
