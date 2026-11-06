# CondenserLab

[![CI](https://github.com/guhanp09/condenserlab/actions/workflows/ci.yml/badge.svg)](https://github.com/guhanp09/condenserlab/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

**Parametric condenser CAD, airflow simulation, and thermal analysis for high ambient temperatures.**

CondenserLab connects FreeCAD assemblies, OpenFOAM airflow fields, and a segmented effectiveness–NTU model. It studies how fan operating point, shroud geometry, core resistance, and airflow distribution affect heat rejection at **35, 43, and 50°C**.

![Four parametric condenser assemblies](reports/figures/four_designs.png)

## Engineering scope

The assembly uses a **424 × 424 × 400 mm enclosure**, a **420 mm square porous core**, and a **300 mm puller fan**. Four shroud configurations share the same fan curve, core, clearance, and mounting interface.

| Configuration | CAD | Retained CFD verification |
|---|---|---|
| A — Straight | Editable assembly, STEP, STL, drawing | Coarse mesh accepted |
| B — Rounded entry | Editable assembly, STEP, STL, drawing | Convergence incomplete |
| C — Converging entry | Editable assembly, STEP, STL, drawing | Coarse and medium meshes accepted |
| D — Rounded converging entry | Editable assembly, STEP, STL, drawing | Convergence incomplete |

**Published evidence:** four checked CAD assemblies, three accepted CFD cases across two designs, a pressure-law benchmark with **0.062% relative error**, and **64 automated tests**. The full four-design CFD ranking and three-level mesh independence remain open. Fan/core inputs are declared assumptions; hardware testing remains future work.

## Results

The two accepted coarse cases use the same fan/core assumptions and numerical acceptance criteria:

| Quantity at 43°C reference air | Straight | Converging |
|---|---:|---:|
| Airflow | 0.2353 m³/s | 0.2410 m³/s |
| Core pressure loss | 47.23 Pa | 49.18 Pa |
| Heat rejection, hot side fixed at 60°C | 2.682 kW | 2.734 kW |
| Estimated fan electrical input, η = 0.35 | 40.75 W | 38.84 W |

These are model predictions. The partial comparison does not establish a four-design optimum, measured energy savings, or commercial AC efficiency. The unmeasured UA law and design-specific fan efficiency limit the performance conclusions.

![Verified CFD velocity fields](reports/figures/verified_cfd_velocity.png)

Read the [engineering report](reports/engineering_report.md), [verified CFD results](reports/verified_cfd_summary.md), and [limitations](reports/limitations.md) for the full interpretation.

## Methods

- **Mechanical design:** editable FreeCAD solids, common mounting interfaces, STEP and metre-unit STL exports, dimensional drawings, interference and clearance checks.
- **Airflow:** OpenFOAM v1912 steady SST RANS, body-fitted O-grid, Darcy–Forchheimer core resistance, and pressure trials matched to a shared fan curve.
- **Thermal coupling:** area-conservative integration of core-face velocity, local mass-flux UA scaling, and parallel ε–NTU patches; finite-capacity crossflow model for the water-to-air rig.
- **Verification:** mesh checks, first-solve residuals, local field stability, mass balance, fan equilibrium, sampled-flux consistency, analytical pressure benchmark, and unit tests.
- **Prototype design:** low-voltage water-loop fixture, rig CAD, sensor layout, acquisition schema, uncertainty propagation, assembly guide, and BOM.

Quarter symmetry and a ducted upstream extension are imposed. Fan blades, external crosswind, outdoor hot-air recirculation, and air-heating feedback into CFD are outside the model. See the [equations](docs/physics.md) and [assumption register](docs/assumptions.md).

## Quick start

Python 3.11 or later:

```bash
git clone https://github.com/guhanp09/condenserlab.git
cd condenserlab
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
pytest -q
ruff check src tests scripts
python scripts/workflow.py --analytical-only
```

Analytical mode runs without FreeCAD or OpenFOAM. It regenerates the analytical comparison, sensitivity study, and report. The four lumped-model candidates tie because no geometry-dependent loss benefit is assigned without spatial evidence. Reports use locally available data; download the reference cases first to retain the CFD supplement when regenerating reports.

### Inspect the retained CFD data

Full case inputs, meshes, logs, restart fields, and sampled results are distributed as a versioned [release asset](https://github.com/guhanp09/condenserlab/releases/tag/v0.1.0) to keep the source checkout small:

```bash
curl -fLO https://github.com/guhanp09/condenserlab/releases/download/v0.1.0/condenserlab-cfd-v0.1.0.tar.gz
shasum -a 256 -c cfd/reference_data.sha256
tar -xzf condenserlab-cfd-v0.1.0.tar.gz
condenserlab verify --cfd --design baseline --level coarse
condenserlab verify --cfd --design tapered --level coarse
condenserlab verify --cfd --design tapered --level medium
```

Verification reads the retained outputs; it does not rerun the flow solver. Open a case's `case.foam` in ParaView. See [reproducibility notes](docs/reproducibility.md) for data provenance and fresh simulations.

### CAD and CFD environment

The supplied Debian container includes FreeCAD 0.20.2 and OpenFOAM v1912 and has been exercised on Apple Silicon:

```bash
docker build -t condenserlab:bookworm .
scripts/linux-container.sh python3 -m condenserlab cad --all
scripts/linux-container.sh python3 scripts/verify_porous.py
```

The extended `scripts/workflow.py --full` attempts the four-design CFD comparison and refinement studies. It returns nonzero if required numerical checks fail. See [setup](docs/setup.md) for Linux/macOS instructions and resource requirements.

## Repository guide

| Path | Contents |
|---|---|
| [`configs/`](configs/) | SI dimensions, variants, fan curve, resistance, UA, operating conditions |
| [`src/condenserlab/`](src/condenserlab/) | CAD, CFD, thermal, comparison, and experimental-processing modules |
| [`cad/exports/`](cad/exports/) | Four native assemblies, STEP/STL files, and drawings |
| [`reports/`](reports/) | Technical report, figures, comparison data, BOM, assembly notes |
| [`validation/`](validation/) | Pressure-law and CAD checks, refinement status, synthetic-data checks |
| [`experiments/`](experiments/) | Rig CAD, sensor layout, protocol, and measurement schema |
| [`tests/`](tests/) | Physics, geometry, result-integrity, and uncertainty tests |
| [`docs/`](docs/) | Assumptions, equations, reproduction, and numerical-study notes |

## Next steps

Complete the missing CFD convergence/refinement cases, characterize the actual fan and core, measure design-specific fan power, and test the interchangeable-shroud rig. Any performance recommendation must be revisited with those inputs.

## License

[MIT](LICENSE). FreeCAD, OpenFOAM, and Python dependencies retain their respective licenses. Solver source and proprietary manufacturer data are not bundled.
