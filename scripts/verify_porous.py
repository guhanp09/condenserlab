"""Real 1-D OpenFOAM Darcy verification at U=2 m/s (no invented CFD output)."""

import argparse
import copy
import re

import numpy as np

from condenserlab.cfd.case import generate
from condenserlab.cfd.mesh import header
from condenserlab.cfd.postprocess import read_vector_field, residual_history
from condenserlab.config import ROOT, load_design
from condenserlab.provenance import metadata, run, write_json
from condenserlab.thermal.models import air_properties, core_pressure

parser = argparse.ArgumentParser()
parser.add_argument("--solver", choices=["porousSimpleFoam", "simpleFoam"])
parser.add_argument("--tag", default="")
parser.add_argument("--harmonic", action="store_true")
args = parser.parse_args()
c = copy.deepcopy(load_design())
if args.solver:
    c["cfd"]["solver"] = args.solver
    c["cfd"]["porosity_treatment"] = (
        "fv_options" if args.solver == "simpleFoam" else "native_explicit"
    )
if args.harmonic:
    c["cfd"]["pressure_diffusivity_interpolation"] = "harmonic"
solver = c["cfd"]["solver"]
suffix = "_" + args.tag if args.tag else ""
c["cfd"]["max_iterations"] = 600
c["cfd"]["residual_limit"] = 1e-7
c["core"]["start_m"] = 0.10
case = ROOT / ("validation/analytical/porous_duct" + suffix)
generate(c, case, "coarse")
(case / "system/blockMeshDict").write_text(
    header("blockMeshDict")
    + """
convertToMeters 1;
vertices ((0 0 0) (.3 0 0) (.3 .1 0) (0 .1 0) (0 0 .1) (.3 0 .1) (.3 .1 .1) (0 .1 .1));
blocks (hex (0 1 2 3 4 5 6 7) (600 2 2) simpleGrading (1 1 1));
edges ();
boundary
(
 inlet {type patch; faces ((0 4 7 3));}
 fan {type patch; faces ((1 2 6 5));}
 walls {type wall; faces ((0 1 5 4) (3 7 6 2) (0 3 2 1) (4 5 6 7));}
 upstreamWalls {type wall; faces ();}
);
mergePatchPairs ();
"""
)
p = case / "0/p"
p.write_text(
    re.sub(
        r"inlet \{.*?\}",
        "inlet {type zeroGradient;}",
        re.sub(r"fan \{.*?\}", "fan {type fixedValue; value uniform 0;}", p.read_text()),
    )
)
p = case / "0/U"
s = re.sub(r"inlet \{.*?\}", "inlet {type fixedValue; value uniform (2 0 0);}", p.read_text())
s = re.sub(r"fan \{.*?\}", "fan {type zeroGradient;}", s).replace("type noSlip;", "type slip;")
s = s.replace("internalField uniform (1 0 0)", "internalField uniform (2 0 0)")
p.write_text(s)
p = case / "system/controlDict"
s = p.read_text()
s = s[: s.index("functions {")] + "functions {};\n"
s = s.replace("writeInterval 20;", "writeInterval 1;")
p.write_text(s)
(case / "constant/turbulenceProperties").write_text(
    header("turbulenceProperties") + "simulationType laminar;\n"
)
for cmd in (["blockMesh"], ["topoSet"], ["checkMesh"], [solver]):
    run(cmd, case, case / ("log." + cmd[0]))
times = sorted(
    [p for p in case.iterdir() if p.is_dir() and p.name.isdigit()], key=lambda p: int(p.name)
)
text = (times[-1] / "p").read_text()
m = re.search(r"internalField\s+nonuniform\s+List<scalar>\s+\d+\s*\((.*?)\)\s*;", text, re.S)
values = np.fromstring(m.group(1), sep=" ").reshape(2, 2, 600)
# No-slip losses absent. Sample far enough from the porous interface.
dp = float(np.mean(values[:, :, 100] - values[:, :, 400]))
air = air_properties(c["conditions"]["reference_ambient_c"], c["conditions"])
computed_pressure = dp * air.rho
expected = core_pressure(2.0, c, air)
final_residuals = residual_history((case / ("log." + solver)).read_text())[-1]["residuals"]
velocity = read_vector_field(times[-1] / "U")
max_cross_velocity = float(np.max(np.abs(velocity[:, 1:])))
result = {
    "verification_scope": "manufactured slip-wall pressure law; not assembly validation",
    "max_transverse_velocity_m_s": max_cross_velocity,
    "final_initial_residuals": final_residuals,
    "source": "actual OpenFOAM v1912 uniform Darcy–Forchheimer volume duct",
    "solver": solver,
    "velocity_m_s": 2.0,
    "predicted_pressure_pa": expected,
    "cfd_pressure_pa": computed_pressure,
    "relative_error_pct": abs(computed_pressure / expected - 1) * 100,
    "passed": (
        abs(computed_pressure / expected - 1) < 0.01
        and final_residuals["Ux"] < 1e-7
        and final_residuals["p"] < 1e-7
        and max_cross_velocity < 1e-8
    ),
}
write_json(ROOT / ("validation/analytical/porous_verification" + suffix + ".json"), result)
manifest = metadata(c, "manufactured_pressure_law_verification")
manifest.update(
    {
        "solver_executed": True,
        "solver": solver,
        "mode": "laminar",
        "benchmark_geometry_m": {
            "length": 0.3,
            "width": 0.1,
            "height": 0.1,
            "porous_start": 0.1,
            "porous_end": 0.14,
        },
        "benchmark_mesh_cells": 2400,
        "verification": result,
    }
)
write_json(case / "run_manifest.json", manifest)
print(result)
if not result["passed"]:
    raise SystemExit(1)
