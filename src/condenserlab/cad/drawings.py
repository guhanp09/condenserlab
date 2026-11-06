"""Dimensioned SVG views from SI parameters; drawings complement solid exports."""

from __future__ import annotations

from html import escape
from pathlib import Path

from condenserlab.config import shroud_profile


def drawing(c: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    e, k, s = (c[key] for key in ("enclosure", "core", "shroud"))
    scale = 600  # pixels/m, drawing dimensions are explicitly mm
    x0, y0 = 100, 230
    w, h, depth = e["width_m"], e["height_m"], e["depth_m"]
    x, r = shroud_profile(c)
    points = " ".join(
        f"{x0 + xx * scale:.2f},{y0 - rr * scale:.2f}" for xx, rr in zip(x, r, strict=True)
    )
    lower = " ".join(
        f"{x0 + xx * scale:.2f},{y0 + rr * scale:.2f}" for xx, rr in zip(x, r, strict=True)
    )
    fan_r = c["fan"]["diameter_m"] / 2
    cx, cy = 630, 230
    lip_note = (
        f"Rounded contour: {s.get('lip_segments', 8)} segments over "
        f"{s.get('lip_sweep_degrees', 90):g}° circular arc; CAD and CFD stations match."
        if s["lip_radius_m"]
        else "Straight/conical contour; no circular inlet blend."
    )
    axial_radius = s.get("lip_axial_radius_m", s["lip_radius_m"])
    lip_dimension = f"lip R={s['lip_radius_m'] * 1000:.0f}"
    if axial_radius != s["lip_radius_m"]:
        lip_dimension = f"ellipse a/b={axial_radius * 1000:.0f}/{s['lip_radius_m'] * 1000:.0f}"
        lip_note = (
            f"Elliptical entry: axial/radial semi-axes {axial_radius * 1000:.0f}/"
            f"{s['lip_radius_m'] * 1000:.0f} mm; "
            f"{s.get('lip_segments', 8)} chords over {s.get('lip_sweep_degrees', 90):g}°; "
            "identical CAD/CFD profile."
        )
    text = f'''<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="590" viewBox="0 0 1000 590">
<defs><marker id="arrow" markerWidth="6" markerHeight="6" refX="3" refY="3" orient="auto-start-reverse"><path d="M6 0L0 3L6 6" fill="none" stroke="#334155"/></marker></defs>
<rect width="1000" height="590" fill="white"/>
<style>text{{font-family:Arial,sans-serif;fill:#172a40}} .solid{{fill:none;stroke:#172a40;stroke-width:2}} .dim{{stroke:#64748b;stroke-width:1;marker-start:url(#arrow);marker-end:url(#arrow)}} .note{{font-size:13px}}</style>
<text x="45" y="40" font-size="23">CondenserLab — {escape(c["label"])}</text>
<text x="45" y="65" class="note">Dimensions mm · x is airflow axis · nominal dimensions · engineering study, Rev 0</text>
<rect x="{x0}" y="{y0 - h * scale / 2}" width="{depth * scale}" height="{h * scale}" class="solid"/>
<rect x="{x0 + k["start_m"] * scale}" y="{y0 - k["height_m"] * scale / 2}" width="{k["thickness_m"] * scale}" height="{k["height_m"] * scale}" fill="#b6cfdf" stroke="#172a40"/>
<polyline points="{points}" class="solid"/><polyline points="{lower}" class="solid"/>
<line x1="{x0 + depth * scale}" y1="{y0 - fan_r * scale}" x2="{x0 + depth * scale}" y2="{y0 + fan_r * scale}" stroke="#c45e36" stroke-width="4"/>
<line x1="{x0}" y1="390" x2="{x0 + depth * scale}" y2="390" class="dim"/>
<text x="{x0 + depth * scale / 2 - 30}" y="410">{depth * 1000:.0f} depth</text>
<line x1="{x0 + x[0] * scale}" y1="80" x2="{x0 + x[-1] * scale}" y2="80" class="dim"/>
<text x="{x0 + x[0] * scale}" y="100" class="note">L={s["length_m"] * 1000:.0f}; {lip_dimension}</text>
<text x="{x0}" y="445" class="note">SIDE SECTION: core x={k["start_m"] * 1000:.0f} to {(k["start_m"] + k["thickness_m"]) * 1000:.0f}</text>
<rect x="{cx - w * scale / 2}" y="{cy - h * scale / 2}" width="{w * scale}" height="{h * scale}" class="solid"/>
<circle cx="{cx}" cy="{cy}" r="{r[-1] * scale}" class="solid"/>
<circle cx="{cx}" cy="{cy}" r="{fan_r * scale}" fill="none" stroke="#c45e36" stroke-dasharray="5 4"/>
<circle cx="{cx}" cy="{cy}" r="{s["flange_outer_diameter_m"] * scale / 2}" class="solid"/>
'''
    pitch = s["mounting_pitch_m"] * scale / 2
    for yy in (-pitch, pitch):
        for zz in (-pitch, pitch):
            text += f'<circle cx="{cx + yy}" cy="{cy + zz}" r="{s["mounting_hole_diameter_m"] * scale / 2}" class="solid"/>'
    text += f'''
<line x1="{cx - w * scale / 2}" y1="390" x2="{cx + w * scale / 2}" y2="390" class="dim"/>
<text x="{cx - 60}" y="410">{w * 1000:.0f} × {h * 1000:.0f} enclosure</text>
<text x="{cx - w * scale / 2}" y="445" class="note">DISCHARGE VIEW: fan Ø{fan_r * 2000:.0f}; bore Ø{r[-1] * 2000:.0f}</text>
<text x="45" y="490" class="note">4× Ø{s["mounting_hole_diameter_m"] * 1000:.1f} holes on {s["mounting_pitch_m"] * 1000:.0f} square pitch; flange Ø{s["flange_outer_diameter_m"] * 1000:.0f}</text>
<text x="45" y="513" class="note">Shroud radial wall {s["wall_m"] * 1000:.0f}; tip gap {s["tip_clearance_m"] * 1000:.0f}; entry Ø{r[0] * 2000:.1f}; enclosure wall {e["wall_m"] * 1000:.0f}</text>
<text x="45" y="536" class="note">Proposed print tolerance ±0.3; sheet cut ±0.5; verify actual fan swept envelope and core interfaces before fabrication.</text>
<text x="45" y="559" class="note">{lip_note}</text>
</svg>'''
    path.write_text(text)
