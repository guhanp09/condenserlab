"""Command-line workflows for CAD, airflow, thermal analysis, and verification."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

import pandas as pd

from condenserlab.config import ROOT, design_names, load_design
from condenserlab.provenance import environment, write_json


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="condenserlab")
    p.add_argument("--root", type=Path, default=ROOT, help="Project root containing configs/")
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("check-env")
    for name in ("cad", "prepare-cfd", "simulate", "evaluate", "sensitivity"):
        cmd = sub.add_parser(name)
        cmd.add_argument("--design", default="baseline")
        if name in ("cad", "prepare-cfd"):
            cmd.add_argument("--all", action="store_true")
        if name in ("prepare-cfd", "simulate", "evaluate", "sensitivity"):
            cmd.add_argument("--level", choices=["coarse", "medium", "fine"], default="medium")
        if name in ("evaluate", "sensitivity"):
            cmd.add_argument("--source", choices=["analytical", "cfd"], default="analytical")
        if name == "simulate":
            existing = cmd.add_mutually_exclusive_group()
            existing.add_argument("--reuse", action="store_true", help="Re-verify without solving")
            existing.add_argument(
                "--resume", action="store_true", help="Continue a compatible pressure trial"
            )
            cmd.add_argument("--case-root", type=Path)
            cmd.add_argument("--initial-fields", type=Path)
    comp = sub.add_parser("compare")
    comp.add_argument("--all", action="store_true", help="All four principal candidates (default)")
    comp.add_argument("--source", choices=["analytical", "cfd"], default="analytical")
    comp.add_argument("--level", choices=["coarse", "medium", "fine"], default="medium")
    sub.add_parser("rig-cad")
    proto = sub.add_parser("prototype")
    proto.add_argument("--ua-w-k", type=float, required=True)
    proto.add_argument("--airflow-m3-s", type=float, required=True)
    proto.add_argument("--water-flow-kg-s", type=float, required=True)
    proto.add_argument("--water-in-c", type=float, default=50)
    proto.add_argument("--ambient-c", type=float, default=35)
    verification = sub.add_parser("verify")
    verification.add_argument("--cfd", action="store_true")
    verification.add_argument("--design", default="baseline")
    verification.add_argument("--mesh-study", action="store_true")
    verification.add_argument("--level", default="medium", choices=["coarse", "medium", "fine"])
    exp = sub.add_parser("experiment")
    exp.add_argument("csv", type=Path)
    exp.add_argument("--output", type=Path, required=True)
    exp.add_argument("--allow-synthetic", action="store_true")
    report = sub.add_parser("report")
    report.add_argument("--source", choices=["analytical", "cfd"], default="analytical")
    report.add_argument("--level", choices=["coarse", "medium", "fine"], default="medium")
    a = p.parse_args(argv)
    root = a.root.resolve()
    try:
        if a.command == "check-env":
            result = environment()
            print(json.dumps(result, indent=2))
            write_json(root / "reports" / ("environment_" + sys.platform + ".json"), result)
        elif a.command == "cad":
            from condenserlab.cad.assembly import generate
            from condenserlab.cad.drawings import drawing

            for name in design_names(root) if a.all else [a.design]:
                c = load_design(name, root)
                result = generate(c, root / "cad/exports" / name)
                drawing(c, root / "cad/exports" / name / "drawing.svg")
                print(
                    f"{name}: {len(result['components'])} valid CAD components; "
                    "STEP and SI STL exported"
                )
        elif a.command == "rig-cad":
            from condenserlab.cad.drawings import drawing
            from condenserlab.cad.rig import generate_rig

            result = generate_rig(root)
            drawing(result["configuration"], root / "experiments/test_rig/cad/drawing.svg")
            print("Rig solids checked and exported; physical hardware has not been tested")
        elif a.command == "prototype":
            from condenserlab.thermal.heat_exchanger import crossflow_unmixed
            from condenserlab.thermal.models import air_properties

            cond = load_design("baseline", root)["conditions"]
            air = air_properties(a.ambient_c, cond)
            result = crossflow_unmixed(
                a.ua_w_k,
                a.water_flow_kg_s * cond["water_cp_j_kg_k"],
                a.airflow_m3_s * air.rho * air.cp,
                a.water_in_c,
                a.ambient_c,
            )
            record = {
                "source": "analytical finite-capacity crossflow example; assumed inputs",
                "inputs": vars(a) | {"root": str(root)},
                "result": result,
                "physical_testing_performed": False,
            }
            write_json(root / "reports/results/prototype_prediction_example.json", record)
            print(json.dumps(result, indent=2))
        elif a.command == "prepare-cfd":
            from condenserlab.cfd.case import generate

            for name in design_names(root) if a.all else [a.design]:
                generate(load_design(name, root), root / "cfd/cases" / name / a.level, a.level)
                print(
                    f"{name}/{a.level}: dictionaries prepared; solver not executed by this command"
                )
        elif a.command == "simulate":
            from condenserlab.cfd.runner import simulate

            case_root = a.case_root or root / "cfd/cases"
            result = simulate(
                load_design(a.design, root),
                case_root / a.design / a.level,
                a.level,
                a.reuse,
                a.initial_fields,
                resume=a.resume,
            )
            print(json.dumps(result, indent=2))
        elif a.command in ("evaluate", "sensitivity"):
            from condenserlab.optimization.comparison import evaluate_design, sensitivity

            cfg = load_design(a.design, root)
            if a.command == "evaluate":
                r = evaluate_design(cfg, root, a.source, a.level)
                print(json.dumps({"airflow": r["airflow"], "thermal": r["thermal"]}, indent=2))
            else:
                print(sensitivity(cfg, root, a.source, a.level).to_string(index=False))
        elif a.command == "compare":
            from condenserlab.optimization.comparison import compare

            print(json.dumps(compare(root, a.source, a.level), indent=2))
        elif a.command == "verify":
            if a.mesh_study:
                from condenserlab.optimization.comparison import mesh_study

                result = mesh_study(root, a.design)
                print(json.dumps(result, indent=2))
                return 0 if result["passed"] else 1
            if a.cfd:
                from condenserlab.cfd.postprocess import verify

                print(
                    json.dumps(
                        verify(
                            load_design(a.design, root), root / "cfd/cases" / a.design / a.level
                        ),
                        indent=2,
                    )
                )
            else:
                return subprocess.run(
                    [sys.executable, "-m", "pytest", "-q", str(root / "tests")], cwd=root
                ).returncode
        elif a.command == "experiment":
            from condenserlab.validation.experiment import analyze, error_summary

            result = analyze(
                pd.read_csv(a.csv), load_design("baseline", root)["conditions"], a.allow_synthetic
            )
            a.output.parent.mkdir(parents=True, exist_ok=True)
            result.to_csv(a.output, index=False)
            write_json(a.output.with_suffix(".summary.json"), error_summary(result))
            print(f"Wrote {a.output}; data kind: {result.data_kind.iloc[0]}")
        elif a.command == "report":
            from condenserlab.reporting import report

            report(root, a.source, a.level)
            print(root / "reports/engineering_report.md")
    except (ValueError, RuntimeError, FileNotFoundError, KeyError) as exc:
        print(f"condenserlab: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
