"""Actually reopen native FreeCAD files, inspect gap, and recompute a property."""

import json

import FreeCAD as App

from condenserlab.cad.assembly import Component  # noqa: F401 — restore proxy module
from condenserlab.config import ROOT, design_names
from condenserlab.provenance import write_json

results = []
for name in design_names():
    path = ROOT / "cad/exports" / name / f"{name}.FCStd"
    doc = App.openDocument(str(path))
    shroud, fan = doc.getObject("shroud"), doc.getObject("fanEnvelope")
    gap = fan.Shape.distToShape(shroud.Shape)[0] / 1000
    old = shroud.Shape.Volume
    length = shroud.Length.Value
    shroud.Length = length + 1
    shroud.touch()
    doc.recompute()
    changed = abs(shroud.Shape.Volume - old) > 1e-4
    if not shroud.Shape.isValid() or not changed or abs(gap - 0.002) > 1e-6:
        raise ValueError(f"Native CAD validation failed: {name}, gap={gap}, changed={changed}")
    results.append(
        {
            "design": name,
            "native_restored": True,
            "editable_recompute_passed": changed,
            "minimum_reference_rotor_gap_m": gap,
        }
    )
    # Close without saving the test edit.
    App.closeDocument(doc.Name)
write_json(ROOT / "validation/analytical/native_cad_checks.json", results)
print(json.dumps(results, indent=2))
