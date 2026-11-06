"""Inspect actual outputs and write an honest machine-readable execution status."""

from __future__ import annotations

import json

from condenserlab.cfd.postprocess import verify
from condenserlab.config import ROOT, design_names, load_design
from condenserlab.provenance import write_json

status = {
    "physical_testing_performed": False,
    "experimental_data_available": False,
    "synthetic_fixtures_are_measurements": False,
    "cad": {},
    "cfd": {},
    "mesh_studies": {},
}
for name in design_names():
    c = load_design(name)
    checks = ROOT / "cad/exports" / name / "geometry_checks.json"
    status["cad"][name] = "exported_and_checked" if checks.exists() else "not_executed"
    status["cfd"][name] = {}
    for level in c["cfd"]["levels"]:
        try:
            metrics = verify(c, ROOT / "cfd/cases" / name / level)
            status["cfd"][name][level] = {
                "status": "executed_verified",
                "flow_m3_s": metrics["flow_m3_s"],
                "fan_equilibrium_error_pct": metrics["fan_equilibrium_error_pct"],
            }
        except (ValueError, FileNotFoundError) as exc:
            case = ROOT / "cfd/cases" / name / level
            trials = sorted((case / "trials").glob("*")) if (case / "trials").exists() else []
            reason = str(exc)
            if trials:
                try:
                    trial_metrics = verify(c, trials[-1], require_fan_equilibrium=False)
                    reason = (
                        "Pressure trial converged but no accepted fan operating point: "
                        f"mismatch {trial_metrics['fan_equilibrium_error_pct']:.3g}%"
                    )
                except (ValueError, FileNotFoundError) as trial_error:
                    reason = str(trial_error)
            if not trials and not (case / ("log." + c["cfd"]["solver"])).exists():
                reason = "Prepared only; no assembly solver executed for this level"
            status["cfd"][name][level] = {
                "status": "not_verified" if trials else "not_executed",
                "reason": reason,
                "pressure_trials_attempted": len(trials),
            }
    mesh = ROOT / "validation/mesh_independence" / f"{name}.json"
    if mesh.exists():
        status["mesh_studies"][name] = json.loads(mesh.read_text())["passed"]
benchmark = ROOT / "validation/analytical/porous_verification.json"
status["porous_pressure_benchmark"] = (
    json.loads(benchmark.read_text()) if benchmark.exists() else None
)
write_json(ROOT / "reports/execution_status.json", status)
print(json.dumps(status, indent=2))
