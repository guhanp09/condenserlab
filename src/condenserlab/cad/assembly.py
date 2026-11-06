"""FreeCAD-native, editable solids. Import only inside FreeCAD Python.

Length properties are displayed in mm by FreeCAD; configuration and all exported
mesh coordinates use SI. STEP explicitly contains millimetre geometry.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

from condenserlab.config import shroud_profile
from condenserlab.provenance import metadata, write_json


def _modules():
    try:
        import FreeCAD as App
        import Part
    except ImportError as exc:
        raise RuntimeError(
            "FreeCAD Python unavailable. Run through scripts/linux-container.sh."
        ) from exc
    return App, Part


def _shape(component: str, c: dict):
    App, Part = _modules()
    v = App.Vector
    e, k, s = (c[n] for n in ("enclosure", "core", "shroud"))
    # FreeCAD geometry in mm, no implicit STL unit assumptions.
    w, h, depth, wall = [1000 * e[n] for n in ("width_m", "height_m", "depth_m", "wall_m")]
    if component == "enclosure":
        outer = Part.makeBox(depth, w, h, v(0, -w / 2, -h / 2))
        inner = Part.makeBox(
            depth + 2, w - 2 * wall, h - 2 * wall, v(-1, -w / 2 + wall, -h / 2 + wall)
        )
        return outer.cut(inner)
    if component == "core":
        return Part.makeBox(
            k["thickness_m"] * 1000,
            k["width_m"] * 1000,
            k["height_m"] * 1000,
            v(k["start_m"] * 1000, -k["width_m"] * 500, -k["height_m"] * 500),
        )
    if component == "fanEnvelope":
        return Part.makeCylinder(c["fan"]["diameter_m"] * 500, 20, v(depth - 20, 0, 0), v(1, 0, 0))
    x, r = shroud_profile(c)
    x, r = x * 1000, r * 1000
    if component == "shroud":
        t = s["wall_m"] * 1000
        points = [v(a, b, 0) for a, b in zip(x, r, strict=True)]
        points += [v(a, b + t, 0) for a, b in zip(x[::-1], r[::-1], strict=True)]
        points.append(points[0])
        ring = Part.Face(Part.makePolygon(points)).revolve(v(0, 0, 0), v(1, 0, 0), 360)
        flange_start = depth if s.get("external_flange", False) else depth - t
        flange = Part.makeCylinder(
            s["flange_outer_diameter_m"] * 500, t, v(flange_start, 0, 0), v(1, 0, 0)
        ).cut(Part.makeCylinder(r[-1], t + 2, v(flange_start - 1, 0, 0), v(1, 0, 0)))
        ring = ring.fuse(flange)
        pitch = s["mounting_pitch_m"] * 500
        for y in (-pitch, pitch):
            for z in (-pitch, pitch):
                ring = ring.cut(
                    Part.makeCylinder(
                        s["mounting_hole_diameter_m"] * 500,
                        t + 2,
                        v(flange_start - 1, y, z),
                        v(1, 0, 0),
                    )
                )
        return ring.removeSplitter()
    if component == "baffle":
        # Build directly along x to avoid hidden placements.
        plate = Part.makeBox(
            wall, w - 2 * wall, h - 2 * wall, v(x[0] - wall, -w / 2 + wall, -h / 2 + wall)
        )
        return plate.cut(
            Part.makeCylinder(
                r[0] + s["wall_m"] * 1000, wall + 2, v(x[0] - wall - 1, 0, 0), v(1, 0, 0)
            )
        )
    if component == "coreRails":
        # Two L-like retaining bars outside the sealed gross core face.
        # Rails sit outside enclosure and do not enter the CFD gross area.
        bars = [
            Part.makeBox(12, 6, h, v(k["start_m"] * 1000 - 12, sign * (w / 2 + 3) - 3, -h / 2))
            for sign in (-1, 1)
        ]
        return Part.makeCompound(bars)
    if component == "feet":
        blocks = []
        for px in (0.05 * 1000, depth - 50):
            for py in (-w / 2, w / 2 - 25):
                foot = Part.makeBox(35, 25, 3, v(px, py, -h / 2 - 3))
                hole = Part.makeCylinder(3, 5, v(px + 17.5, py + 12.5, -h / 2 - 4))
                blocks.append(foot.cut(hole))
        return Part.makeCompound(blocks)
    raise ValueError(f"Unknown CAD component {component}")


class Component:
    """Persistable FeaturePython proxy; editable shroud properties recompute geometry."""

    def __init__(self, obj, name: str, config: dict):
        obj.addProperty(
            "App::PropertyString", "Configuration", "Source"
        ).Configuration = json.dumps(config)
        obj.addProperty("App::PropertyString", "ComponentName", "Source").ComponentName = name
        if name == "shroud":
            for prop, key in (
                ("Length", "length_m"),
                ("LipRadius", "lip_radius_m"),
                ("ExtraRadius", "inlet_extra_radius_m"),
                ("TipClearance", "tip_clearance_m"),
            ):
                obj.addProperty("App::PropertyLength", prop, "Design")
                setattr(obj, prop, config["shroud"][key] * 1000)
            if "lip_axial_radius_m" in config["shroud"]:
                obj.addProperty("App::PropertyLength", "LipAxialRadius", "Design")
                obj.LipAxialRadius = config["shroud"]["lip_axial_radius_m"] * 1000
        obj.Proxy = self

    def execute(self, obj):
        c = json.loads(obj.Configuration)
        if obj.ComponentName == "shroud":
            for prop, key in (
                ("Length", "length_m"),
                ("LipRadius", "lip_radius_m"),
                ("ExtraRadius", "inlet_extra_radius_m"),
                ("TipClearance", "tip_clearance_m"),
            ):
                c["shroud"][key] = getattr(obj, prop).Value / 1000
            if "LipAxialRadius" in obj.PropertiesList:
                c["shroud"]["lip_axial_radius_m"] = obj.LipAxialRadius.Value / 1000
        obj.Shape = _shape(obj.ComponentName, c)

    def __getstate__(self):
        return None

    def __setstate__(self, _state):
        return None


def generate(c: dict, path: Path) -> dict:
    App, Part = _modules()
    path.mkdir(parents=True, exist_ok=True)
    doc = App.newDocument("CondenserLab_" + c["name"])
    names = ["enclosure", "core", "shroud", "baffle", "fanEnvelope", "feet", "coreRails"]
    objects = []
    for name in names:
        obj = doc.addObject("Part::FeaturePython", name)
        Component(obj, name, copy.deepcopy(c))
        obj.Label = name + (" (reference envelope)" if name in ("core", "fanEnvelope") else "")
        objects.append(obj)
    doc.recompute()
    stats = {}
    for obj in objects:
        shape = obj.Shape
        if shape.isNull() or not shape.isValid() or not shape.Solids:
            raise ValueError(f"Invalid or empty CAD solid: {obj.Name}")
        stats[obj.Name] = {
            "valid": shape.isValid(),
            "solids": len(shape.Solids),
            "volume_m3": shape.Volume * 1e-9,
        }
        # Explicit meshing-ready STL in METRES, not FreeCAD default mm.
        import MeshPart

        mesh = MeshPart.meshFromShape(
            Shape=shape, LinearDeflection=0.4, AngularDeflection=0.12, Relative=False
        )
        mesh.transform(App.Matrix(0.001, 0, 0, 0, 0, 0.001, 0, 0, 0, 0, 0.001, 0, 0, 0, 0, 1))
        mesh.write(str(path / f"{obj.Name}_m.stl"))
        # Triangle data feeds report isometrics from actual CAD tessellation.
        points, triangles = shape.tessellate(1.0)
        write_json(
            path / f"{obj.Name}_triangles.json",
            {
                "points_m": [[p.x / 1000, p.y / 1000, p.z / 1000] for p in points],
                "triangles": triangles,
            },
        )
    intersections = []
    # Exclude reference fan volume, core contacting walls and external mounting feet.
    physical = [
        o for o in objects if o.Name in ("enclosure", "shroud", "baffle", "feet", "coreRails")
    ]
    for i, a in enumerate(physical):
        for b in physical[i + 1 :]:
            volume = a.Shape.common(b.Shape).Volume * 1e-9
            if volume > 1e-10:
                intersections.append({"components": [a.Name, b.Name], "overlap_m3": volume})
    if intersections:
        raise ValueError(f"Unexpected physical component interferences: {intersections}")
    doc.recompute()
    doc.saveAs(str(path / f"{c['name']}.FCStd"))
    Part.export(objects, str(path / f"{c['name']}.step"))
    shroud_obj = doc.getObject("shroud")
    Part.export([shroud_obj], str(path / "shroud.step"))
    provenance = metadata(c, "cad_executed")
    provenance.update(
        {
            "freecad_version": App.Version(),
            "components": stats,
            "unexpected_interferences": intersections,
            "stl_units": "m",
            "step_units": "mm",
        }
    )
    write_json(path / "geometry_checks.json", provenance)
    App.closeDocument(doc.Name)
    return provenance
