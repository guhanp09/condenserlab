"""Conservative surface integration and strict solver-result acceptance gates."""

from __future__ import annotations

import base64
import copy
import json
import math
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from condenserlab.config import area, digest
from condenserlab.provenance import write_json
from condenserlab.thermal.models import air_properties, fan_pressure


@dataclass
class Surface:
    points: np.ndarray
    polygons: list[list[int]]
    centers: np.ndarray
    areas: np.ndarray
    fields: dict[str, np.ndarray]


def read_surface(path: Path) -> Surface:
    """Read legacy ASCII VTK POLYDATA; refuse binary and point-interpolated data."""
    text = path.read_text()
    if text.lstrip().startswith("<?xml"):
        return read_vtp(path)
    if "ASCII" not in text[:200] or "DATASET POLYDATA" not in text:
        raise ValueError(f"Expected ASCII legacy POLYDATA surface: {path}")
    tokens = text.split()
    i = tokens.index("POINTS")
    n = int(tokens[i + 1])
    points = np.array(tokens[i + 3 : i + 3 + 3 * n], dtype=float).reshape(n, 3)
    i = tokens.index("POLYGONS", i + 3 + 3 * n)
    n_poly = int(tokens[i + 1])
    i += 3
    polygons = []
    for _ in range(n_poly):
        count = int(tokens[i])
        polygons.append(list(map(int, tokens[i + 1 : i + 1 + count])))
        i += count + 1
    centers, areas = [], []
    for ids in polygons:
        p = points[ids]
        if len(ids) < 3:
            raise ValueError("Degenerate surface polygon")
        tri = 0.5 * np.linalg.norm(np.cross(p[1:-1] - p[0], p[2:] - p[0]), axis=1)
        total = float(tri.sum())
        if total <= 0:
            raise ValueError("Zero-area surface polygon")
        centers.append(np.average((p[0] + p[1:-1] + p[2:]) / 3, weights=tri, axis=0))
        areas.append(total)
    if "CELL_DATA" not in tokens[i:]:
        raise ValueError("Cell-valued sampling required for conservative integration")
    i = tokens.index("CELL_DATA", i)
    if int(tokens[i + 1]) != n_poly:
        raise ValueError("VTK cell count mismatch")
    i += 2
    fields = {}
    while i < len(tokens):
        kind = tokens[i]
        if kind == "FIELD":
            count = int(tokens[i + 2])
            i += 3
            for _ in range(count):
                name, components, tuples = tokens[i], int(tokens[i + 1]), int(tokens[i + 2])
                i += 4
                fields[name] = np.array(tokens[i : i + components * tuples], dtype=float).reshape(
                    tuples, components
                )
                i += components * tuples
        elif kind == "VECTORS":
            name = tokens[i + 1]
            i += 3
            fields[name] = np.array(tokens[i : i + n_poly * 3], dtype=float).reshape(n_poly, 3)
            i += n_poly * 3
        elif kind == "SCALARS":
            name = tokens[i + 1]
            i += 3
            components = 1
            if tokens[i] != "LOOKUP_TABLE":
                components = int(tokens[i])
                i += 1
            if tokens[i : i + 2] != ["LOOKUP_TABLE", "default"]:
                raise ValueError("Unsupported VTK scalar lookup table")
            i += 2
            fields[name] = np.array(tokens[i : i + n_poly * components], dtype=float).reshape(
                n_poly, components
            )
            i += n_poly * components
        else:
            raise ValueError(f"Unsupported VTK token {kind}")
    if not fields or any(v.shape[0] != n_poly or not np.isfinite(v).all() for v in fields.values()):
        raise ValueError("Missing/nonfinite/misaligned VTK fields")
    return Surface(points, polygons, np.asarray(centers), np.asarray(areas), fields)


def uniformity(velocities: np.ndarray, areas: np.ndarray) -> dict[str, float]:
    u, a = np.asarray(velocities), np.asarray(areas)
    if (
        u.shape != a.shape
        or not len(u)
        or not np.isfinite(u).all()
        or not np.isfinite(a).all()
        or np.any(a <= 0)
    ):
        raise ValueError("Invalid velocity/area data")
    mean = float(np.average(u, weights=a))
    if mean <= 0:
        raise ValueError("No net forward flow")
    cv = float(np.sqrt(np.average((u - mean) ** 2, weights=a)) / mean)
    gamma = 1 - float(np.average(abs(u - mean), weights=a)) / (2 * mean)
    return {
        "uniformity_gamma": gamma,
        "velocity_cv": cv,
        "reverse_flow_fraction": float(np.sum(np.maximum(-u, 0) * a) / np.sum(abs(u) * a)),
        "stagnant_area_fraction": float(a[u < 0.1 * mean].sum() / a.sum()),
    }


def read_flux(path: Path) -> np.ndarray:
    data = np.loadtxt(path, comments="#", ndmin=2)
    if data.shape[1] != 2 or len(data) < 20 or not np.isfinite(data).all():
        raise ValueError("Incomplete or nonfinite flux history")
    return data


def flux_history(path: Path, region: str) -> np.ndarray:
    """Merge actual function-object histories across solver restarts."""
    parent = path / "postProcessing" / (region + "Flux")
    files = sorted(parent.glob("*/surfaceFieldValue.dat"), key=lambda f: float(f.parent.name))
    rows = {}
    for file in files:
        values = np.loadtxt(file, comments="#", ndmin=2)
        if values.shape[1] != 2 or not np.isfinite(values).all():
            raise ValueError("Nonfinite or malformed restarted flux history")
        if np.any(np.diff(values[:, 0]) <= 0):
            raise ValueError("Nonmonotone flux history")
        for time, value in values:
            rows[float(time)] = float(value)
    if len(rows) < 20:
        raise ValueError("Incomplete flux history: at least 20 iterations required")
    return np.array(sorted(rows.items()))


def latest_surfaces(path: Path) -> tuple[float, dict[str, Surface]]:
    parent = path / "postProcessing/planes"
    if not parent.is_dir():
        raise ValueError(f"Missing CFD surfaces: {parent}; execute simulate first")
    times = sorted((x for x in parent.iterdir() if x.is_dir()), key=lambda x: float(x.name))
    if not times:
        raise ValueError("Missing CFD sampled output")
    last = times[-1]
    result = {}
    for name in ("coreFace", "coreUp", "coreDown", "center"):
        # v1912 writes a combined surface .vtk; some releases prefix fields.
        files = (
            list(last.glob(f"{name}.vtk"))
            or list(last.glob(f"{name}.vtp"))
            or list(last.glob(f"*_{name}.vtk"))
        )
        if not files:
            raise ValueError(f"Missing sampled surface {name}")
        surfaces = [read_surface(file) for file in files]
        merged = surfaces[0]
        for surface in surfaces[1:]:
            if not np.allclose(merged.centers, surface.centers):
                raise ValueError("Fields sampled on inconsistent polygon sets")
            merged.fields.update(surface.fields)
        result[name] = merged
    return float(last.name), result


def check_configuration(c: dict, manifest: dict) -> None:
    if manifest["config_sha256"] != digest(c):
        original = copy.deepcopy(manifest.get("configuration", {}))
        current = copy.deepcopy(c)
        if original:
            original["cfd"].pop("max_iterations", None)
            current["cfd"].pop("max_iterations", None)
        if not original or digest(original) != digest(current):
            raise ValueError("Stale CFD output: physical/numerical configuration changed")


def verify(c: dict, path: Path, require_fan_equilibrium: bool = True) -> dict:
    manifest_file = path / "run_manifest.json"
    if not manifest_file.exists():
        raise ValueError("Missing CFD run manifest")
    manifest = json.loads(manifest_file.read_text())
    check_configuration(c, manifest)
    if not manifest.get("solver_executed"):
        if (path / "trials").exists():
            raise ValueError(
                "CFD pressure trials were attempted, but no fan-equilibrium trial passed all gates"
            )
        raise ValueError("CFD solver has not been executed successfully")
    segments = manifest.get("continuation_segments", [])
    if segments and not segments[-1].get("executed"):
        raise ValueError("Latest solver continuation did not complete")
    mesh_log = (path / "log.checkMesh").read_text()
    if "Mesh OK." not in mesh_log or "Failed" in mesh_log:
        raise ValueError("checkMesh did not pass")
    solver = (path / ("log." + c["cfd"]["solver"])).read_text()
    if not solver.rstrip().endswith("End") or re.search(
        r"FOAM FATAL|[Ss]egmentation|[Ff]loating point exception(?! trapping)|\bnan\b", solver
    ):
        raise ValueError("Solver missing completion or reported fatal/nonfinite output")
    histories = residual_history(solver)
    residuals = histories[-1]["residuals"]
    # Native explicit porosity emits velocity residuals; also check spatial
    # field changes so a stable integrated flux cannot hide local oscillation.
    dissipation = (
        "epsilon" if c["cfd"].get("turbulence_model", "kOmegaSST") == "realizableKE" else "omega"
    )
    required = {"p", "Ux", "Uy", "Uz", "k", dissipation}
    if not required <= residuals.keys():
        raise ValueError("Missing pressure/turbulence residual histories")
    if any(residuals[name] > c["cfd"]["residual_limit"] for name in required):
        raise ValueError(f"Final initial residuals exceed acceptance limit: {residuals}")
    times = sorted(
        (
            p
            for p in path.iterdir()
            if p.is_dir() and p.name.replace(".", "", 1).isdigit() and float(p.name) > 0
        ),
        key=lambda p: float(p.name),
    )
    if len(times) < 2:
        raise ValueError("At least two written velocity fields required")
    before, after = times[-2:]
    if abs(float(after.name) - histories[-1]["iteration"]) > 1:
        raise ValueError("Latest volume velocity snapshot is not at final solver iteration")
    u_old, u_new = read_vector_field(before / "U"), read_vector_field(after / "U")
    if u_old.shape != u_new.shape:
        raise ValueError("Inconsistent velocity snapshots")
    interval = float(after.name) - float(before.name)
    change = float(
        np.max(np.linalg.norm(u_new - u_old, axis=1))
        / max(np.mean(np.linalg.norm(u_new, axis=1)), 1e-9)
        * 100
        * 20
        / interval
    )
    if change > c["cfd"]["flow_stability_limit_pct"]:
        raise ValueError(f"Velocity field change extrapolated to 20 iterations is {change:.3g}%")
    inlet = flux_history(path, "inlet")
    outlet = flux_history(path, "fan")
    if not np.array_equal(inlet[:, 0], outlet[:, 0]):
        raise ValueError("Inlet/outlet histories have inconsistent iteration indices")
    if abs(outlet[-1, 0] - histories[-1]["iteration"]) > 1:
        raise ValueError("Flux history is not at final solver iteration")
    symmetry_factor = c["cfd"].get("symmetry_factor", 1)
    q_in, q = -inlet[-1, 1] * symmetry_factor, outlet[-1, 1] * symmetry_factor
    if q_in <= 0 or q <= 0:
        raise ValueError("Nonpositive airflow")
    imbalance = abs(q - q_in) / ((q + q_in) / 2) * 100
    stability = float(np.ptp(outlet[-20:, 1]) / np.mean(outlet[-20:, 1]) * 100)
    if imbalance > c["cfd"]["mass_imbalance_limit_pct"]:
        raise ValueError(f"Mass imbalance {imbalance:.3g}% exceeds limit")
    if stability > c["cfd"]["flow_stability_limit_pct"]:
        raise ValueError(f"Flow instability {stability:.3g}% exceeds limit")
    time, surfaces = latest_surfaces(path)
    if abs(time - outlet[-1, 0]) > 1:
        raise ValueError("Latest sampled plane is not at final solver iteration")
    face = surfaces["coreFace"]
    u, a = face.fields["U"][:, 0], face.areas * symmetry_factor
    if not math.isclose(a.sum(), area(c), rel_tol=0.005):
        raise ValueError("Sampled core area does not match model")
    q_core = float(u @ a)
    core_imbalance = abs(q_core - q) / q * 100
    if core_imbalance > 1:
        raise ValueError(f"Sampled core flux differs by {core_imbalance:.3g}%")
    ref_c = c["conditions"]["reference_ambient_c"]
    air = air_properties(ref_c, c["conditions"])
    p_up, p_down = [
        float(np.average(surfaces[n].fields["p"][:, 0], weights=surfaces[n].areas))
        for n in ("coreUp", "coreDown")
    ]
    dp_core = (p_up - p_down) * air.rho
    curve_pressure = fan_pressure(float(q), c, air)
    dp_fan = float(manifest.get("applied_fan_pressure_pa", curve_pressure))
    fan_error_pct = abs(dp_fan - curve_pressure) / max(curve_pressure, 1e-12) * 100
    if require_fan_equilibrium and fan_error_pct > c["cfd"]["fan_equilibrium_limit_pct"]:
        raise ValueError(f"Fan/system equilibrium error {fan_error_pct:.3g}% exceeds limit")
    if not 0 < dp_core < dp_fan * 1.1:
        raise ValueError("Core pressure loss nonphysical relative to fan pressure rise")
    center = surfaces["center"]
    plenum = (center.centers[:, 0] > c["core"]["start_m"] + c["core"]["thickness_m"]) & (
        center.centers[:, 0] < c["enclosure"]["depth_m"] - c["shroud"]["length_m"]
    )
    if not np.any(plenum):
        raise ValueError("Center-plane output does not cover the plenum")
    weights = center.areas[plenum]
    axial = center.fields["U"][plenum, 0]
    plenum_reverse = float(weights[axial < 0].sum() / weights.sum())
    metrics = {
        "result_kind": "cfd_prediction",
        "symmetry_factor": symmetry_factor,
        "face_area_convention": "quadrant polygon area multiplied by symmetry factor",
        "design": c["name"],
        "config_sha256": manifest["config_sha256"],
        "evaluation_config_sha256": digest(c),
        "flow_m3_s": float(q),
        "mass_flow_kg_s": float(q * air.rho),
        "core_pressure_pa": dp_core,
        "fan_pressure_pa": dp_fan,
        "fan_curve_pressure_pa": curve_pressure,
        "fan_equilibrium_error_pct": fan_error_pct,
        "hydraulic_power_w": float(q * dp_fan),
        "estimated_electric_w": float(q * dp_fan / c["fan"]["efficiency"]),
        "mass_balance_error_pct": float(imbalance),
        "core_flux_error_pct": core_imbalance,
        "thermal_flux_normalization_factor": float(q / q_core),
        "flow_stability_pct": stability,
        "final_initial_residuals": residuals,
        "solver_iterations": float(outlet[-1, 0]),
        "velocity_change_20_iterations_pct": change,
        "sample_time": time,
        "solver_warnings": [line for line in solver.splitlines() if "Warning" in line],
        "plenum_center_plane_reverse_area_fraction": plenum_reverse,
        "plenum_center_plane_min_axial_velocity_m_s": float(axial.min()),
        "bounding_messages": len(re.findall(r"bounding (?:k|omega|epsilon)", solver)),
        "cfd_verification_passed": True,
        **uniformity(u, a),
    }
    if metrics["reverse_flow_fraction"] > 0.001:
        raise ValueError("Core reverse flow invalidates the one-pass thermal model")
    if max(u) > 0.1 * 350:
        raise ValueError("Incompressible low-speed assumption exceeded")
    cells = re.search(r"cells:\s*(\d+)", mesh_log)
    metrics["mesh_cells"] = int(cells.group(1)) if cells else None
    write_json(path / "metrics.json", metrics)
    pd.DataFrame(
        {
            "y_m": face.centers[:, 1],
            "z_m": face.centers[:, 2],
            "velocity_m_s": u * (q / q_core),
            "sampled_raw_velocity_m_s": u,
            "area_m2": a,
        }
    ).to_csv(path / "core_face.csv", index=False)
    # Persist a compact history for audit and figure regeneration.
    pd.DataFrame(
        {
            "iteration": outlet[:, 0],
            "flow_out_m3_s": outlet[:, 1] * symmetry_factor,
            "flow_in_m3_s": -inlet[:, 1] * symmetry_factor,
        }
    ).to_csv(path / "convergence.csv", index=False)
    return metrics


def read_vtp(path: Path) -> Surface:
    """OpenFOAM v1912 XML polydata, inline uncompressed binary or ASCII."""
    root = ET.parse(path).getroot()
    if root.get("compressor") or root.get("byte_order") != "LittleEndian":
        raise ValueError("Unsupported compressed or big-endian VTP")
    types = {
        "Float32": "<f4",
        "Float64": "<f8",
        "Int32": "<i4",
        "Int64": "<i8",
        "UInt32": "<u4",
        "UInt64": "<u8",
    }
    header_bytes = 8 if root.get("header_type") == "UInt64" else 4

    def data(node):
        if node is None:
            raise ValueError("Missing VTP array")
        dtype = np.dtype(types[node.get("type")])
        fmt = node.get("format")
        if fmt == "ascii":
            result = np.fromstring(node.text or "", sep=" ", dtype=dtype)
        elif fmt == "binary":
            payload = base64.b64decode("".join((node.text or "").split()))
            size = int.from_bytes(payload[:header_bytes], "little")
            if len(payload) - header_bytes != size:
                raise ValueError("VTP payload length mismatch")
            result = np.frombuffer(payload[header_bytes:], dtype=dtype)
        else:
            raise ValueError(f"Unsupported VTP format: {fmt}")
        return result.reshape(-1, int(node.get("NumberOfComponents", "1")))

    piece = root.find("./PolyData/Piece")
    if piece is None:
        raise ValueError("Missing VTP polydata")
    points = data(piece.find("./Points/DataArray")).astype(float)
    conn = data(piece.find("./Polys/DataArray[@Name='connectivity']")).ravel()
    offsets = data(piece.find("./Polys/DataArray[@Name='offsets']")).ravel()
    polygons, centers, areas = [], [], []
    offset = 0
    for stop in offsets:
        ids = conn[offset : int(stop)].astype(int).tolist()
        offset = int(stop)
        p = points[ids]
        tri = 0.5 * np.linalg.norm(np.cross(p[1:-1] - p[0], p[2:] - p[0]), axis=1)
        total = float(tri.sum())
        if total <= 0:
            raise ValueError("Degenerate VTP polygon")
        centers.append(np.average((p[0] + p[1:-1] + p[2:]) / 3, weights=tri, axis=0))
        areas.append(total)
        polygons.append(ids)
    fields = {
        node.get("Name"): data(node).astype(float) for node in piece.findall("./CellData/DataArray")
    }
    if not fields or any(
        len(v) != len(polygons) or not np.isfinite(v).all() for v in fields.values()
    ):
        raise ValueError("VTP must contain finite cell fields")
    return Surface(points, polygons, np.array(centers), np.array(areas), fields)


def residual_history(text: str) -> list[dict]:
    history = []
    blocks = re.split(r"^Time = ([0-9.eE+-]+)\s*$", text, flags=re.M)
    for i in range(1, len(blocks), 2):
        residuals = {}
        for field, value in re.findall(
            r"Solving for (\w+), Initial residual = ([\deE.+-]+)", blocks[i + 1]
        ):
            residuals.setdefault(field, float(value))
        if residuals:
            history.append({"iteration": float(blocks[i]), "residuals": residuals})
    if not history:
        raise ValueError("Missing solver residual records")
    return history


def read_vector_field(path: Path) -> np.ndarray:
    text = path.read_text()
    match = re.search(
        r"internalField\s+nonuniform\s+List<vector>\s+(\d+)\s*\((.*?)\)\s*;", text, re.S
    )
    if not match:
        raise ValueError("Expected ASCII nonuniform velocity snapshot")
    values = np.fromstring(match.group(2).replace("(", "").replace(")", ""), sep=" ")
    if values.size != int(match.group(1)) * 3 or not np.isfinite(values).all():
        raise ValueError("Incomplete/nonfinite velocity snapshot")
    return values.reshape(-1, 3)
