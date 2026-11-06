# Numerical study record

## Retained configuration

Four CAD assemblies share a 420 mm square core, a 300 mm fan, and a common mounting interface. The CFD study uses OpenFOAM v1912, SST RANS, gross-area Darcy–Forchheimer resistance with transverse coefficients 20 times axial, a structured O-grid, and quarter symmetry. Independently converged fixed-pressure trials are matched to the assumed fan curve.

The [execution audit](../reports/execution_status.json) identifies every retained case and its acceptance status. Three cases passed all checks: baseline/coarse and tapered/coarse/medium. The rounded and combined cases and the remaining refinement levels did not establish accepted operating points. Those outputs are excluded from performance rankings.

## Model and mesh iterations

- A full 90° circular entry blend produced unacceptable mesh quality. The retained rounded variants use a 45° R12 mm blend represented by four chords; CAD and CFD share the same contour.
- Axial grading, porous-core resolution, and local circumferential refinement improved mesh quality. `checkMesh` failures remain rejection criteria.
- Pressure-gradient limiting produced an incorrect porous pressure balance in an early diagnostic. The retained pressure gradient is unlimited, with velocity limiting applied separately.
- Dynamic fan-pressure feedback and tensor-implicit porous treatments showed oscillation or residual floors. Fixed-pressure trials with an outer fan-matching solve provided the retained operating points.
- The iteration budget increased from 2000 to 6000 without relaxing the acceptance thresholds. Stable integrated flow alone did not qualify a run.

These choices are numerical development decisions, not evidence of a measured geometry benefit.

## Verification checks

Acceptance requires mesh quality, final first-solve residuals, local velocity-field stability, conservation, fan matching, sampled core flux, valid field timing, and physically consistent pressures. The [pressure-law benchmark](../validation/analytical/porous_verification.json) gives 95.94 Pa versus 96 Pa analytical. Native CAD reopen/edit checks confirm valid editable assemblies and 2 mm nominal radial rotor clearance.

Refinement reports retain verified adjacent-level differences and missing-level reasons. The tapered coarse-to-medium differences are approximately 0.098% in airflow and 0.414% in core pressure loss, but its fine run is unverified. Three-level mesh independence and a four-design CFD optimum are therefore unresolved.

## Data integrity

Convergence CSV inlet and outlet columns both use full-assembly flow units. The acceptance balance already used that convention. Saved velocity fields and flux histories must reach the final solver iteration. Interrupted continuations and incomplete logs fail verification. Restart histories are combined using their recorded iteration indices.

Thermal integration corrects the accepted sub-1% core-plane flux reconstruction error with a reported global factor; raw sampled velocities are also retained. Sensitivity fan power uses the same scaled profile flow as its thermal calculation. Synthetic measurement fixtures are isolated from engineering performance data.

The release contains the canonical study. Additional exploratory solver/geometry trials and local development journals are outside the published dataset. Hardware was designed but not built or tested.
