# Verified CFD results

This supplement uses only fan-equilibrium cases that pass the unchanged mesh, first-solve residual, saved-field stability, mass-balance and core-flux gates. All rows use the **coarse** nominal mesh level, SST RANS, 43°C reference properties and imposed quarter symmetry. Thermal predictions use the documented UA assumptions; fan electrical power assumes efficiency 0.35. No result here is measured hardware performance.

| design | airflow_m3_s | core_pressure_pa | uniformity_gamma |
|---|---|---|---|
| baseline | 0.235 | 47.2 | 0.999 |
| tapered | 0.241 | 49.2 | 0.999 |

| design | heat_at_43c_w | required_hot_2500w_c | estimated_fan_electric_w |
|---|---|---|---|
| baseline | 2.68e+03 | 58.8 | 40.7 |
| tapered | 2.73e+03 | 58.5 | 38.8 |

Numerical conservation and fan matching (all errors in percent):

| design | mass_error_pct | fan_match_error_pct |
|---|---|---|
| baseline | 5.1e-09 | 0.0105 |
| tapered | 4.98e-09 | 0.0982 |

The CSV [comparison](results/verified_cfd_comparison.csv) retains full precision and relative changes. Thermal values at all three ambients are in [thermal results](results/verified_cfd_thermal.csv).

Accepted designs: baseline, tapered. Excluded designs: rounded, combined. **A verified four-design CFD ranking is not established.** Unaccepted designs are not assigned a synthetic score or substituted analytical CFD result. A partial comparison cannot identify the best of four configurations.

![Actual convergence histories](figures/verified_cfd_convergence.png)

![Actual velocity fields](figures/verified_cfd_velocity.png)

![Actual pressure fields](figures/verified_cfd_pressure.png)

![Actual core-face velocity](figures/verified_cfd_face_velocity.png)

![Coupled thermal model](figures/verified_cfd_thermal.png)

The scalar fields above are reflected from the computed quadrant; asymmetric modes and outdoor recirculation have not been resolved. Raw VTK values are unmodified. Thermal velocities receive the separately reported sub-1% mass-flux integration correction. The original configuration, solver logs, selected pressure trial and every pressure-matching step remain under `cfd/cases/<design>/coarse/`.

See [execution status](execution_status.json) for all levels, including rejected attempts. Failed or missing refinement levels prevent a mesh-independent improvement claim. The provisional practical recommendation is to keep the straight baseline as the control and test promising configurations with the interchangeable rig. Real fan power, core UA/resistance and the missing numerical verification must be established before claiming an optimized manufactured design. Physical testing was not performed.
