"""Machine-readable provenance; external programs always run without a shell."""

from __future__ import annotations

import hashlib
import importlib.metadata
import importlib.util
import json
import os
import platform
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from condenserlab.config import digest


def write_json(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n")


def environment() -> dict:
    ram = None
    if platform.system() == "Darwin":
        ram = int(subprocess.check_output(["sysctl", "-n", "hw.memsize"], text=True))
    elif hasattr(os, "sysconf"):
        ram = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    versions = {}
    for package in ("numpy", "scipy", "pandas", "matplotlib", "PyYAML", "pytest", "ruff"):
        try:
            versions[package] = importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError:
            versions[package] = None
    freecad_spec = importlib.util.find_spec("FreeCAD")
    return {
        "python_packages": versions,
        "freecad_python_module": freecad_spec.origin if freecad_spec else None,
        "platform": platform.platform(),
        "architecture": platform.machine(),
        "python": sys.version,
        "cpus": os.cpu_count(),
        "ram_bytes": ram,
        "disk_free_bytes": shutil.disk_usage(Path.cwd()).free,
        "executables": {
            p: shutil.which(p)
            for p in ("simpleFoam", "blockMesh", "checkMesh", "docker", "FreeCADCmd")
        },
        "foam_version": os.environ.get("WM_PROJECT_VERSION"),
        "utc": datetime.now(timezone.utc).isoformat(),
    }


def source_digest() -> str:
    hasher = hashlib.sha256()
    folder = Path(__file__).parent
    for file in sorted(folder.rglob("*.py")):
        hasher.update(str(file.relative_to(folder)).encode())
        hasher.update(file.read_bytes())
    return hasher.hexdigest()


def metadata(cfg: dict, kind: str) -> dict:
    return {
        "result_kind": kind,
        "source_tree_sha256": source_digest(),
        "config_sha256": digest(cfg),
        "configuration": cfg,
        "environment": environment(),
        "physical_testing_performed": False,
    }


def run(command: list[str], cwd: Path, log: Path) -> None:
    if not shutil.which(command[0]):
        raise RuntimeError(
            f"Missing {command[0]}. See docs/setup.md; use scripts/linux-container.sh."
        )
    with log.open("w") as stream:
        process = subprocess.run(
            command,
            cwd=cwd,
            stdout=stream,
            stderr=subprocess.STDOUT,
            env={**os.environ, "PWD": str(cwd.resolve())},
        )
    if process.returncode:
        tail = "\n".join(log.read_text(errors="replace").splitlines()[-25:])
        raise RuntimeError(f"{' '.join(command)} failed ({process.returncode}); {log}\n{tail}")
