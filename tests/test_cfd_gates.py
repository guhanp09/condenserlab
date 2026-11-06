"""Contract fixtures for CFD acceptance gates."""

import copy
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from condenserlab.cfd.postprocess import residual_history, verify
from condenserlab.config import digest


def fake_case(path: Path, c: dict):
    (path / "run_manifest.json").write_text(
        json.dumps({"solver_executed": True, "config_sha256": digest(c), "configuration": c})
    )
    (path / "log.checkMesh").write_text("cells: 100\nMesh OK.\nEnd\n")
    (path / ("log." + c["cfd"]["solver"])).write_text(
        "Floating point exception trapping enabled\nTime = 40\n"
        "GAMG: Solving for p, Initial residual = 1e-6, Final residual = 1e-8\n"
        "smoothSolver: Solving for Ux, Initial residual = 1e-6\n"
        "smoothSolver: Solving for Uy, Initial residual = 1e-6\n"
        "smoothSolver: Solving for Uz, Initial residual = 1e-6\n"
        "GAMG: Solving for p, Initial residual = 1e-7, Final residual = 1e-9\n"
        "smoothSolver: Solving for k, Initial residual = 1e-6, Final residual = 1e-8\n"
        "smoothSolver: Solving for omega, Initial residual = 1e-6, Final residual = 1e-8\nEnd\n"
    )
    q = 0.1764 * 1.3
    for name, sign in (("inlet", -1), ("fan", 1)):
        folder = path / f"postProcessing/{name}Flux/0"
        folder.mkdir(parents=True)
        np.savetxt(
            folder / "surfaceFieldValue.dat",
            np.column_stack(
                [np.arange(1, 41), np.full(40, sign * q / c["cfd"]["symmetry_factor"])]
            ),
        )
    for time in (20, 40):
        folder = path / str(time)
        folder.mkdir()
        (folder / "U").write_text("internalField nonuniform List<vector> 2 ((1.3 0 0) (1.3 0 0));")
    surface = """# vtk DataFile Version 2.0
SYNTHETIC CONTRACT FIXTURE
ASCII
DATASET POLYDATA
POINTS 4 float
.06 0 0 .06 .21 0 .06 .21 .21 .06 0 .21
POLYGONS 1 5
4 0 1 2 3
CELL_DATA 1
FIELD attributes 2
U 3 1 float
1.3 0 0
p 1 1 float
PRESSURE
"""
    folder = path / "postProcessing/planes/40"
    folder.mkdir(parents=True)
    for name, p in (("coreFace", -20), ("coreUp", 0), ("coreDown", -40), ("center", -20)):
        content = surface.replace("PRESSURE", str(p))
        if name == "center":
            content = content.replace(
                ".06 0 0 .06 .21 0 .06 .21 .21 .06 0 .21",
                ".08 0 .00001 .28 0 .00001 .28 .21 .00001 .08 .21 .00001",
            )
        (folder / f"{name}.vtk").write_text(content)


def test_acceptance_contract_and_normal_fpe_banner(cfg, tmp_path):
    fake_case(tmp_path, cfg)
    result = verify(cfg, tmp_path)
    assert result["mass_balance_error_pct"] == 0
    assert result["cfd_verification_passed"]
    history = pd.read_csv(tmp_path / "convergence.csv")
    assert np.allclose(history.flow_in_m3_s, history.flow_out_m3_s)
    assert history.flow_in_m3_s.iloc[-1] == pytest.approx(result["flow_m3_s"])


def test_first_pressure_residual_is_checked():
    history = residual_history(
        "Time = 2\nSolving for p, Initial residual = 0.1\nSolving for p, Initial residual = 1e-8\n"
    )
    assert history[-1]["residuals"]["p"] == 0.1


@pytest.mark.parametrize(
    "fault",
    [
        "residual",
        "mass",
        "pressure",
        "stale",
        "missing_plane",
        "field_change",
        "stale_velocity",
        "stale_flux",
        "unfinished_continuation",
        "trailing_incomplete_solve",
        "fatal",
    ],
)
def test_corrupt_outputs_fail_closed(cfg, tmp_path, fault):
    fake_case(tmp_path, cfg)
    c = copy.deepcopy(cfg)
    if fault == "residual":
        f = tmp_path / ("log." + cfg["cfd"]["solver"])
        f.write_text(
            f.read_text().replace("p, Initial residual = 1e-6", "p, Initial residual = .1")
        )
    elif fault == "mass":
        f = tmp_path / "postProcessing/inletFlux/0/surfaceFieldValue.dat"
        d = np.loadtxt(f)
        d[-1, 1] *= 0.95
        np.savetxt(f, d)
    elif fault == "pressure":
        f = tmp_path / "postProcessing/planes/40/coreDown.vtk"
        f.write_text(f.read_text().replace("-40", "40"))
    elif fault == "stale":
        c["shroud"]["lip_radius_m"] = 0.001
    elif fault == "missing_plane":
        (tmp_path / "postProcessing/planes/40/coreFace.vtk").unlink()
    elif fault == "field_change":
        f = tmp_path / "40/U"
        f.write_text(f.read_text().replace("1.3", "1.5"))
    elif fault == "stale_velocity":
        (tmp_path / "40").rename(tmp_path / "30")
    elif fault == "stale_flux":
        # Flux and plane outputs can agree with each other yet both lag the solver.
        (tmp_path / "postProcessing/planes/40").rename(tmp_path / "postProcessing/planes/38")
        for name in ("inlet", "fan"):
            f = tmp_path / f"postProcessing/{name}Flux/0/surfaceFieldValue.dat"
            np.savetxt(f, np.loadtxt(f)[:-2])
    elif fault == "unfinished_continuation":
        f = tmp_path / "run_manifest.json"
        manifest = json.loads(f.read_text())
        manifest["continuation_segments"] = [{"executed": False}]
        f.write_text(json.dumps(manifest))
    elif fault == "trailing_incomplete_solve":
        f = tmp_path / ("log." + cfg["cfd"]["solver"])
        block = f.read_text().split("Time = 40\n")[1].replace("End\n", "")
        f.write_text(f.read_text() + "Time = 41\n" + block)
    else:
        f = tmp_path / ("log." + cfg["cfd"]["solver"])
        f.write_text(f.read_text() + "FOAM FATAL ERROR\n")
    expected = {
        "stale_velocity": "Latest volume velocity snapshot",
        "stale_flux": "Flux history is not at final solver iteration",
    }.get(fault)
    with pytest.raises(ValueError, match=expected):
        verify(c, tmp_path)


def test_iteration_budget_only_change_preserves_verified_physics(cfg, tmp_path):
    fake_case(tmp_path, cfg)
    manifest_file = tmp_path / "run_manifest.json"
    manifest = json.loads(manifest_file.read_text())
    manifest["configuration"] = copy.deepcopy(cfg)
    manifest_file.write_text(json.dumps(manifest))
    current = copy.deepcopy(cfg)
    current["cfd"]["max_iterations"] *= 2
    result = verify(current, tmp_path)
    assert result["config_sha256"] == digest(cfg)
    assert result["evaluation_config_sha256"] == digest(current)
