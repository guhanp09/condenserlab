"""Body-fitted multiblock O-grid: square plenum and circular fan shroud.

Nine cross-section blocks upstream; five in the shroud. All station faces
match. Circular cross sections use exact arcs; axial contour is the shared
CAD polyline. No STL snapping or unresolved porous fins are required.
"""

from __future__ import annotations

import math
from collections import defaultdict
from pathlib import Path

import numpy as np

from condenserlab.config import shroud_profile


def header(obj: str, cls: str = "dictionary") -> str:
    return f"FoamFile\n{{version 2.0; format ascii; class {cls}; object {obj};}}\n"


def block_mesh(c: dict, level: str, path: Path) -> dict:
    levels = c["cfd"]["levels"]
    if level not in levels:
        raise ValueError(f"Mesh level must be one of {levels}")
    h = c["cfd"]["cell_sizes_m"][levels.index(level)]
    xs, rs = shroud_profile(c)
    start = float(xs[0])
    core = c["core"]
    x_pre = [
        -c["cfd"]["upstream_length_m"],
        0,
        core["start_m"],
        core["start_m"] + core["thickness_m"] / 2,
        core["start_m"] + core["thickness_m"],
    ]
    if c["shroud"]["lip_radius_m"]:
        # Match axial cell widths at the short circular blend. Abrupt 15:1
        # neighbor size jumps made the otherwise modest-angle cells singular.
        # Add stations only on straight portions; CAD contour is unchanged.
        profile_x, profile_r = xs.copy(), rs.copy()
        lip_end = c["shroud"].get("lip_segments", 8)
        step0 = min(float(xs[1] - xs[0]), float(xs[lip_end] - xs[lip_end - 1]))

        def graded_positions(a: float, b: float, step: float) -> list[float]:
            values = [a]
            while b - values[-1] > 1.5 * step:
                values.append(values[-1] + step)
                step = min(h, step * 1.3)
            values.append(b)
            return values

        backwards = graded_positions(-start, -x_pre[-1], step0)
        upstream = np.array([-v for v in backwards[-2:0:-1]])
        downstream = np.array(graded_positions(float(xs[lip_end]), float(xs[-1]), step0)[1:])
        xs = np.r_[x_pre, upstream, xs[: lip_end + 1], downstream]
        rs = np.interp(xs, profile_x, profile_r)
    else:
        xs = np.r_[x_pre, xs]
        rs = np.r_[np.full(len(x_pre), rs[0]), rs]
    # All upstream cross sections have inner square, circle and outer square.
    outer = core["width_m"] / 2
    inner = min(rs) * 0.38
    signs = [(-1, -1), (1, -1), (1, 1), (-1, 1)]
    vertices, stations = [], []
    for x, radius in zip(xs, rs, strict=True):
        ids = []
        for scale in (inner, radius / math.sqrt(2), outer):
            for sy, sz in signs:
                ids.append(len(vertices))
                vertices.append((float(x), sy * scale, sz * scale))
        stations.append(ids)
    n = max(4, math.ceil((math.pi * max(rs) / 2) / h))
    n += n % 2
    if c["shroud"]["lip_radius_m"] and c["shroud"]["inlet_extra_radius_m"]:
        n = max(n, 32 if c["cfd"].get("radial_grading", 1.0) != 1 else 18)
    nr = max(3, math.ceil((min(rs) - inner) / h))
    no = max(2, math.ceil((outer - max(rs) / math.sqrt(2)) / h))
    if c["shroud"]["lip_radius_m"]:
        nr = max(nr, 12)
        no = max(no, 12)
    wall_resolved = c["cfd"].get("wall_resolved", False)
    if wall_resolved:
        nr = max(nr, [20, 28, 40][levels.index(level)])
        no = max(no, [40, 56, 80][levels.index(level)])
    blocks, face_owners, cells = [], defaultdict(list), 0
    for idx in range(len(xs) - 1):
        upstream = xs[idx] < start - 1e-9
        quads = [([0, 1, 2, 3], n, n, "1")]
        for ring, radial in ((0, nr), (1, no)):
            if ring == 1 and not upstream:
                continue
            for j in range(4):
                k = (j + 1) % 4
                quads.append(
                    (
                        [4 * ring + j, 4 * (ring + 1) + j, 4 * (ring + 1) + k, 4 * ring + k],
                        radial,
                        n,
                        ("0.01" if ring == 0 else "((0.5 0.5 100) (0.5 0.5 0.01))")
                        if wall_resolved
                        else str(c["cfd"].get("radial_grading", 1.0)),
                    )
                )
        nx = max(1, math.ceil((xs[idx + 1] - xs[idx]) / h))
        if core["start_m"] - 1e-9 <= xs[idx] < core["start_m"] + core["thickness_m"] - 1e-9:
            nx = max(nx, [4, 6, 8][levels.index(level)])
        for quad, na, nb, radial_grading in quads:
            ids = [stations[idx][q] for q in quad] + [stations[idx + 1][q] for q in quad]
            blocks.append(
                f"hex ({' '.join(map(str, ids))}) ({na} {nb} {nx}) "
                f"simpleGrading ({radial_grading} 1 1)"
            )
            cells += na * nb * nx
            # Hex outward face ordering.
            for local in (
                (0, 3, 2, 1),
                (4, 5, 6, 7),
                (0, 1, 5, 4),
                (1, 2, 6, 5),
                (2, 3, 7, 6),
                (3, 0, 4, 7),
            ):
                face = [ids[index] for index in local]
                face_owners[tuple(sorted(face))].append(face)
    boundaries = defaultdict(list)
    for faces in face_owners.values():
        if len(faces) == 2:
            continue
        if len(faces) != 1:
            raise ValueError("Nonmanifold block interface")
        face = faces[0]
        x = [vertices[i][0] for i in face]
        if max(abs(v - xs[0]) for v in x) < 1e-9:
            patch = "inlet"
        elif max(abs(v - xs[-1]) for v in x) < 1e-9:
            patch = "fan"
        elif max(x) <= 1e-9 and min(x) < -1e-9:
            patch = "upstreamWalls"
        else:
            patch = "walls"
        boundaries[patch].append(face)
    edges = []
    for station, x, radius in zip(stations, xs, rs, strict=True):
        for j in range(4):
            theta = -math.pi / 2 + j * math.pi / 2
            edges.append(
                f"arc {station[4 + j]} {station[4 + (j + 1) % 4]} "
                f"({x:.12g} {radius * math.cos(theta):.12g} "
                f"{radius * math.sin(theta):.12g})"
            )
    lines = [header("blockMeshDict"), "convertToMeters 1;", "vertices ("]
    lines.extend(f"({x:.12g} {y:.12g} {z:.12g})" for x, y, z in vertices)
    lines.extend([");", "blocks (", *blocks, ");", "edges (", *edges, ");", "boundary ("])
    boundaries["symmetryCuts"] = []
    for patch, faces in boundaries.items():
        kind = (
            "symmetry"
            if patch == "symmetryCuts"
            else ("patch" if patch in ("inlet", "fan") else "wall")
        )
        lines.append(f"{patch} {{ type {kind}; faces (")
        lines.extend(f"({' '.join(map(str, f))})" for f in faces)
        lines.append("); }")
    lines.extend([");", "mergePatchPairs ();", ""])
    path.write_text("\n".join(lines))
    return {
        "level": level,
        "nominal_spacing_m": h,
        "expected_pre_subset_cells": cells,
        "expected_quarter_cells": cells // 4,
        "blocks": len(blocks),
        "circumferential_cells_per_quadrant": n,
        "inner_ring_radial_cells": nr,
        "outer_ring_radial_cells": no,
        "radial_grading": c["cfd"].get("radial_grading", 1.0),
        "stations": len(xs),
        "near_wall_strategy": (
            "Graded near-wall rings targeting y+ near or below one; verify actual y+"
            if wall_resolved
            else "SST wall functions; no resolved viscous sublayer"
        ),
    }
