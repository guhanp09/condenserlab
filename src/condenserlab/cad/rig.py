"""Mechanical rig fixture, shroud, mounting feet, loop and sensor drawing."""

from __future__ import annotations

import copy
from pathlib import Path

from condenserlab.cad.assembly import generate
from condenserlab.config import load_design, load_yaml


def generate_rig(root: Path) -> dict:
    c = copy.deepcopy(load_design("baseline", root))
    overrides = load_yaml(root / "configs/test_rig.yaml")
    for group in ("enclosure", "core", "fan", "shroud"):
        c[group].update(overrides[group])
    c.update({"name": "test_rig", "label": "Low-voltage water-to-air fixture"})
    # Different fan/core: the large-rig pressure/UA assumptions are never used
    # to predict this hardware. This function generates mechanical interfaces.
    return generate(c, root / "experiments/test_rig/cad")
