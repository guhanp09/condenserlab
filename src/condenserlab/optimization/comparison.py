"""Bounded comparison: no geometric benefit without verified CFD evidence."""

from __future__ import annotations

import copy
from pathlib import Path

import numpy as np
import pandas as pd

from condenserlab.cfd.postprocess import verify
from condenserlab.config import area, design_names, load_design, load_yaml
from condenserlab.provenance import metadata, write_json
from condenserlab.thermal.heat_exchanger import evaluate
from condenserlab.thermal.models import air_properties, fan_pressure, operating_point


def evaluate_design(c: dict, root: Path, source: str, level: str = "medium") -> dict:
    if source == "analytical":
        point = operating_point(c).to_dict()
        velocities, areas = np.array([point["core_velocity_m_s"]]), np.array([area(c)])
        point.update(
            {
                "uniformity_gamma": 1.0,
                "velocity_cv": 0.0,
                "distribution_assumption": "uniform analytical assumption; not CFD evidence",
            }
        )
    elif source == "cfd":
        case = root / "cfd/cases" / c["name"] / level
        point = verify(c, case)
        face = pd.read_csv(case / "core_face.csv")
        velocities, areas = face.velocity_m_s.to_numpy(), face.area_m2.to_numpy()
    else:
        raise ValueError("Source must be analytical or cfd")
    thermal = [evaluate(c, velocities, areas, float(t)) for t in c["conditions"]["ambient_c"]]
    ref = next(t for t in thermal if t["ambient_c"] == c["conditions"]["reference_ambient_c"])
    result = {
        **metadata(c, source + "_prediction"),
        "design": c["name"],
        "source": source,
        "mesh_level": level if source == "cfd" else None,
        "airflow": point,
        "thermal": thermal,
        "thermal_airflow_assumption": "fixed volumetric flow across ambient conditions; "
        "density and local mass-flux UA adjusted, viscosity-induced flow change omitted",
        "score_heat_per_electric_w": ref["heat_rejection_w"] / point["estimated_electric_w"],
        "reference_required_hot_c": ref["required_hot_c"],
        "manufacturing_complexity": c["complexity"],
    }
    out = root / "reports/results" / source
    write_json(out / f"{c['name']}.json", result)
    return result


def pareto_flags(frame: pd.DataFrame) -> list[bool]:
    """Maximize heat/electric and minimize fixed-duty hot temperature."""
    values = frame[["heat_per_electric_w", "required_hot_c"]].to_numpy()
    return [
        not any((b[0] >= a[0] and b[1] <= a[1]) and (b[0] > a[0] or b[1] < a[1]) for b in values)
        for a in values
    ]


def rank(frame: pd.DataFrame, limits: dict) -> pd.DataFrame:
    required = [
        "design",
        "heat_per_electric_w",
        "required_hot_c",
        "complexity",
        "fan_pressure_pa",
        "estimated_electric_w",
        "heat_rejection_w",
    ]
    if frame.empty or not set(required) <= set(frame):
        raise ValueError("Missing comparison metrics")
    out = frame.copy()
    numeric = out[required[1:]].to_numpy(dtype=float)
    if (
        not np.isfinite(numeric).all()
        or np.any(out.estimated_electric_w <= 0)
        or np.any(out.heat_rejection_w <= 0)
        or out.design.duplicated().any()
    ):
        raise ValueError("Nonphysical or duplicate comparison metrics")
    out["feasible"] = (
        (out.fan_pressure_pa <= limits["max_pressure_pa"])
        & (out.estimated_electric_w <= limits["max_electric_w"])
        & (out.heat_rejection_w >= limits["minimum_heat_w"])
    )
    feasible = out[out.feasible]
    out["pareto"] = False
    if len(feasible):
        out.loc[feasible.index, "pareto"] = pareto_flags(feasible)
    return out.sort_values(
        ["feasible", "heat_per_electric_w", "required_hot_c", "complexity"],
        ascending=[False, False, True, True],
        kind="stable",
    )


def select_candidate(frame: pd.DataFrame, band_pct: float) -> tuple[str, str]:
    if not 0 <= band_pct < 100:
        raise ValueError("Indifference band must be in [0, 100)")
    feasible = frame[frame.feasible]
    if feasible.empty:
        raise ValueError("No candidate meets the engineering constraints")
    leader = str(feasible.sort_values("heat_per_electric_w", ascending=False).iloc[0].design)
    threshold = feasible.heat_per_electric_w.max() * (1 - band_pct / 100)
    eligible = feasible[feasible.heat_per_electric_w >= threshold]
    selected = eligible.sort_values(
        ["complexity", "required_hot_c", "heat_per_electric_w"], ascending=[True, True, False]
    ).iloc[0]
    return leader, str(selected.design)


def compare(root: Path, source: str, level: str = "medium") -> dict:
    results = [
        evaluate_design(load_design(n, root), root, source, level) for n in design_names(root)
    ]
    rows = []
    for r in results:
        cfg, point = r["configuration"], r["airflow"]
        t = next(
            t for t in r["thermal"] if t["ambient_c"] == cfg["conditions"]["reference_ambient_c"]
        )
        rows.append(
            {
                "design": r["design"],
                "source": source,
                **{
                    k: point[k]
                    for k in (
                        "flow_m3_s",
                        "core_pressure_pa",
                        "fan_pressure_pa",
                        "hydraulic_power_w",
                        "estimated_electric_w",
                        "uniformity_gamma",
                        "velocity_cv",
                    )
                },
                "heat_rejection_w": t["heat_rejection_w"],
                "required_hot_c": t["required_hot_c"],
                "heat_per_electric_w": r["score_heat_per_electric_w"],
                "complexity": cfg["complexity"],
            }
        )
    frame = rank(pd.DataFrame(rows), results[0]["configuration"]["analysis"])
    baseline = frame[frame.design == "baseline"].iloc[0]
    for metric in ("flow_m3_s", "heat_rejection_w", "estimated_electric_w", "heat_per_electric_w"):
        frame[metric + "_change_pct"] = (frame[metric] / baseline[metric] - 1) * 100
    policy = load_yaml(root / "configs/selection.yaml")
    leader, best = select_candidate(frame, float(policy["objective_indifference_pct"]))
    eta_ref = results[0]["configuration"]["fan"]["efficiency"]
    frame["efficiency_to_tie_baseline"] = (
        eta_ref * baseline.heat_per_electric_w / frame.heat_per_electric_w
    )
    note = (
        f"Numerical objective leader: {leader}. Select {best} for prototype comparison: "
        f"prefer lower manufacturing complexity within {policy['objective_indifference_pct']:g}% "
        "of the best nominal objective. This is an engineering indifference band, "
        "not a statistical confidence interval."
    )
    if source == "analytical":
        best = "baseline"
        note = (
            "All candidates tie in the lumped model. Retain baseline for simplicity. "
            "No geometric improvement or CFD ranking has been established."
        )
    out = root / "reports/results" / source
    frame.to_csv(out / "comparison.csv", index=False)
    decision = {
        "source": source,
        "provisional_candidate": best,
        "numerical_leader": leader,
        "selection_policy": policy,
        "decision": note,
        "geometric_improvement_demonstrated": False,
        "physical_testing_performed": False,
    }
    write_json(out / "decision.json", decision)
    return decision


def sensitivity(
    c: dict, root: Path, source: str = "analytical", level: str = "medium"
) -> pd.DataFrame:
    if source == "cfd":
        case = root / "cfd/cases" / c["name"] / level
        verify(c, case)
        face = pd.read_csv(case / "core_face.csv")
        u, a = face.velocity_m_s.to_numpy(), face.area_m2.to_numpy()
    else:
        op = operating_point(c)
        u, a = np.array([op.core_velocity_m_s]), np.array([area(c)])
    ambient = c["conditions"]["reference_ambient_c"]
    op_ref = operating_point(c)
    rows = []
    scenarios = [
        ("reference", None, 1),
        ("fan_pressure_-10%", "fan", 0.9),
        ("fan_pressure_+10%", "fan", 1.1),
        ("core_resistance_-20%", "core", 0.8),
        ("core_resistance_+20%", "core", 1.2),
        ("UA_-20%", "ua", 0.8),
        ("UA_+20%", "ua", 1.2),
        ("efficiency_0.25", "efficiency", 0.25),
        ("efficiency_0.45", "efficiency", 0.45),
        ("exponent_0.5", "exponent", 0.5),
        ("exponent_0.8", "exponent", 0.8),
        ("uniform_distribution", "uniform", 1),
        ("two_zone_0_and_2mean", "two_zone", 1),
    ]
    for name, mode, value in scenarios:
        cfg = copy.deepcopy(c)
        if mode == "fan":
            cfg["fan_table"] = [[q, p * value] for q, p in cfg["fan_table"]]
        elif mode == "core":
            for k in ("linear_pa_s_per_m", "quadratic_pa_s2_per_m2"):
                cfg["resistance"][k] *= value
        elif mode == "ua":
            cfg["resistance"]["ua_reference_w_per_k"] *= value
        elif mode == "efficiency":
            cfg["fan"]["efficiency"] = value
        elif mode == "exponent":
            cfg["resistance"]["ua_flow_exponent"] = value
        point = operating_point(cfg)
        # Sensitivity-only surrogate: scale verified CFD profile by the ratio of
        # perturbed/reference analytical Q. Not a new CFD prediction.
        vel, areas = u * (point.flow_m3_s / op_ref.flow_m3_s), a
        if mode == "uniform":
            vel = np.array([u @ a / a.sum()])
            areas = np.array([a.sum()])
        elif mode == "two_zone":
            vel = np.array([0.0, 2 * (u @ a) / a.sum()])
            areas = np.full(2, a.sum() / 2)
        t = evaluate(cfg, vel, areas, ambient)
        profile_flow = float(vel @ areas)
        air = air_properties(ambient, cfg["conditions"])
        pressure = fan_pressure(profile_flow, cfg, air)
        hydraulic = profile_flow * pressure
        electrical = hydraulic / cfg["fan"]["efficiency"]
        rows.append(
            {
                "scenario": name,
                "source": "analytical_sensitivity_fixed_profile",
                "profile_source": source,
                "profile_mesh_level": level if source == "cfd" else None,
                **t,
                "airflow_m3_s": profile_flow,
                "fan_curve_pressure_pa": pressure,
                "hydraulic_power_w": hydraulic,
                "estimated_electric_w": electrical,
                "heat_per_electric_w": t["heat_rejection_w"] / electrical,
                "fan_power_method": "assumed fan curve at the scaled profile flow; "
                "not a new CFD operating-point solution",
            }
        )
    out = pd.DataFrame(rows)
    parent = root / "reports/results" / source
    parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(parent / f"{c['name']}_sensitivity.csv", index=False)
    return out


def mesh_study(root: Path, name: str) -> dict:
    c = load_design(name, root)
    metrics, unverified = [], []
    for level in c["cfd"]["levels"]:
        try:
            result = verify(c, root / "cfd/cases" / name / level)
            metrics.append({"level": level, **result})
        except (ValueError, FileNotFoundError) as exc:
            unverified.append({"level": level, "reason": str(exc)})
    by_level = {m["level"]: m for m in metrics}
    differences = []
    for coarse_level, fine_level in zip(
        c["cfd"]["levels"][:-1], c["cfd"]["levels"][1:], strict=True
    ):
        if coarse_level not in by_level or fine_level not in by_level:
            continue
        coarse, fine = by_level[coarse_level], by_level[fine_level]
        differences.append(
            {
                "pair": coarse_level + "_to_" + fine_level,
                **{
                    key + "_pct": abs(coarse[key] / fine[key] - 1) * 100
                    for key in ("flow_m3_s", "core_pressure_pa")
                },
            }
        )
    limit = c["cfd"]["mesh_limit_pct"]
    passed = len(metrics) == 3 and all(
        v <= limit for d in differences for k, v in d.items() if k != "pair"
    )
    result = {
        "design": name,
        "criterion_pct": limit,
        "passed": passed,
        "method": "three-level adjacent relative differences; not a GCI uncertainty estimate",
        "metrics": metrics,
        "differences": differences,
        "unverified_levels": unverified,
        "interpretation": "screening passed"
        if passed
        else "Mesh independence not established; missing/non-converged levels are not substituted.",
    }
    write_json(root / "validation/mesh_independence" / f"{name}.json", result)
    return result
