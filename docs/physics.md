# Governing equations and scope

All calculations use SI. x points from the core toward the discharge fan; positive U is forward flow. Qv is volumetric flow [m³/s]; Qh is heat [W]. Velocity is based on gross core area, not the minimum fin passage area.

## Airflow and pressure

- `rho = p_abs / (R*(T_C+273.15))`, `nu=mu/rho`.
- Sutherland: `mu = mu0*(T/T0)^1.5*(T0+S)/(T+S)`.
- `m_air = rho*Qv`, `U=Qv/A`, `Re=rho*U*L/mu`, `p_dynamic=rho*U²/2`.
- Intrinsic porous loss: `dp = L*(mu*d*U + rho*f*U*|U|/2)`.
- At reference density/viscosity: `a=mu_ref*d*L`; `b=rho_ref*f*L/2`.
- Dimensions: d [m⁻²], f [m⁻¹], a [Pa s/m], b [Pa s²/m²]. No extra porosity multiplier is applied; this is a superficial-velocity homogenization.
- Analytical system: `dp_system=dp_core + (K_entry+K_exit)*rho*(Qv/A_fan_bore)²/2`.
- The fan curve is linearly interpolated; pressure scales with density at fixed speed. Brent's method solves the unique intersection on the tabulated forward-flow range. Negative/extrapolated fan flow fails.
- `P_hydraulic=Qv*dp_fan`; `P_electric_est=P_hydraulic/eta_combined`. Neither is measured motor power. The assumed curve represents available pressure rise at the fan section; downstream kinetic energy is discharged without recovery. The CFD fan is an outlet pressure boundary with no blades or hub.

OpenFOAM `p` is **kinematic pressure [m²/s²]**. The applied fan suction pressure is physical Pa divided by reference density; sampled p is multiplied by density exactly once. A kinematic copy of the fan table is retained for audit, but the final solver uses fixed-pressure trials rather than dynamic `fanPressure` feedback. Each trial is converged, then a safeguarded outer secant update matches applied pressure to the physical fan curve at the computed **full-assembly** flow. The final pressure mismatch must be ≤0.5%; all pressure trials and their real outputs are retained. No fixed volumetric flow is imposed.

The model uses the documented [Darcy–Forchheimer law](https://api.openfoam.com/2406/classFoam_1_1porosityModels_1_1DarcyForchheimer.html) and the dedicated [porousSimpleFoam solver](https://www.openfoam.com/documentation/user-guide/a-reference/a.1-standard-solvers). `nUCorrectors=0` selects its native explicit porosity treatment in `constant/porosityProperties`. `fvOptions` is empty, so resistance is never counted twice. The model uses molecular kinematic viscosity internally in the incompressible formulation. Intrinsic d/f are not separately divided by density. Transverse coefficients are assumed 20 times axial coefficients. First-order upwind convection, independent linear pressure gradients and strict first-solve residual checks are used. The successful native treatment was selected after rejecting tensor-implicit and dynamically coupled fan trials.

Only the y≥0,z≥0 quadrant is solved. Boundary flow is multiplied by four before evaluating the full fan curve. Core polygon areas are multiplied by four for heat integration; velocity/uniformity and area-weighted pressure averages are unchanged. `core_face.csv` contains representative quadrant locations with full-assembly representative areas. Field plots reflect these calculated scalar fields across the two symmetry planes and explicitly state that symmetry was imposed. This is not evidence of a resolved asymmetric external flow.

Pressure taps are at x=0 and x=0.120 m, one core thickness outside the porous region. The pressure difference includes the thin adjacent developing-flow regions. This avoids reconstructing pressure directly at a discontinuous resistance interface. Core face velocities are sampled just upstream of the core mid-plane, where the volume flow is checked against the outlet. Velocity at the first porous-interface cell is susceptible to the collocated pressure/velocity reconstruction and is not used as a thermal inlet reading.

Tensor-implicit native porosity (`nUCorrectors>0`) was investigated and rejected. The canonical retained study uses the native explicit formulation described above. Alternative source treatments are available in the generator; the published reference cases use native explicit porosity.

## Isothermal-hot-side heat exchanger

For each parallel patch i:

`C_i = rho*cp*U_i*A_i`

`UA_i = UA_ref*(A_i/A_total)*(rho*U_i / (rho_ref*Qv_ref/A_total))^n`

`epsilon_i = 1-exp(-UA_i/C_i)`

`G = sum(C_i*epsilon_i)`

`Qh = G*(T_hot - T_ambient)`

`T_hot_required = T_ambient + Qh_required/G`

The stagnant-flow limit of `C_i*epsilon_i` is zero. Code evaluates the exponential with `expm1` to preserve small-NTU accuracy. Energy cannot exceed `sum(C_i)*(T_hot-T_ambient)`; G cannot exceed summed UA. Splitting a uniform patch does not alter heat transfer. Nonuniform flow changes UA and effectiveness locally; it is not corrected with an arbitrary uniformity multiplier. This relationship is assumed for the same core, with fixed hot temperature and negligible hot-side capacity restriction. It does not resolve refrigerant mass flow, saturation pressure, compressor power, frost, fouling or pressure-dependent cycle behavior.

The thermal post-processing holds CFD volumetric flow fixed across ambient temperatures and changes density/local mass-flux UA. A separate analytical operating-point calculation supports temperature-dependent mu/rho if required. The omission of viscosity-induced flow change in the fixed-Q comparison is included in limitations.

## Finite-capacity prototype

The prototype has finite water and air capacity rates. `C_hot=m_water*cp_water`, `C_cold=m_air*cp_air`, `C_min=min(C_hot,C_cold)`, `Cr=C_min/C_max`, `NTU=UA/C_min`.

For a single-pass crossflow approximation with both fluids unmixed:

`epsilon=1-exp((NTU^0.22/Cr)*(exp(-Cr*NTU^0.78)-1))`.

This is an approximate geometry-dependent relation, not a vendor radiator rating. The [MathWorks epsilon–NTU documentation](https://uk.mathworks.com/help/hydro/ref/entuheattransfer.html) lists the same both-unmixed crossflow form; the [F-Chart worked example](https://www.fchart.com/assets/downloads/eesysolns/eesysol26.pdf) demonstrates the finite-capacity and outlet-energy method. Real multi-pass/mixed radiator topology and fitted UA must be established before validation. A counterflow reference mode is also implemented:

`epsilon=(1-exp(-NTU*(1-Cr)))/(1-Cr*exp(-NTU*(1-Cr)))`; the Cr=1 limit is `NTU/(1+NTU)`.

Then `Qh=epsilon*C_min*(T_hot,in-T_cold,in)`, `T_hot,out=T_hot,in-Qh/C_hot`, `T_cold,out=T_cold,in+Qh/C_cold`. Both outlet energy balances are independently tested. A water-to-air radiator must not be predicted automatically with the isothermal condenser formula.

## CFD distributions and numerical checks

A polygon is integrated by triangulation from its first vertex. Area-weighted velocities yield core flux; raw point interpolation is refused. `gamma=1-sum(A_i*|U_i-Umean|)/(2*A_total*Umean)` and `CV=sqrt(sum(A_i*(U_i-Umean)^2)/A_total)/Umean`. Gamma is one for uniform forward flow; it may be negative in severe reverse flow, which is not clipped. Reverse flux fraction is `sum(A_i*max(-U_i,0))/sum(A_i*|U_i|)`. Stagnation is the area fraction below 10% mean forward velocity. These are internal flow indicators; none measures outdoor hot-air re-ingestion.

The inlet/outlet imbalance uses mean absolute boundary flow as denominator. CFD is accepted only when solver residuals, flow stability, conservation, sampled-plane flux, mesh quality and physical checks all pass. Mesh differences are adjacent relative changes with the finer level as denominator. Neither a mesh-screening pass nor solver convergence is experimental validation.

## Numerical budget and provenance

The maximum solver-iteration cap may be raised without changing an already converged physical solution. Re-verification permits a difference only in `cfd.max_iterations`; all other configuration entries must match. Metrics retain both the original run configuration hash and the current evaluation hash. Residual, field-change, balance, equilibrium and mesh gates are never relaxed. `--initial-fields` can warm-start a fresh case from saved fields; the complete copied initial fields and their provenance remain in that trial.

For thermal coupling only, sampled cell velocities are multiplied by the single reported factor `outlet_flux / integrated_sampled_core_flux` after the raw core-flux mismatch has passed the unchanged 1% gate. This corrects cutting-plane/collocated interpolation error while preserving the measured relative profile and uniformity. Both raw and normalized velocities are retained in `core_face.csv`; total thermal capacity then equals the conserved air mass flow times cp. This is an explicit integration correction, not a fabricated CFD field. Raw VTK visualizations are unmodified.

## Sensitivity power consistency

The CFD sensitivity study scales the verified velocity profile by the perturbed/reference analytical volume-flow ratio. It is a fixed-profile analytical surrogate, not repeated CFD. Thermal capacity and fan input use the same integrated scaled flow. Fan hydraulic power is that flow multiplied by the perturbed assumed fan-curve pressure at that flow; electrical input divides by the scenario efficiency. At the unperturbed CFD profile, this curve-based power can differ slightly from the accepted trial's applied-pressure power, within the recorded fan-matching error. The sensitivity CSV records flow, pressure, hydraulic power, electrical power and heat per electrical watt explicitly.
