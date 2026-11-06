"""Real OpenFOAM with safeguarded fan/system operating-point matching.

Each fixed-pressure trial must converge independently. No transient fan-boundary
oscillation is accepted as a steady operating point. Complete trial inputs,
solver logs and warm-start fields are retained for audit.
"""

from __future__ import annotations

import fcntl
import json
import math
import os
import re
import shutil
from pathlib import Path

import numpy as np

from condenserlab.cfd.case import generate
from condenserlab.cfd.postprocess import check_configuration, residual_history, verify
from condenserlab.provenance import metadata, run, write_json
from condenserlab.thermal.models import air_properties, fan_pressure, operating_point


def _patch_pressure(path: Path, pressure_pa: float, rho: float) -> None:
    text = path.read_text()
    text, count = re.subn(
        r"\bfan\s*\{[^}]*\}",
        f"fan {{type fixedValue; value uniform {-pressure_pa / rho:.14g};}}",
        text,
        flags=re.S,
    )
    if count != 1:
        raise ValueError("Cannot identify exactly one fan pressure boundary")
    path.write_text(text)


def copy_internal_field(source: Path, target: Path) -> None:
    """Restart internal values without importing an old case's boundary model."""
    previous, current = source.read_text(), target.read_text()
    dims = r"\bdimensions\s+(\[[^]]+\])\s*;"
    old_dims, new_dims = re.search(dims, previous), re.search(dims, current)
    if not old_dims or not new_dims or old_dims.group(1).split() != new_dims.group(1).split():
        raise ValueError(f"Restart field dimensions differ: {source} -> {target}")
    pattern = r"\binternalField\b[^;]*;"
    field = re.search(pattern, previous, re.S)
    if not field:
        raise ValueError(f"Missing restart internal field: {source}")
    updated, count = re.subn(pattern, lambda _: field.group(0), current, flags=re.S)
    if count != 1:
        raise ValueError(f"Invalid target internal field: {target}")
    target.write_text(updated)


def execute_trial(c: dict, trial: Path, manifest: dict) -> dict:
    """Continue legitimate completed solves until all external gates pass."""
    solver = c["cfd"]["solver"]
    log = trial / ("log." + solver)
    segments = manifest.get("continuation_segments", [])
    if segments and not segments[-1].get("executed"):
        partial = trial / segments[-1]["directory"] / ("log." + solver)
        if partial.exists():
            partial_text = partial.read_text()
            if not log.read_text().endswith(partial_text):
                with log.open("a") as combined:
                    combined.write("\n" + partial_text)
    if not log.exists():
        initial = trial / "initial_execution"
        initial.mkdir(exist_ok=False)
        control = trial / "system/controlDict"
        shutil.copy2(control, initial / "controlDict.full_budget")
        first_end = min(600, c["cfd"]["max_iterations"])
        control.write_text(
            re.sub(r"endTime\s+[^;]+;", f"endTime {first_end};", control.read_text())
        )
        shutil.copy2(control, initial / "controlDict")
        shutil.copy2(trial / "system/fvSolution", initial / "fvSolution")
        run([solver], trial, log)
        manifest["solver_executed"] = True
        write_json(trial / "run_manifest.json", manifest)
    while True:
        try:
            if not manifest.get("solver_executed"):
                raise ValueError("Initial solver execution did not complete")
            return verify(c, trial, require_fan_equilibrium=False)
        except ValueError as error:
            reason = str(error)
            recoverable = (
                "Velocity field change",
                "Flow instability",
                "Final initial residuals",
                "At least two written velocity",
                "Incomplete flux history",
                "Latest volume velocity snapshot is not at final solver iteration",
                "Latest sampled plane is not at final solver iteration",
                "Flux history is not at final solver iteration",
                "Latest solver continuation did not complete",
                "Initial solver execution did not complete",
            )
            if not reason.startswith(recoverable):
                raise
            last = residual_history(log.read_text())[-1]["iteration"]
            if last >= c["cfd"]["max_iterations"]:
                raise
            target = min(math.ceil((last + 200) / 20) * 20, c["cfd"]["max_iterations"])
            segment = (
                trial / "continuations" / f"{len(manifest.get('continuation_segments', [])):03d}"
            )
            segment.mkdir(parents=True, exist_ok=False)
            control, solution = trial / "system/controlDict", trial / "system/fvSolution"
            shutil.copy2(control, segment / "controlDict.before")
            shutil.copy2(solution, segment / "fvSolution.before")
            text = re.sub(r"startFrom\s+\w+;", "startFrom latestTime;", control.read_text())
            text = re.sub(r"endTime\s+[^;]+;", f"endTime {target:g};", text)
            control.write_text(text)
            solution_text = re.sub(r"residualControl\s*\{[^}]*\}", "", solution.read_text())
            final_residuals = next(
                row["residuals"]
                for row in reversed(residual_history(log.read_text()))
                if "p" in row["residuals"]
            )
            if final_residuals.get("p", 0) > c["cfd"]["residual_limit"]:
                match = re.search(r"fields\s*\{\s*p\s+([\d.eE+-]+)\s*;", solution_text)
                if match:
                    damping = max(0.05, float(match.group(1)) * 0.5)
                    solution_text = re.sub(
                        r"(fields\s*\{\s*p\s+)[\d.eE+-]+(\s*;)",
                        lambda m, damping=damping: m.group(1) + f"{damping:g}" + m.group(2),
                        solution_text,
                    )
            solution_text = solution_text.replace(
                "smoother GaussSeidel;", "smoother DICGaussSeidel;"
            )
            solution.write_text(solution_text)
            shutil.copy2(control, segment / "controlDict")
            shutil.copy2(solution, segment / "fvSolution")
            record = {
                "start_after": last,
                "end": target,
                "reason": reason,
                "directory": str(segment.relative_to(trial)),
                "executed": False,
                "total_iteration_budget": c["cfd"]["max_iterations"],
            }
            manifest.setdefault("continuation_segments", []).append(record)
            write_json(trial / "run_manifest.json", manifest)
            segment_log = segment / ("log." + solver)
            try:
                run([solver], trial, segment_log)
            finally:
                if segment_log.exists():
                    with log.open("a") as combined:
                        combined.write("\n" + segment_log.read_text())
            record["executed"] = True
            manifest["solver_executed"] = True
            write_json(trial / "run_manifest.json", manifest)


def _simulate(
    c: dict,
    path: Path,
    level: str,
    reuse: bool = False,
    initial_fields: Path | None = None,
    resume: bool = False,
) -> dict:
    solver = c["cfd"]["solver"]
    dissipation = (
        "epsilon" if c["cfd"].get("turbulence_model", "kOmegaSST") == "realizableKE" else "omega"
    )
    existing = (path / ("log." + solver)).exists() or (path / "trials").exists()
    if existing:
        if reuse:
            return verify(c, path)
        if not resume:
            raise ValueError(
                f"Existing solver run: {path}. Use --reuse, --resume or a new --case-root."
            )
        original = json.loads((path / "run_manifest.json").read_text())
        check_configuration(c, original)
        if original.get("fan_equilibrium_matched"):
            return verify(c, path)
    version = os.environ.get("WM_PROJECT_VERSION", "")
    if version not in ("v1912", "1912"):
        raise RuntimeError(
            f"Tested OpenFOAM v1912 required, found {version!r}. "
            "Use scripts/linux-container.sh; see docs/setup.md."
        )
    path = path.resolve()
    if not existing:
        generate(c, path, level)
        for command in (
            ["blockMesh"],
            ["topoSet"],
            ["subsetMesh", "quadrant", "-patch", "symmetryCuts", "-overwrite"],
            ["checkMesh", "-allGeometry", "-allTopology"],
        ):
            run(command, path, path / ("log." + command[0]))
    mesh_log = (path / "log.checkMesh").read_text()
    if "Mesh OK." not in mesh_log or "Failed" in mesh_log:
        raise ValueError(f"Mesh quality failed before solver execution: {path / 'log.checkMesh'}")
    cond = c["conditions"]
    air = air_properties(cond["reference_ambient_c"], cond)
    pressure = operating_point(c).fan_pressure_pa
    pressure_guess_source = "analytical_operating_point"
    for sibling_level in ("medium", "coarse", "fine"):
        sibling = path.parent / sibling_level
        if sibling == path or not (sibling / "metrics.json").exists():
            continue
        try:
            hint = verify(c, sibling)
        except (ValueError, FileNotFoundError):
            continue
        pressure = hint["fan_pressure_pa"]
        pressure_guess_source = str(sibling.relative_to(path.parent))
        break
    if initial_fields is not None and pressure_guess_source == "analytical_operating_point":
        # A checkpoint boundary supplies only a starting guess, never accepted
        # performance. Every fresh pressure trial still passes all gates.
        checkpoint_p = (initial_fields / "p").read_text()
        boundary = re.search(r"\bfan\s*\{([^}]*)\}", checkpoint_p, re.S)
        if boundary and re.search(r"\btype\s+fixedValue\s*;", boundary.group(1)):
            value = re.search(r"\bvalue\s+uniform\s+([\deE.+-]+)\s*;", boundary.group(1))
            if value:
                hint = -float(value.group(1)) * air.rho
                if 0 < hint < c["fan_table"][0][1]:
                    pressure = hint
                    pressure_guess_source = "checkpoint_fan_pressure_boundary"
    previous = None
    history = []
    start_index = 0
    if existing and resume:
        trials = sorted((path / "trials").glob("[0-9][0-9]"))
        if not trials:
            raise ValueError("No pressure trial available to resume")
        start_index = int(trials[-1].name)
        history_file = path / "fan_matching_history.json"
        history = json.loads(history_file.read_text()) if history_file.exists() else []
        history = [row for row in history if row["trial"] < start_index]
        previous = trials[-2] if len(trials) > 1 else None
    max_trials = 6
    for index in range(start_index, max_trials):
        trial = path / "trials" / f"{index:02d}"
        resuming_trial = existing and resume and index == start_index
        if resuming_trial:
            manifest = json.loads((trial / "run_manifest.json").read_text())
            check_configuration(c, manifest)
            pressure = manifest["applied_fan_pressure_pa"]
        else:
            generate(c, trial, level)
            (trial / "constant/polyMesh").symlink_to(
                "../../../constant/polyMesh", target_is_directory=True
            )
            (trial / "log.checkMesh").symlink_to("../../log.checkMesh")
            if previous:
                times = sorted(
                    (
                        p
                        for p in previous.iterdir()
                        if p.is_dir() and p.name.isdigit() and p.name != "0"
                    ),
                    key=lambda p: int(p.name),
                )
                if not times:
                    raise ValueError("Missing converged fields for warm start")
                for field in ("U", "p", "k", dissipation, "nut"):
                    copy_internal_field(times[-1] / field, trial / "0" / field)
            elif initial_fields is not None:
                for field in ("U", "p", "k", dissipation, "nut"):
                    copy_internal_field(initial_fields / field, trial / "0" / field)
            restart = times[-1] if previous else initial_fields
            if restart is not None and (restart / "phi").exists():
                shutil.copy2(restart / "phi", trial / "0/phi")
            _patch_pressure(trial / "0/p", pressure, air.rho)
            manifest = metadata(c, "cfd_fixed_pressure_trial")
            manifest.update(
                {
                    "solver_version": version,
                    "fan_model": "pressure_matched_boundary",
                    "applied_fan_pressure_pa": pressure,
                    "trial_index": index,
                    "initial_pressure_guess_source": pressure_guess_source,
                    "initial_fields": str(previous.relative_to(path))
                    if previous
                    else str(initial_fields or "generated_0"),
                }
            )
            write_json(trial / "run_manifest.json", manifest)
        result = execute_trial(c, trial, manifest)
        q = result["flow_m3_s"]
        target = fan_pressure(q, c, air)
        error = pressure - target
        history.append(
            {
                "trial": index,
                "applied_pressure_pa": pressure,
                "flow_m3_s": q,
                "fan_curve_pressure_pa": target,
                "equilibrium_error_pa": error,
                "equilibrium_error_pct": abs(error) / max(target, 1e-12) * 100,
            }
        )
        write_json(path / "fan_matching_history.json", history)
        if history[-1]["equilibrium_error_pct"] <= c["cfd"]["fan_equilibrium_limit_pct"]:
            # Publish only the converged equilibrium trial to the case root.
            for item in trial.iterdir():
                if item.name == "constant" or item.is_symlink():
                    continue
                destination = path / item.name
                if item.is_dir():
                    shutil.copytree(item, destination, dirs_exist_ok=True)
                else:
                    shutil.copy2(item, destination)
            manifest.update(
                {
                    "result_kind": "cfd_executed_verified",
                    "selected_trial": index,
                    "fan_equilibrium_matched": True,
                }
            )
            write_json(path / "run_manifest.json", manifest)
            return verify(c, path)
        # Safeguarded secant in pressure. Initial derivative uses local fan
        # slope and inertial Q~sqrt(dp), so there is no unrelaxed fan feedback.
        if len(history) > 1:
            last = history[-2]
            denominator = pressure - last["applied_pressure_pa"]
            derivative = (
                (error - last["equilibrium_error_pa"]) / denominator
                if abs(denominator) > 1e-8
                else 1
            )
        else:
            table = np.asarray(c["fan_table"])
            j = min(max(int(np.searchsorted(table[:, 0], q)) - 1, 0), len(table) - 2)
            slope = (table[j + 1, 1] - table[j, 1]) / (table[j + 1, 0] - table[j, 0])
            derivative = 1 - slope * q / (2 * pressure)
        derivative = max(float(derivative), 1)
        step = float(np.clip(-error / derivative, -0.2 * pressure, 0.2 * pressure))
        pressure = float(np.clip(pressure + step, 1, c["fan_table"][0][1]))
        previous = trial
    raise ValueError(
        f"Fan equilibrium not achieved after {max_trials} independently converged CFD trials"
    )


def simulate(
    c: dict,
    path: Path,
    level: str,
    reuse: bool = False,
    initial_fields: Path | None = None,
    resume: bool = False,
) -> dict:
    """Own one case exclusively while executing or resuming its pressure solve."""
    if reuse:
        return verify(c, path)
    path.mkdir(parents=True, exist_ok=True)
    with (path / ".run.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise ValueError(f"Another solver runner already owns {path}") from error
        return _simulate(c, path, level, False, initial_fields, resume)
