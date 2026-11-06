"""Report accepted CFD evidence without filling gaps with unverified predictions."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.collections import PolyCollection

from condenserlab.cfd.postprocess import latest_surfaces, residual_history
from condenserlab.config import design_names, load_design
from condenserlab.optimization.comparison import evaluate_design
from condenserlab.provenance import write_json
from condenserlab.thermal.models import air_properties


def summarize(root: Path, level: str = "coarse") -> dict:
    accepted, excluded = [], []
    for name in design_names(root):
        try:
            accepted.append(evaluate_design(load_design(name, root), root, "cfd", level))
        except (ValueError, FileNotFoundError) as exc:
            excluded.append({"design": name, "reason": str(exc)})
    manifest = {
        "mesh_level": level,
        "accepted_designs": [r["design"] for r in accepted],
        "excluded_designs": excluded,
        "physical_testing_performed": False,
        "full_four_design_cfd_comparison_verified": len(accepted) == 4,
    }
    write_json(root / "reports/verified_cfd_evidence.json", manifest)
    if not accepted:
        return manifest
    rows = []
    for result in accepted:
        t = next(t for t in result["thermal"] if t["ambient_c"] == 43)
        a = result["airflow"]
        rows.append(
            {
                "design": result["design"],
                "mesh_level": level,
                "airflow_m3_s": a["flow_m3_s"],
                "core_pressure_pa": a["core_pressure_pa"],
                "uniformity_gamma": a["uniformity_gamma"],
                "heat_at_43c_w": t["heat_rejection_w"],
                "required_hot_2500w_c": t["required_hot_c"],
                "estimated_fan_electric_w": a["estimated_electric_w"],
                "mass_error_pct": a["mass_balance_error_pct"],
                "fan_match_error_pct": a["fan_equilibrium_error_pct"],
            }
        )
    frame = pd.DataFrame(rows)
    if "baseline" in set(frame.design):
        baseline = frame[frame.design == "baseline"].iloc[0]
        for metric in ("airflow_m3_s", "heat_at_43c_w", "estimated_fan_electric_w"):
            frame[metric + "_change_pct"] = (frame[metric] / baseline[metric] - 1) * 100
    frame.to_csv(root / "reports/results/verified_cfd_comparison.csv", index=False)
    pd.DataFrame([{"design": r["design"], **t} for r in accepted for t in r["thermal"]]).to_csv(
        root / "reports/results/verified_cfd_thermal.csv", index=False
    )
    names = [r["design"] for r in accepted]
    surfaces = {n: latest_surfaces(root / "cfd/cases" / n / level)[1] for n in names}
    rho = air_properties(43, load_design("baseline", root)["conditions"]).rho
    figures = []
    for filename, surface_name, field_name, label in (
        ("verified_cfd_velocity", "center", "U", "Velocity magnitude [m/s]"),
        ("verified_cfd_pressure", "center", "p", "Static gauge pressure [Pa]"),
        ("verified_cfd_face_velocity", "coreFace", "U", "Sampled axial core velocity [m/s]"),
    ):
        values = {}
        for n in names:
            field = surfaces[n][surface_name].fields[field_name]
            values[n] = (
                np.linalg.norm(field, axis=1)
                if surface_name == "center" and field_name == "U"
                else field[:, 0] * (rho if field_name == "p" else 1)
            )
        lower, upper = min(v.min() for v in values.values()), max(v.max() for v in values.values())
        fig, axes = plt.subplots(
            1, len(names), figsize=(5 * len(names), 4), constrained_layout=True
        )
        axes = np.atleast_1d(axes)
        for ax, name in zip(axes, names, strict=True):
            surface = surfaces[name][surface_name]
            indices = [0, 1] if surface_name == "center" else [1, 2]
            signs = (
                [(1, 1), (1, -1)]
                if surface_name == "center"
                else [(1, 1), (-1, 1), (1, -1), (-1, -1)]
            )
            polygons = [
                surface.points[ids][:, indices] * sign for sign in signs for ids in surface.polygons
            ]
            collection = PolyCollection(
                polygons,
                array=np.tile(values[name], len(signs)),
                cmap="viridis",
                clim=(lower, upper),
                edgecolor="none",
            )
            ax.add_collection(collection)
            ax.autoscale_view()
            ax.set_aspect("equal")
            ax.set(
                title=f"{name} / {level} / accepted",
                xlabel="x [m]" if surface_name == "center" else "y [m]",
                ylabel="y [m]" if surface_name == "center" else "z [m]",
            )
        fig.colorbar(collection, ax=axes.tolist(), label=label)
        fig.suptitle("Verified CFD fields · reflected quarter symmetry · common color scale")
        fig.savefig(root / "reports/figures" / (filename + ".png"), dpi=170, bbox_inches="tight")
        plt.close(fig)
        figures.append(filename)
    fig, axes = plt.subplots(1, 2, figsize=(10, 4), constrained_layout=True)
    for name in names:
        case = root / "cfd/cases" / name / level
        history = pd.read_csv(case / "convergence.csv")
        axes[0].plot(history.iteration, history.flow_out_m3_s, label=name)
        residuals = residual_history(
            (case / ("log." + load_design(name, root)["cfd"]["solver"])).read_text()
        )
        axes[1].semilogy(
            [r["iteration"] for r in residuals],
            [max(r["residuals"].values()) for r in residuals],
            label=name,
        )
    axes[0].set(xlabel="SIMPLE iteration", ylabel="Full-assembly airflow [m³/s]")
    axes[1].set(xlabel="SIMPLE iteration", ylabel="Maximum first-solve initial residual")
    axes[1].axhline(1e-5, color="black", linestyle="--", label="Acceptance limit")
    for ax in axes:
        ax.legend()
        ax.grid(alpha=0.2)
    fig.suptitle("Accepted fan-equilibrium pressure trials · warm starts retained")
    fig.savefig(root / "reports/figures/verified_cfd_convergence.png", dpi=170, bbox_inches="tight")
    plt.close(fig)
    figures.append("verified_cfd_convergence")
    # Coupled results retain their analytical thermal / assumed-efficiency status.
    fig, axes = plt.subplots(1, 2, figsize=(10, 4), constrained_layout=True)
    for r in accepted:
        thermal = pd.DataFrame(r["thermal"])
        axes[0].plot(thermal.ambient_c, thermal.heat_rejection_w, "o-", label=r["design"])
        axes[1].plot(thermal.ambient_c, thermal.required_hot_c, "o-", label=r["design"])
    axes[0].set(xlabel="Ambient [°C]", ylabel="Heat rejection [W]", title="Hot side fixed at 60°C")
    axes[1].set(
        xlabel="Ambient [°C]", ylabel="Required hot side [°C]", title="Duty fixed at 2.5 kW"
    )
    for ax in axes:
        ax.legend()
        ax.grid(alpha=0.2)
    fig.suptitle("Accepted CFD airflow + assumed mass-flux UA thermal model")
    fig.savefig(root / "reports/figures/verified_cfd_thermal.png", dpi=170, bbox_inches="tight")
    plt.close(fig)
    figures.append("verified_cfd_thermal")
    from condenserlab.reporting import _table

    text = f"""# Verified CFD results

This supplement uses only fan-equilibrium cases that pass the unchanged mesh, first-solve residual, saved-field stability, mass-balance and core-flux gates. All rows use the **{level}** nominal mesh level, SST RANS, 43°C reference properties and imposed quarter symmetry. Thermal predictions use the documented UA assumptions; fan electrical power assumes efficiency 0.35. No result here is measured hardware performance.

{_table(frame, ["design", "airflow_m3_s", "core_pressure_pa", "uniformity_gamma"])}

{_table(frame, ["design", "heat_at_43c_w", "required_hot_2500w_c", "estimated_fan_electric_w"])}

Numerical conservation and fan matching (all errors in percent):

{_table(frame, ["design", "mass_error_pct", "fan_match_error_pct"])}

The CSV [comparison](results/verified_cfd_comparison.csv) retains full precision and relative changes. Thermal values at all three ambients are in [thermal results](results/verified_cfd_thermal.csv).

Accepted designs: {", ".join(names)}. Excluded designs: {", ".join(e["design"] for e in excluded) or "none"}. **A verified four-design CFD ranking is {"available separately" if len(accepted) == 4 else "not established"}.** Unaccepted designs are not assigned a synthetic score or substituted analytical CFD result. A partial comparison cannot identify the best of four configurations.

![Actual convergence histories](figures/verified_cfd_convergence.png)

![Actual velocity fields](figures/verified_cfd_velocity.png)

![Actual pressure fields](figures/verified_cfd_pressure.png)

![Actual core-face velocity](figures/verified_cfd_face_velocity.png)

![Coupled thermal model](figures/verified_cfd_thermal.png)

The scalar fields above are reflected from the computed quadrant; asymmetric modes and outdoor recirculation have not been resolved. Raw VTK values are unmodified. Thermal velocities receive the separately reported sub-1% mass-flux integration correction. The original configuration, solver logs, selected pressure trial and every pressure-matching step remain under `cfd/cases/<design>/{level}/`.

See [execution status](execution_status.json) for all levels, including rejected attempts. Failed or missing refinement levels prevent a mesh-independent improvement claim. The provisional practical recommendation is to keep the straight baseline as the control and test promising configurations with the interchangeable rig. Real fan power, core UA/resistance and the missing numerical verification must be established before claiming an optimized manufactured design. Physical testing was not performed.
"""
    (root / "reports/verified_cfd_summary.md").write_text(text)
    manifest["generated_figures"] = figures
    write_json(root / "reports/verified_cfd_evidence.json", manifest)
    return manifest
