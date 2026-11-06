# Reproducibility

## Source and environment

The Python package, SI configurations, native CAD, drawings, selected results, and tests are versioned in this repository. Python tests and numerical post-processing run independently of FreeCAD/OpenFOAM. CAD and new flow simulations use the supplied Linux container.

The retained study uses OpenCFD OpenFOAM v1912, steady SST RANS, native explicit porous resistance, quarter symmetry, and pressure-matched fan trials. Configurations, mesh plans, actual solver dictionaries, convergence histories, and run manifests accompany the data. The source/configuration hashes in historical manifests identify the executing development snapshots; saved dictionaries are the inputs for replaying those particular runs.

## CFD reference archive

The [v0.1.0 release](https://github.com/guhanp09/condenserlab/releases/tag/v0.1.0) includes `condenserlab-cfd-v0.1.0.tar.gz`. Its SHA-256 checksum is versioned in [`cfd/reference_data.sha256`](../cfd/reference_data.sha256).

The archive contains the canonical `cfd/cases/` tree, including three accepted cases and the retained unsuccessful attempts. Complete scalar histories, logs, inputs, meshes, warm-start fields, and the final sampled/volume fields are retained. Redundant intermediate plane exports were removed. Machine-specific home-directory paths were normalized to portable paths for publication; numerical arrays were not changed.

Some manifests reference development checkpoints that are not bundled. The actual copied initial fields are retained in each trial’s `0/` directory and provide its replay starting condition.

Extract the archive into a fresh checkout, then run the three `verify --cfd` commands in the README. These checks reproduce the acceptance calculations from saved outputs without executing OpenFOAM. The optional reference-data CI job performs those same checks against the release asset.

## New calculations

Use a separate case root for fresh runs:

```bash
scripts/linux-container.sh python3 -m condenserlab simulate \
  --design baseline --level coarse --case-root /work/cfd/reruns
```

Existing accepted runs can be re-verified with `--reuse`. `--resume` continues a compatible unfinished case and retains continuation logs and dictionary snapshots. Keep a copy of the published reference cases before carrying out new numerical experiments.

The case generator now includes solver-continuation and alternative numerical controls developed after the retained runs. Fresh solver iteration counts need not match historical logs. Compare the physical inputs, numerical dictionaries, acceptance metrics, and limitations when evaluating reproducibility.

## Evidence levels

CAD validity and software tests are verification. The porous-duct result checks an implemented pressure law. The CFD fields are model predictions based on assumed core/fan inputs. Synthetic measurements test the processing pipeline. Physical validation requires independently calibrated hardware measurements.
