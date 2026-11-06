"""Automatically regenerate engineering figures and a traceable concise report."""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.collections import PolyCollection
from mpl_toolkits.mplot3d.art3d import Poly3DCollection

from condenserlab.cfd.postprocess import latest_surfaces
from condenserlab.config import design_names, load_design
from condenserlab.optimization.comparison import compare, sensitivity
from condenserlab.provenance import write_json
from condenserlab.thermal.models import (
    air_properties,
    fan_pressure,
    operating_point,
    system_pressure,
)


def _save(fig, folder: Path, name: str, made: list):
    fig.savefig(folder / f"{name}.png", dpi=170, bbox_inches="tight")
    plt.close(fig)
    made.append(name)


def _cad_axes(ax, root: Path, name: str):
    colors = {
        "shroud": "#2a8495",
        "core": "#ce9b42",
        "enclosure": "#70849a",
        "baffle": "#c5cdd7",
        "fanEnvelope": "#383d48",
        "feet": "#526274",
    }
    for component, color in colors.items():
        data = json.loads((root / "cad/exports" / name / f"{component}_triangles.json").read_text())
        points = np.array(data["points_m"]) * 1000
        polygons = points[np.array(data["triangles"])]
        collection = Poly3DCollection(
            polygons,
            facecolor=color,
            edgecolor="none",
            alpha=0.12 if component == "enclosure" else 0.85,
        )
        ax.add_collection3d(collection)
    ax.set(
        xlim=(0, 400),
        ylim=(-230, 230),
        zlim=(-230, 230),
        xlabel="x [mm]",
        ylabel="y [mm]",
        zlabel="z [mm]",
    )
    ax.set_box_aspect((400, 460, 460))
    ax.view_init(elev=22, azim=-38)
    ax.set_title(load_design(name, root)["label"], fontsize=10)
    ax.tick_params(labelsize=8)
    ax.xaxis.label.set_size(8)
    ax.yaxis.label.set_size(8)
    ax.zaxis.label.set_size(8)
    ax.zaxis.labelpad = 0


def figures(root: Path, source: str, level: str = "medium") -> dict:
    out = root / "reports/figures"
    out.mkdir(parents=True, exist_ok=True)
    made, unavailable = [], []
    plt.rcParams.update(
        {
            "font.size": 10,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "figure.figsize": (7.3, 4.4),
            "axes.grid": True,
            "grid.alpha": 0.18,
            "savefig.facecolor": "white",
        }
    )
    names = design_names(root)
    data_dir = root / "reports/results" / source
    frame = pd.read_csv(data_dir / "comparison.csv")
    c = load_design("baseline", root)
    air = air_properties(43, c["conditions"])
    q = np.linspace(0, 0.306, 300)
    fig, ax = plt.subplots()
    ax.plot(q, [fan_pressure(float(x), c, air) for x in q], label="Assumed fan curve")
    ax.plot(q, [system_pressure(float(x), c, air) for x in q], label="Lumped system estimate")
    point = operating_point(c)
    ax.scatter(
        [point.flow_m3_s], [point.fan_pressure_pa], label="Analytical intersection", zorder=4
    )
    if source == "cfd":
        ax.scatter(
            frame.flow_m3_s, frame.fan_pressure_pa, marker="x", s=60, label="Verified CFD points"
        )
    ax.set(
        xlabel="Volumetric airflow [m³/s]",
        ylabel="Pressure rise/loss [Pa]",
        title="43°C reference air · fixed assumed fan speed",
    )
    ax.legend()
    _save(fig, out, "operating_point", made)
    results = [json.loads((data_dir / f"{n}.json").read_text()) for n in names]
    fig, axs = plt.subplots(1, 2, figsize=(10, 4.2))
    for r in results:
        t = pd.DataFrame(r["thermal"])
        for ax, key in zip(axs, ("heat_rejection_w", "required_hot_c"), strict=True):
            ax.plot(t.ambient_c, t[key], marker="o", label=r["design"])
    axs[0].set(ylabel="Air-side heat rejection [W]", title="Hot side fixed at 60°C")
    axs[1].set(ylabel="Required isothermal hot side [°C]", title="Heat duty fixed at 2.5 kW")
    for ax in axs:
        ax.set_xlabel("Ambient [°C]")
        ax.legend(fontsize=8)
    fig.suptitle(source.upper() + " · mass-flux UA scaling, constant volumetric flow")
    fig.tight_layout()
    _save(fig, out, "thermal_vs_ambient", made)
    for name, xkey, ykey, xl, yl in (
        (
            "heat_vs_power",
            "estimated_electric_w",
            "heat_rejection_w",
            "Estimated fan electrical input [W]",
            "Heat rejection at 43°C [W]",
        ),
        (
            "candidate_tradeoff",
            "heat_per_electric_w",
            "required_hot_c",
            "Heat rejection / estimated fan electrical input [W/W]",
            "Required hot side at 2.5 kW [°C]",
        ),
        (
            "uniformity_vs_thermal",
            "uniformity_gamma",
            "heat_rejection_w",
            "Area-weighted velocity uniformity γ [−]",
            "Heat rejection at 43°C [W]",
        ),
    ):
        fig, ax = plt.subplots()
        for _, row in frame.iterrows():
            ax.scatter([row[xkey]], [row[ykey]], s=45)
            ax.annotate(
                row.design,
                (row[xkey], row[ykey]),
                xytext=(5, 5),
                textcoords="offset points",
                fontsize=8,
            )
        ax.set(
            xlabel=xl,
            ylabel=yl,
            title=source.upper() + " · same fan speed, efficiency assumed 0.35",
        )
        if name == "heat_vs_power":
            ax.set_xlim(0, frame.estimated_electric_w.max() * 1.2)
            ax.set_ylim(0, frame.heat_rejection_w.max() * 1.2)
        elif name == "uniformity_vs_thermal":
            ax.set_xlim(0, 1.02)
            ax.set_ylim(0, frame.heat_rejection_w.max() * 1.2)
        if source == "analytical":
            ax.text(
                0.02,
                0.02,
                "All four points coincide; uniform airflow is assumed.",
                transform=ax.transAxes,
                fontsize=8,
            )
        _save(fig, out, name, made)
    sensitivities = sensitivity(c, root, source, level)
    fig, ax = plt.subplots(figsize=(9, 5))
    ax.barh(sensitivities.scenario, sensitivities.heat_rejection_w, color="#2a8495")
    ax.set(
        xlabel="Heat rejection at 43°C, hot side 60°C [W]",
        title="Assumption sensitivity · analytical flow scaling",
    )
    _save(fig, out, "sensitivity", made)
    cad_available = all((root / "cad/exports" / n / "geometry_checks.json").exists() for n in names)
    if cad_available:
        fig = plt.figure(figsize=(7, 6))
        _cad_axes(fig.add_subplot(111, projection="3d"), root, "baseline")
        fig.suptitle("FreeCAD solid tessellation · baseline · fan shown as reference envelope")
        _save(fig, out, "baseline_cad", made)
        fig = plt.figure(figsize=(11, 9))
        for i, name in enumerate(names):
            _cad_axes(fig.add_subplot(2, 2, i + 1, projection="3d"), root, name)
        fig.suptitle("Four generated FreeCAD assemblies · common scale")
        _save(fig, out, "four_designs", made)
    else:
        unavailable += ["baseline_cad", "four_designs"]
    if source == "cfd":
        surfaces = {n: latest_surfaces(root / "cfd/cases" / n / level)[1] for n in names}
        for name, surfname, field, components, label in (
            ("cfd_velocity", "center", "U", (0, 1), "Velocity magnitude [m/s]"),
            ("cfd_pressure", "center", "p", (0, 1), "Static gauge pressure [Pa]"),
            ("core_face_velocity", "coreFace", "U", (1, 2), "Core axial velocity [m/s]"),
        ):
            vals = {}
            for n in names:
                s = surfaces[n][surfname]
                vals[n] = (
                    np.linalg.norm(s.fields[field], axis=1)
                    if field == "U" and surfname == "center"
                    else s.fields[field][:, 0] * (air.rho if field == "p" else 1)
                )
            low, high = min(v.min() for v in vals.values()), max(v.max() for v in vals.values())
            fig, axs = plt.subplots(2, 2, figsize=(10, 7), constrained_layout=True)
            for ax, n in zip(axs.flat, names, strict=True):
                s = surfaces[n][surfname]
                base_polygons = [s.points[ids][:, list(components)] for ids in s.polygons]
                signs = (
                    [(1, 1), (1, -1)]
                    if surfname == "center"
                    else [(1, 1), (-1, 1), (1, -1), (-1, -1)]
                )
                polygons = [poly * np.array(sign) for sign in signs for poly in base_polygons]
                coll = PolyCollection(
                    polygons,
                    array=np.tile(vals[n], len(signs)),
                    cmap="viridis",
                    edgecolor="none",
                    clim=(low, high),
                )
                ax.add_collection(coll)
                ax.autoscale_view()
                ax.set_aspect("equal")
                ax.set(
                    title=n,
                    xlabel="x [m]" if surfname == "center" else "y [m]",
                    ylabel="y [m]" if surfname == "center" else "z [m]",
                )
            fig.colorbar(coll, ax=axs.ravel().tolist(), label=label)
            fig.suptitle("Steady SST · reflected quadrant symmetry · 43°C · common color scale")
            _save(fig, out, name, made)
        fig, ax = plt.subplots()
        for n in names:
            history = pd.read_csv(root / "cfd/cases" / n / level / "convergence.csv")
            ax.plot(history.iteration, history.flow_out_m3_s, label=n)
        ax.set(
            xlabel="SIMPLE iteration [−]",
            ylabel="Outlet airflow [m³/s]",
            title="Actual solver convergence histories",
        )
        ax.legend()
        _save(fig, out, "convergence", made)
    else:
        unavailable += ["cfd_velocity", "cfd_pressure", "core_face_velocity", "convergence"]
    mesh = list((root / "validation/mesh_independence").glob("*.json"))
    if mesh and any(json.loads(file.read_text())["metrics"] for file in mesh):
        fig, axs = plt.subplots(1, 2, figsize=(10, 4))
        for file in mesh:
            result = json.loads(file.read_text())
            for ax, key, label in zip(
                axs,
                ("flow_m3_s", "core_pressure_pa"),
                ("Airflow [m³/s]", "Core pressure loss [Pa]"),
                strict=True,
            ):
                ax.plot(
                    [m["mesh_cells"] for m in result["metrics"]],
                    [m[key] for m in result["metrics"]],
                    "o-",
                    label=f"{result['design']} ({len(result['metrics'])}/3 verified)",
                )
                ax.set(xlabel="Actual mesh cell count [−]", ylabel=label)
                ax.legend()
        fig.suptitle("Mesh refinement attempts · legend shows verified levels · criterion 5%")
        _save(fig, out, "mesh_independence", made)
    else:
        unavailable += ["mesh_independence"]
    manifest = {
        "source": source,
        "mesh_level": level,
        "generated": made,
        "unavailable_not_fabricated": unavailable,
    }
    write_json(out / "figure_manifest.json", manifest)
    return manifest


def _table(frame: pd.DataFrame, columns: list[str]) -> str:
    # Avoid optional tabulate dependency.
    rows = ["| " + " | ".join(columns) + " |", "|" + "---|" * len(columns)]
    for _, row in frame.iterrows():
        rows.append(
            "| "
            + " | ".join(
                f"{row[k]:.3g}" if isinstance(row[k], (float, np.floating)) else str(row[k])
                for k in columns
            )
            + " |"
        )
    return "\n".join(rows)


def report(root: Path, source: str, level: str = "medium") -> None:
    decision = compare(root, source, level)
    manifest = figures(root, source, level)
    directory = root / "reports/results" / source
    frame = pd.read_csv(directory / "comparison.csv")
    baseline = json.loads((directory / "baseline.json").read_text())
    thermal = pd.DataFrame(baseline["thermal"])
    p = baseline["airflow"]
    cad_count = sum(
        (root / "cad/exports" / n / "geometry_checks.json").exists() for n in design_names(root)
    )
    mesh_results = [
        json.loads(p.read_text()) for p in (root / "validation/mesh_independence").glob("*.json")
    ]
    mesh_passed = len(mesh_results) >= 2 and all(m["passed"] for m in mesh_results)
    best = decision["provisional_candidate"]
    if source == "cfd":
        candidate = frame[frame.design == best].iloc[0]
        improvement = float(candidate.heat_per_electric_w_change_pct)
        eta_tie = float(candidate.efficiency_to_tie_baseline)
        recommendation = (
            f"Select {best} as the provisional prototype candidate: {improvement:+.2f}% heat per "
            f"estimated fan watt versus baseline under the assumed common efficiency. "
            + decision["decision"]
            + " "
            + (
                "Both required mesh studies passed. "
                if mesh_passed
                else "Required mesh verification is incomplete. "
            )
            + f"A candidate fan efficiency of {eta_tie:.3f}, versus baseline 0.350, would erase "
            "its nominal objective advantage. The unmeasured design-specific fan efficiency "
            "therefore prevents a robust electrical-performance ranking. Build baseline as "
            "the control and validate the selected candidate before claiming real savings."
        )
        decision.update(
            {
                "mesh_studies_passed": mesh_passed,
                "geometric_improvement_demonstrated": False,
                "robust_winner_established": False,
                "candidate_efficiency_for_baseline_tie": eta_tie,
                "recommendation": recommendation,
            }
        )
        write_json(directory / "decision.json", decision)
    else:
        recommendation = decision["decision"]
    verification_text = "No accepted CFD comparison is used in this report."
    if source == "cfd":
        checks = []
        for name in design_names(root):
            r = json.loads((root / "cfd/cases" / name / level / "metrics.json").read_text())
            checks.append(
                {
                    "design": name,
                    "cells": r["mesh_cells"],
                    "mass_error_pct": r["mass_balance_error_pct"],
                    "core_flux_error_pct": r["core_flux_error_pct"],
                    "fan_match_error_pct": r["fan_equilibrium_error_pct"],
                    "max_initial_residual": max(r["final_initial_residuals"].values()),
                }
            )
        verification_text = _table(pd.DataFrame(checks), list(checks[0]))
        if mesh_results:
            rows = [{"design": m["design"], **d} for m in mesh_results for d in m["differences"]]
            if rows:
                verification_text += "\n\n" + _table(pd.DataFrame(rows), list(rows[0]))
            failed = [
                {
                    "design": m["design"],
                    "level": entry["level"],
                    "status": entry["reason"].split(":")[0],
                }
                for m in mesh_results
                for entry in m.get("unverified_levels", [])
            ]
            if failed:
                verification_text += (
                    "\n\nUnverified refinement levels (excluded from accepted comparisons):\n\n"
                )
                verification_text += _table(pd.DataFrame(failed), list(failed[0]))
    benchmark_file = root / "validation/analytical/porous_verification.json"
    benchmark_achievement = (
        "A verified synthetic measurement-processing pipeline computes water/air balances "
        "and uncertainty without claiming physical validation; evidence: "
        "tests/test_experiment.py and validation/experimental/synthetic_fixture_analysis.csv."
    )
    if benchmark_file.exists():
        benchmark = json.loads(benchmark_file.read_text())
        if benchmark.get("passed"):
            benchmark_achievement = (
                f"The actual OpenFOAM manufactured porous-duct check gives "
                f"{benchmark['cfd_pressure_pa']:.2f} Pa against "
                f"{benchmark['predicted_pressure_pa']:.2f} Pa from the declared law "
                f"({benchmark['relative_error_pct']:.3f}% error); evidence: "
                "validation/analytical/porous_verification.json and porous_duct solver logs. "
                "This verifies the pressure-law implementation, not assembly accuracy."
            )
    incomplete_notice = ""
    if source == "analytical":
        from condenserlab.cfd.evidence import summarize

        evidence = summarize(root, "coarse")
        if evidence["accepted_designs"]:
            incomplete_notice = (
                "**Numerical study incomplete:** the accepted coarse CFD subset contains "
                + ", ".join(evidence["accepted_designs"])
                + ". See the [verified CFD supplement](verified_cfd_summary.md). "
                "Other designs/refinement levels failed the fixed numerical gates. "
                "No four-design CFD optimum or mesh independence is established."
            )
    text = f"""# CondenserLab engineering report

## 1. Executive summary

A compact pull-through condenser airflow assembly was developed with four reproducible shroud geometries. This report uses **{source} predictions**{f" at the {level} mesh level" if source == "cfd" else ""}, not measured performance. {recommendation}

Execution status: {cad_count}/4 CAD variants exported and checked. CFD comparison {"executed and accepted by conservation/residual gates" if source == "cfd" else "not used in this report"}. Three-level baseline/selected-candidate mesh verification {"passed" if mesh_passed else "not established for both designs"}. **No physical hardware was built or tested.**

{incomplete_notice}

## Key Quantitative Findings

- Baseline reference airflow: **{p["flow_m3_s"]:.3f} m³/s**; core pressure loss **{p["core_pressure_pa"]:.1f} Pa** at 43°C reference air properties.
- Fan hydraulic power: **{p["hydraulic_power_w"]:.1f} W**; estimated electrical input **{p["estimated_electric_w"]:.1f} W**, assuming combined efficiency 0.35.
- At 50°C ambient and fixed 60°C hot side, baseline heat rejection is **{thermal.iloc[-1].heat_rejection_w:.0f} W**; rejecting 2.5 kW requires **{thermal.iloc[-1].required_hot_c:.1f}°C** under the stated UA law.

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

{verification_text}

## 7. Coupled thermal performance

Each quadrant CFD surface polygon, with its area multiplied by four for the mirrored full assembly, becomes a parallel heat-exchanger patch. A reported global normalization corrects the sub-1% sampled-flux reconstruction error to match conserved outlet mass flow; the relative distribution is preserved. Each patch uses its own superficial velocity and area. UA is apportioned by area and scaled with local mass flux to power 0.65; G=ΣCᵢ[1−exp(−UAᵢ/Cᵢ)]. Heat rejection is G(Th−Ta), and required hot temperature for duty is Ta+Q/G. The reference UA is assumed 230 W/K at 0.220 m³/s. A stagnant patch receives no forced-convection credit. Lateral heat spreading, hot-side resistance, finite refrigerant temperature glide and radiation are omitted.

The same volumetric flow distribution is reused at 35/43/50°C, with ideal-gas density, Sutherland viscosity for property calculations, and mass-flux UA correction. The small viscosity-driven change in fan operating flow is omitted in this post-processing comparison. The analytical sensitivity file evaluates fan/core perturbations; it is not a substitute for repeated CFD.

{_table(thermal, ["ambient_c", "heat_rejection_w", "required_hot_c", "effectiveness", "effective_ua_w_k"])}

![Thermal performance](figures/thermal_vs_ambient.png)

Air-heating feedback into CFD density, viscosity and fan pressure is omitted; this one-way approximation is another uncertainty when judging small geometric gains. The falling temperature approach, not a simulated compressor, controls the fixed-hot-temperature result. At fixed duty, the required hot-side temperature rises with ambient. This is air-side condenser analysis; **whole-system COP and seasonal efficiency are not predicted**.

## 8. Candidate comparison and uncertainty

{_table(frame, ["design", "flow_m3_s", "core_pressure_pa", "uniformity_gamma", "heat_rejection_w", "estimated_electric_w", "required_hot_c", "heat_per_electric_w_change_pct"])}

The nominal numerical leader and prototype selection are distinguished. `configs/selection.yaml` prefers lower manufacturing complexity within a 2% objective indifference band. This is an explicit engineering choice, not a confidence interval. The table also records the candidate efficiency that would tie the baseline; design-specific efficiency uncertainty can reverse the objective ranking.

The heat/electrical-watt objective is accompanied by fixed-duty required hot temperature and a Pareto flag. Pressure ≤180 Pa, fan input ≤120 W and heat rejection ≥1.5 kW at the 43°C reference case are explicit screening constraints. Manufacturing complexity is scored A=1, B=C=2, D=3. These are relative process judgments, not cost measurements.

Sensitivity cases perturb fan pressure ±10%, core coefficients ±20%, UA ±20%, efficiency 0.25–0.45 and the UA exponent 0.5–0.8. Distribution cases compare uniform flow and an extreme two-zone stagnation case at equal volume flow. For CFD sensitivities, analytical operating-point ratios scale the fixed CFD profile; these are labelled analytical sensitivity results. Fan power is evaluated from the assumed fan curve at that same integrated profile flow, with the scenario efficiency. It is not taken from a different analytical airflow. Shared uncertainties cannot establish the uncertainty of a small geometric difference. Mesh screening, turbulence choice, unmodelled fan details and geometry-specific experimental error remain separate uncertainties.

![Trade-offs](figures/candidate_tradeoff.png)

Recommendation: {recommendation}

## 9. Prototype validation and manufacture

The low-voltage validation fixture uses a 120 mm DC fan, interchangeable printed shroud, generic 140 mm radiator interface, an open vented water loop, temperature sensors, airflow measurement, pressure taps and voltage/current measurement. A finite-capacity, both-fluids-unmixed crossflow epsilon–NTU approximation is implemented for this water-to-air mode; an isothermal refrigerant formula must not be reused for a finite water capacity rate. Radiator UA and resistance must be measured or fitted from independent calibration before prediction validation.

See [assembly guide](assembly_guide.md), [test protocol](../experiments/test_rig/protocol.md), [BOM](bom.csv), [rig drawing](../experiments/test_rig/sensor_layout.svg), and [data schema](../experiments/acquisition/schema.md). Measurement uncertainties are one-standard-deviation inputs. Water heat, air energy closure, electrical power, signed prediction errors, relative RMS errors and propagated uncertainties are calculated automatically. Differential temperature uncertainty is supplied directly so common calibration offsets are not blindly counted twice.

**Physical testing was not performed.** The only included readings are isolated, explicitly labelled synthetic software fixtures under `tests/fixtures/`. They are not engineering measurements or validation evidence. Indicative material cost is unreported because no defensible quotations were collected; the INR cost cells are blank.

## 10. Conclusions and evidence-backed achievements

1. A tested first-principles airflow/thermal model produces fan equilibrium and three high-ambient evaluations; evidence: `reports/results/{source}/baseline.json`, configuration hashes and the automated tests.
2. {cad_count} full-scale parametric FreeCAD variants were actually generated, exported to STEP/SI STL and checked; evidence: `cad/exports/*/geometry_checks.json` and native `.FCStd` files.
3. {"Actual OpenFOAM outputs support the candidate comparison and strict conservation/convergence checks; evidence: cfd/cases/*/{level}/metrics.json and solver logs." if source == "cfd" else benchmark_achievement}

Available figures: {", ".join(manifest["generated"])}. Figures requiring additional verified cases: {", ".join(manifest["unavailable_not_fabricated"]) or "none"}.

The remaining restrictions are engineering limits of this study, not evidence of commercial product performance. See [limitations](limitations.md). Full run configurations, software environment and solver versions are retained with outputs.
"""
    (root / "reports/engineering_report.md").write_text(text)

    if source == "analytical":
        if evidence["accepted_designs"]:
            with (root / "reports/engineering_report.md").open("a") as stream:
                stream.write(
                    "\n## Accepted CFD evidence and unresolved verification\n\n"
                    "Actual accepted CFD results are reported separately in the "
                    "[verified CFD supplement](verified_cfd_summary.md). They do not "
                    "fill gaps in the analytical four-design table. Consult the "
                    "[execution status](execution_status.json) for rejected and incomplete "
                    "runs. No mesh-independent four-design optimum is claimed.\n"
                )
