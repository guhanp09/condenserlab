"""OpenCFD OpenFOAM v1912 simpleFoam case generation (Debian bookworm)."""

from __future__ import annotations

from pathlib import Path

import yaml

from condenserlab.cfd.mesh import block_mesh, header
from condenserlab.provenance import metadata, write_json
from condenserlab.thermal.models import air_properties, operating_point, porous_coefficients


def field(path: Path, name: str, cls: str, dims: str, initial: str, patches: dict) -> None:
    patches = {**patches, "symmetryCuts": "type symmetry;"}
    text = (
        header(name, cls)
        + f"dimensions {dims};\ninternalField uniform {initial};\nboundaryField\n{{\n"
    )
    for patch, value in patches.items():
        text += f"{patch} {{ {value} }}\n"
    path.write_text(text + "}\n")


def generate(c: dict, path: Path, level: str = "medium") -> None:
    for directory in ("0", "constant", "system"):
        (path / directory).mkdir(parents=True, exist_ok=True)
    stats = block_mesh(c, level, path / "system/blockMeshDict")
    write_json(path / "mesh_plan.json", stats)
    write_json(path / "run_manifest.json", metadata(c, "cfd_case_prepared_not_executed"))
    (path / "configuration.yaml").write_text(yaml.safe_dump(c, sort_keys=False))
    air = air_properties(c["conditions"]["reference_ambient_c"], c["conditions"])
    # Retain a kinematic audit copy of the assumed fan table. The runner
    # matches fixed suction-pressure CFD trials to the physical Pa curve.
    curve = " ".join(f"({q:.10g} {dp / air.rho:.12g})" for q, dp in c["fan_table"])
    (path / "constant/fanCurve").write_text("(\n" + curve + "\n)\n")
    initial_pressure = operating_point(c).fan_pressure_pa / air.rho
    field(
        path / "0/p",
        "p",
        "volScalarField",
        "[0 2 -2 0 0 0 0]",
        "0",
        {
            "inlet": "type totalPressure; p0 uniform 0; value uniform 0;",
            "fan": f"type fixedValue; value uniform {-initial_pressure:.12g};",
            "walls": "type zeroGradient;",
            "upstreamWalls": "type zeroGradient;",
        },
    )
    field(
        path / "0/U",
        "U",
        "volVectorField",
        "[0 1 -1 0 0 0 0]",
        "(1 0 0)",
        {
            "inlet": "type pressureInletOutletVelocity; value uniform (1 0 0);",
            "fan": "type pressureInletOutletVelocity; value uniform (3 0 0);",
            "walls": "type noSlip;",
            "upstreamWalls": "type slip;",
        },
    )
    for name, dims, value, wall in (
        ("k", "[0 2 -2 0 0 0 0]", "0.00375", "kqRWallFunction"),
        ("omega", "[0 0 -1 0 0 0 0]", "3.0", "omegaWallFunction"),
        ("nut", "[0 2 -1 0 0 0 0]", "0", "nutkWallFunction"),
    ):
        boundary = {
            "inlet": f"type fixedValue; value uniform {value};",
            "fan": f"type inletOutlet; inletValue uniform {value}; value uniform {value};",
            "walls": f"type {wall}; value uniform {value};",
            "upstreamWalls": "type zeroGradient;",
        }
        if name == "nut":
            boundary["inlet"] = boundary["fan"] = "type calculated; value uniform 0;"
        field(path / f"0/{name}", name, "volScalarField", dims, value, boundary)
    (path / "constant/transportProperties").write_text(
        header("transportProperties")
        + f"transportModel Newtonian;\nnu [0 2 -1 0 0 0 0] {air.nu:.12g};\n"
    )
    (path / "constant/turbulenceProperties").write_text(
        header("turbulenceProperties") + "simulationType RAS;\n"
        "RAS { RASModel kOmegaSST; turbulence on; printCoeffs on; }\n"
    )
    d, f = porous_coefficients(c)
    mult = c["cfd"]["transverse_resistance_multiplier"]
    (path / "constant/fvOptions").write_text(header("fvOptions"))
    (path / "constant/porosityProperties").write_text(
        header("porosityProperties")
        + f"""
coreResistance
{{type DarcyForchheimer; active yes; cellZone coreZone;
 DarcyForchheimerCoeffs
 {{d ({d} {d * mult} {d * mult}); f ({f} {f * mult} {f * mult});
  coordinateSystem {{type cartesian; origin (0 0 0);
   coordinateRotation {{type axesRotation; e1 (1 0 0); e2 (0 1 0);}}}}
 }}
}}
"""
    )
    if c["cfd"]["solver"] == "simpleFoam":
        # fvOptions inserts resistance before SIMPLE equation relaxation;
        # porousSimpleFoam adds its native source after relaxation instead.
        (path / "constant/fvOptions").write_text(
            header("fvOptions")
            + f"""
coreResistance
{{type explicitPorositySource; active yes;
 explicitPorositySourceCoeffs
 {{selectionMode cellZone; cellZone coreZone; type DarcyForchheimer;
  DarcyForchheimerCoeffs
  {{d ({d} {d * mult} {d * mult}); f ({f} {f * mult} {f * mult});
   coordinateSystem {{type cartesian; origin (0 0 0);
    coordinateRotation {{type axesRotation; e1 (1 0 0); e2 (0 1 0);}}}}
  }}
 }}
}}
"""
        )
        (path / "constant/porosityProperties").write_text(header("porosityProperties"))
    k = c["core"]
    lo, hi = k["start_m"] + 1e-8, k["start_m"] + k["thickness_m"] - 1e-8
    (path / "system/topoSetDict").write_text(
        header("topoSetDict")
        + f"""
actions
(
 {{name quadrant; type cellSet; action new; source boxToCell;
   sourceInfo {{box (-2 -1e-9 -1e-9) (2 1 1);}}}}
 {{name coreCells; type cellSet; action new; source boxToCell;
   sourceInfo {{box ({lo} -1 -1) ({hi} 1 1);}}}}
 {{name coreZone; type cellZoneSet; action new; source setToCellZone;
   sourceInfo {{set coreCells;}}}}
);
"""
    )
    (path / "system/fvSchemes").write_text(
        header("fvSchemes")
        + """
ddtSchemes {default steadyState;}
gradSchemes {default Gauss linear; grad(U) cellLimited Gauss linear 1;}
divSchemes
{
 default none;
 div(phi,U) bounded Gauss upwind;
 div(phi,k) bounded Gauss upwind;
 div(phi,omega) bounded Gauss upwind;
 div((nuEff*dev2(T(grad(U))))) Gauss linear;
}
laplacianSchemes {default Gauss linear corrected;}
interpolationSchemes {default linear;}
snGradSchemes {default corrected;}
wallDist {method meshWave;}
fluxRequired {default no; p;}
"""
    )
    if c["cfd"].get("pressure_diffusivity_interpolation") == "harmonic":
        schemes = path / "system/fvSchemes"
        schemes.write_text(
            schemes.read_text().replace(
                "laplacianSchemes {default Gauss linear corrected;}",
                "laplacianSchemes {default Gauss linear corrected; "
                "laplacian(rAU,p) Gauss harmonic corrected;}",
            )
        )
    # Stop the solver more tightly than the acceptance residual so local
    # velocity changes can settle before SIMPLE exits automatically.
    residual = 0.1 * c["cfd"]["residual_limit"]
    pressure_relaxation = c["cfd"].get("pressure_relaxation", 0.1)
    momentum_relaxation = c["cfd"].get("momentum_relaxation", 0.2)
    (path / "system/fvSolution").write_text(
        header("fvSolution")
        + f"""
solvers
{{
 p {{solver GAMG; tolerance 1e-10; relTol 0; smoother DICGaussSeidel;}}
 "(U|k|omega)" {{solver smoothSolver; smoother symGaussSeidel; tolerance 1e-10; relTol 0;}}
}}
SIMPLE
{{
 nNonOrthogonalCorrectors 2; nUCorrectors {c["cfd"]["momentum_correctors"]};
 consistent no;
 residualControl {{p {residual}; U {residual}; k {residual}; omega {residual};}}
}}
relaxationFactors
{{fields {{p {pressure_relaxation};}}
 equations {{U {momentum_relaxation}; k 0.3; omega 0.3;}}}}
"""
    )
    funcs = []
    for patch in ("inlet", "fan"):
        funcs.append(f"""
{patch}Flux
{{type surfaceFieldValue; libs ("libfieldFunctionObjects.so");
 writeControl timeStep; writeInterval 1; log yes;
 regionType patch; name {patch}; operation sum; fields (phi); writeFields no;
}}
""")
    funcs.append("""
yPlusCheck
{type yPlus; libs ("libfieldFunctionObjects.so"); writeControl writeTime; log yes;}
""")
    # Sampling at core mid-plane and adjacent upstream/downstream planes plus
    # center plane for actual field plots. Cell-valued polygons preserve areas.
    planes = {
        "coreFace": (k["start_m"] + k["thickness_m"] / 2 - 0.0001, (1, 0, 0)),
        "coreUp": (k["start_m"] - k["thickness_m"], (1, 0, 0)),
        "coreDown": (k["start_m"] + 2 * k["thickness_m"], (1, 0, 0)),
        "center": (0, (0, 0, 1)),
    }
    surfaces = []
    for name, (x, normal) in planes.items():
        point = f"{x} 0 0" if name != "center" else "0 0 0.00001"
        surfaces.append(f"""{name}
 {{type cuttingPlane; planeType pointAndNormal;
   pointAndNormalDict {{point ({point}); normal ({" ".join(map(str, normal))});}}
   interpolate false;}}
""")
    funcs.append(
        """
planes
{type surfaces; libs ("libsampling.so"); writeControl writeTime;
 surfaceFormat vtk; formatOptions {vtk {legacy true; format ascii;}}
 fields (U p); interpolationScheme cellPoint;
 surfaces ("""
        + "\n".join(surfaces)
        + ");}\n"
    )
    control = (
        header("controlDict")
        + f"""
application {c["cfd"]["solver"]};
startFrom startTime; startTime 0; stopAt endTime; endTime {c["cfd"]["max_iterations"]};
deltaT 1; writeControl timeStep; writeInterval 20; purgeWrite 2;
writeFormat ascii; writePrecision 10; writeCompression off;
timeFormat general; timePrecision 8; runTimeModifiable false;
functions {{ {"".join(funcs)} }}
"""
    )
    (path / "system/controlDict").write_text(control)
    (path / "case.foam").touch()

    if c["cfd"].get("wall_treatment") == "continuous":
        nut = path / "0/nut"
        nut.write_text(nut.read_text().replace("nutkWallFunction", "nutUSpaldingWallFunction"))
        omega = path / "0/omega"
        omega.write_text(
            omega.read_text().replace(
                "type omegaWallFunction;", "type omegaWallFunction; blended true;"
            )
        )

    # Optional, explicit model-sensitivity branch. Primary inputs always record
    # the chosen RANS closure; restart values never override its boundary model.
    if c["cfd"].get("turbulence_model", "kOmegaSST") == "realizableKE":
        props = path / "constant/turbulenceProperties"
        props.write_text(props.read_text().replace("kOmegaSST", "realizableKE"))
        omega = path / "0/omega"
        epsilon = omega.read_text().replace("omega", "epsilon")
        epsilon = epsilon.replace("[0 0 -1 0 0 0 0]", "[0 2 -3 0 0 0 0]")
        epsilon = epsilon.replace("uniform 3.0", "uniform 0.0010125")
        epsilon = epsilon.replace(
            "type epsilonWallFunction;", "type epsilonWallFunction; lowReCorrection true;"
        )
        (path / "0/epsilon").write_text(epsilon)
        omega.unlink()
        nut = path / "0/nut"
        nut.write_text(nut.read_text().replace("nutkWallFunction", "nutUSpaldingWallFunction"))
        for name in ("fvSchemes", "fvSolution"):
            target = path / "system" / name
            target.write_text(target.read_text().replace("omega", "epsilon"))
