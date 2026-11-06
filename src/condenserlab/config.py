"""Strict SI configuration loading and common geometric definitions."""

from __future__ import annotations

import copy
import hashlib
import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[2]


def load_yaml(path: Path) -> dict[str, Any]:
    with path.open() as stream:
        result = yaml.safe_load(stream)
    if not isinstance(result, dict):
        raise ValueError(f"Expected a YAML mapping: {path}")
    return result


def load_design(name: str = "baseline", root: Path = ROOT) -> dict[str, Any]:
    base = load_yaml(root / "configs/baseline.yaml")
    variants = load_yaml(root / "configs/variants.yaml")
    if name not in variants:
        raise ValueError(f"Unknown design {name!r}; choose {list(variants)}")
    cfg = copy.deepcopy(base)
    cfg["shroud"].update(variants[name]["shroud"])
    cfg.update({k: variants[name][k] for k in ("label", "complexity")})
    cfg["name"] = name
    cfg["resistance"] = load_yaml(root / "configs/condenser_core.yaml")
    cfg["conditions"] = load_yaml(root / "configs/operating_conditions.yaml")
    cfg["fan_table"] = np.loadtxt(
        root / "configs" / cfg["fan"]["curve"], delimiter=",", skiprows=1
    ).tolist()
    validate(cfg)
    return cfg


def design_names(root: Path = ROOT) -> list[str]:
    return list(load_yaml(root / "configs/variants.yaml"))


def digest(cfg: dict) -> str:
    return hashlib.sha256(json.dumps(cfg, sort_keys=True, allow_nan=False).encode()).hexdigest()


def validate(c: dict) -> None:
    if c["schema_version"] != 1:
        raise ValueError("Unsupported schema version")
    for section in (
        "enclosure",
        "core",
        "fan",
        "shroud",
        "analysis",
        "cfd",
        "resistance",
        "conditions",
    ):
        if not isinstance(c[section], dict):
            raise ValueError(f"Missing mapping: {section}")
        for key, value in c[section].items():
            if isinstance(value, (int, float)) and not math.isfinite(value):
                raise ValueError(f"Nonfinite value: {section}.{key}")
    e, k, f, s = (c[x] for x in ("enclosure", "core", "fan", "shroud"))
    for section, data in (("enclosure", e), ("core", k), ("fan", f), ("shroud", s)):
        for key, value in data.items():
            if (
                key.endswith("_m")
                and value <= 0
                and key not in ("lip_radius_m", "inlet_extra_radius_m")
            ):
                raise ValueError(f"{section}.{key} must be positive")
    if not 0 < f["efficiency"] <= 1:
        raise ValueError("Fan total-pressure-to-electric efficiency must lie in (0,1]")
    if not 0.001 <= s["tip_clearance_m"] <= 0.01:
        raise ValueError("Fan clearance must be 1–10 mm")
    if min(e["width_m"], e["height_m"]) <= 2 * e["wall_m"]:
        raise ValueError("No enclosure interior")
    if not math.isclose(k["width_m"], k["height_m"], abs_tol=1e-10):
        raise ValueError("Current verified O-grid supports square cores only")
    if any(
        not math.isclose(k[d], e[d] - 2 * e["wall_m"], abs_tol=1e-10)
        for d in ("width_m", "height_m")
    ):
        raise ValueError("Core must seal to enclosure interior")
    if max(e["width_m"], e["height_m"], e["depth_m"]) > 0.6:
        raise ValueError("Compact-assembly envelope exceeded")
    if k["start_m"] + k["thickness_m"] + 0.03 >= e["depth_m"] - s["length_m"]:
        raise ValueError("Core/shroud interference or insufficient plenum")
    if not 0 <= s["lip_radius_m"] < s["length_m"] / 3:
        raise ValueError("Invalid inlet lip radius")
    if not isinstance(s.get("lip_segments", 8), int) or not 2 <= s.get("lip_segments", 8) <= 32:
        raise ValueError("Lip segmentation must be an integer from 2 to 32")
    if s.get("lip_axial_radius_m", s["lip_radius_m"]) > s["length_m"]:
        raise ValueError("Elliptical lip exceeds shroud length")
    if not 0 < s.get("lip_sweep_degrees", 90) <= 90:
        raise ValueError("Lip circular sweep must lie in (0, 90] degrees")
    if s["inlet_extra_radius_m"] < 0:
        raise ValueError("Negative inlet enlargement")
    entry_radius = f["diameter_m"] / 2 + s["tip_clearance_m"]
    entry_radius += s["inlet_extra_radius_m"] + s["lip_radius_m"]
    if entry_radius + s["wall_m"] + 0.005 >= min(k["width_m"], k["height_m"]) / 2:
        raise ValueError("Shroud entry does not fit mounting plate")
    hole_radius = s["mounting_pitch_m"] / math.sqrt(2)
    outlet_radius = f["diameter_m"] / 2 + s["tip_clearance_m"]
    if not (
        outlet_radius + s["wall_m"] + 0.003 < hole_radius < s["flange_outer_diameter_m"] / 2 - 0.004
    ):
        raise ValueError("Mounting holes lack edge clearance")
    if c["resistance"]["linear_pa_s_per_m"] < 0 or (c["resistance"]["quadratic_pa_s2_per_m2"] <= 0):
        raise ValueError("Core resistance must be monotone and positive")
    r = c["resistance"]
    if r["ua_reference_w_per_k"] <= 0 or r["reference_flow_m3_s"] <= 0:
        raise ValueError("UA and reference flow must be positive")
    if not 0 < r["ua_flow_exponent"] <= 1:
        raise ValueError("UA exponent outside the supported concave range")
    table = np.asarray(c["fan_table"])
    if table.ndim != 2 or table.shape[1] != 2 or len(table) < 3:
        raise ValueError("Fan curve needs at least three Q, dp pairs")
    if (
        not np.isfinite(table).all()
        or table[0, 0] != 0
        or table[-1, 1] != 0
        or np.any(np.diff(table[:, 0]) <= 0)
        or np.any(np.diff(table[:, 1]) >= 0)
        or np.any(table < 0)
    ):
        raise ValueError("Fan curve must span shutoff to free delivery and decrease strictly")
    cond = c["conditions"]
    if (
        cond["pressure_pa"] <= 0
        or cond["air_cp_j_kg_k"] <= 0
        or cond["heat_duty_w"] <= 0
        or min(cond["ambient_c"]) <= -273.15
        or cond["hot_reference_c"] <= max(cond["ambient_c"])
    ):
        raise ValueError("Invalid thermodynamic operating conditions")
    if c["cfd"].get("wall_treatment", "standard") not in ("standard", "continuous"):
        raise ValueError("Unknown wall treatment")
    if c["cfd"].get("pressure_diffusivity_interpolation", "linear") not in ("linear", "harmonic"):
        raise ValueError("Unknown pressure diffusivity interpolation")
    if c["cfd"].get("radial_grading", 1.0) <= 0:
        raise ValueError("Radial grading must be positive")
    formulations = {"porousSimpleFoam": "native_explicit", "simpleFoam": "fv_options"}
    if formulations.get(c["cfd"]["solver"]) != c["cfd"]["porosity_treatment"]:
        raise ValueError("Solver and porous-source formulation must agree")
    for key in ("pressure_relaxation", "momentum_relaxation"):
        if key in c["cfd"] and not 0 < c["cfd"][key] <= 1:
            raise ValueError(f"{key} must lie in (0, 1]")
    if c["cfd"]["transverse_resistance_multiplier"] <= 0:
        raise ValueError("Transverse porous resistance multiplier must be positive")
    if c["cfd"].get("turbulence_model", "kOmegaSST") not in ("kOmegaSST", "realizableKE"):
        raise ValueError("Supported RANS closures are kOmegaSST and realizableKE")
    if c["cfd"].get("symmetry_factor", 4) != 4:
        raise ValueError("This mesh workflow uses quarter symmetry (factor 4)")
    if len(c["cfd"]["cell_sizes_m"]) != 3 or any(x <= 0 for x in c["cfd"]["cell_sizes_m"]):
        raise ValueError("Three positive mesh spacings required")


def area(c: dict) -> float:
    return c["core"]["width_m"] * c["core"]["height_m"]


def shroud_profile(c: dict, count: int = 17) -> tuple[np.ndarray, np.ndarray]:
    """Polyline used identically in CAD and blockMesh (SI, x along fan axis).

    Circular inlet blend followed by a straight conical contraction. The
    CAD profile is faceted in axial sections deliberately to match CFD exactly.
    """
    s, f, e = (c[k] for k in ("shroud", "fan", "enclosure"))
    end = e["depth_m"]
    start = end - s["length_m"]
    throat = f["diameter_m"] / 2 + s["tip_clearance_m"]
    lip, extra = s["lip_radius_m"], s["inlet_extra_radius_m"]
    if lip:
        sweep = math.radians(s.get("lip_sweep_degrees", 90.0))
        theta_start = math.pi / 2 - sweep
        segments = int(s.get("lip_segments", 8))
        theta = np.linspace(theta_start, math.pi / 2, segments + 1)
        axial_radius = s.get("lip_axial_radius_m", lip)
        x_lip = start + axial_radius * (math.cos(theta_start) - np.cos(theta))
        r_lip = throat + extra + lip * (1 - np.sin(theta))
        x_tail = np.linspace(
            start + axial_radius * math.cos(theta_start), end, max(3, count - segments)
        )
        r_tail = np.linspace(throat + extra, throat, len(x_tail))
        return np.r_[x_lip[:-1], x_tail], np.r_[r_lip[:-1], r_tail]
    return np.array([start, end]), np.array([throat + extra, throat])
