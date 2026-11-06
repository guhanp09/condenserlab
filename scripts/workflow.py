"""Run real milestones; retain failures and finish independent feasible work.

No analytical values fill missing CFD results. An incomplete numerical study
produces a labelled report and a nonzero exit code rather than a false success.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FAILURES: list[str] = []


def cli(*args: str, required: bool = False) -> bool:
    print("condenserlab " + " ".join(args), flush=True)
    result = subprocess.run([sys.executable, "-m", "condenserlab", *args], cwd=ROOT)
    if result.returncode:
        FAILURES.append("condenserlab " + " ".join(args))
        if required:
            raise SystemExit(result.returncode)
    return result.returncode == 0


def script(name: str) -> bool:
    result = subprocess.run([sys.executable, str(ROOT / "scripts" / name)], cwd=ROOT)
    if result.returncode:
        FAILURES.append(name)
    return result.returncode == 0


def main() -> int:
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--analytical-only", action="store_true")
    mode.add_argument("--full", action="store_true")
    args = parser.parse_args()
    cli("check-env", required=True)
    cli("verify", required=True)
    cli("compare", "--all", "--source", "analytical", required=True)
    cli("sensitivity", required=True)
    if args.analytical_only:
        cli("report", "--source", "analytical", required=True)
        return 0
    if cli("cad", "--all"):
        script("verify_cad.py")
    cli("rig-cad")
    script("verify_porous.py")
    names = ("baseline", "rounded", "tapered", "combined")
    outcomes: dict[str, dict[str, bool]] = {}
    level = "coarse"
    # Develop all four on the same nominal coarse mesh. Refine only the
    # baseline and selected candidate, as required by the bounded study.
    for name in names:
        outcomes[name] = {level: cli("simulate", "--design", name, "--level", level, "--resume")}
    common_level_verified = all(outcomes[n][level] for n in names)
    if common_level_verified:
        cli("compare", "--all", "--source", "cfd", "--level", level, required=True)
        decision = json.loads((ROOT / "reports/results/cfd/decision.json").read_text())
        candidate = decision["provisional_candidate"]
    else:
        # A refinement comparison of the available non-baseline candidate is
        # diagnostic; it is never described as the best of four designs.
        available = [n for n in names if n != "baseline" and any(outcomes[n].values())]
        candidate = available[0] if available else "tapered"
    for name in dict.fromkeys(("baseline", candidate)):
        for mesh in ("coarse", "medium", "fine"):
            cli("simulate", "--design", name, "--level", mesh, "--resume")
        cli("verify", "--design", name, "--mesh-study")
    if common_level_verified:
        cli("sensitivity", "--source", "cfd", "--level", level)
        cli("report", "--source", "cfd", "--level", level, required=True)
    else:
        cli("report", "--source", "analytical", required=True)
    script("audit_results.py")
    from condenserlab.provenance import write_json

    write_json(
        ROOT / "reports/workflow_status.json",
        {
            "outcome": "all_requested_checks_passed"
            if not FAILURES
            else "completed_with_unresolved_verification",
            "failed_commands": FAILURES,
            "common_four_design_cfd_level": level if common_level_verified else None,
            "analytical_results_are_not_substituted_for_cfd": True,
            "physical_testing_performed": False,
        },
    )
    if FAILURES:
        print(
            "Some numerical/dependency checks failed. See reports/workflow_status.json; "
            "unverified results were excluded.",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
