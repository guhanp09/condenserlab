# Parameter, unit and source register

No commercial unit has been reverse engineered. No manufacturer fan/core data or proprietary knowledge is asserted. **All numerical engineering inputs are assumptions**, except dimensions derived from those assumptions and software versions recorded from the executing programs. There are no measured performance inputs.

The complete numerical source of truth is `configs/`; run manifests embed those files after variant merging and hash the resulting configuration.

| Input | Value / SI convention | Classification and reason |
|---|---|---|
| Outer enclosure W/H/D, wall | 0.424/0.424/0.400 m; 0.002 m | Assumed compact folded-sheet assembly |
| Core gross W/H/L, leading x | 0.420/0.420/0.040 m; 0.040 m | Assumed sealed square core analogue |
| Gross frontal area | 0.1764 m² | Derived W×H; no fin open-area correction |
| Fan swept diameter | 0.300 m | Assumed representative single axial fan |
| Fan pressure-flow table | 150 Pa shutoff; 0.306 m³/s free delivery; all pairs in `fan_curve.csv` | Assumed monotonically decreasing fixed-speed curve; piecewise linear, no extrapolation |
| Fan/motor/drive efficiency | 0.35 | Assumed combined hydraulic-to-electric efficiency; sensitivity 0.25–0.45; no standby load |
| Shroud length; radial wall | 0.120 m; 0.003 m | Assumed printable geometry; common fan plane x=0.400 m |
| Lip radius A/B/C/D | 0/0.012/0/0.012 m; B/D sweep 45°, four chords | Assumed bounded design space; maximum chord error 0.058 mm |
| Additional inlet radius A/B/C/D | 0/0/0.028/0.028 m | Assumed; common outlet radius 0.152 m |
| Tip radial clearance | 0.002 m | Assumed nominal; requires measured rotor envelope and tolerance stack before operation |
| Flange OD; bolt pitch; hole diameter | 0.390 m; 0.240 m square; 0.005 m | Assumed generic mount, not a fan vendor pattern |
| Porous Δp coefficients at reference | a=12 Pa·s/m, b=18 Pa·s²/m² | Assumed plausible compact-core resistance; at U=2 m/s gives 96 Pa |
| Transverse resistance | d and f are 20× axial values | Assumed homogenized directional guidance; no measured fin-direction correlation |
| Analytical entry/exit K | 0.5/1.0 on outlet-bore velocity | Generic assumed losses common to all candidates; never tuned to make a winner |
| UA at 0.220 m³/s, 43°C | 230 W/K | Assumed total effective air-side UA; no radiator/refrigerant rating inferred |
| UA mass-flux exponent | 0.65 | Assumed empirical engineering relationship, not a derived fin correlation; sensitivity 0.5–0.8 |
| Ambient / reference | 35, 43, 50 / 43°C | Specified study conditions / assumed reference choice |
| Hot side / fixed duty | 60°C isothermal / 2500 W | Assumed comparison conditions; not a compressor result |
| Ambient absolute pressure | 101325 Pa | Assumed sea-level dry air; not a site measurement |
| Air R and cp | 287.05 J/(kg K), 1006 J/(kg K) | Standard ideal dry-air engineering approximations treated as assumptions here |
| Sutherland μ0/T0/S | 1.716e-5 Pa s / 273.15 K / 110.4 K | Engineering property approximation; no humidity or heat-up correction in isothermal CFD |
| Water cp | 4180 J/(kg K) | Assumed constant over the moderate-temperature prototype range |
| Prototype default water flow/Tin | 0.030 kg/s / 50°C | Configurable calculation example; not measured or a mandatory hardware operating point |
| Flow symmetry | y≥0, z≥0 quadrant, mirrored ×4 | Assumed symmetric mean; excludes asymmetric modes |
| Upstream extension | 0.840 m (2 core widths) | Assumed duct qualification clearance; slip walls; external clearance not modelled |
| CFD inlet k/omega | 0.00375 m²/s² / 3 s⁻¹ | Assumed 5% turbulence at reference 1 m/s; approximate length scale 0.037 m |
| Nominal mesh spacing | 0.020 / 0.014 / 0.010 m | Numerical choices; core has at least 8/12/16 axial cells; lipped variants receive local axial grading and at least 12 radial cells in each ring |
| Residual / balance / flow-range criteria | 1e-5 / 0.5% / 0.5% | Predeclared acceptance gates, not measurement tolerances |
| Mesh comparison / core flux gates | 5% adjacent mesh differences / 1% | Predeclared screening; not a formal GCI uncertainty |
| Manufacturability scores | A=1; B=C=2; D=3 | Relative assumed process burden, not cost |
| Cost | Unknown, INR cells blank | No vendor quotations or purchased components available |

For the prototype, all dimensions in `configs/test_rig.yaml` are **generic assumed interfaces**: enclosure 144×144×160 mm; core 140×140×30 mm at x=20 mm; fan 120 mm; bore 122 mm; wall 3 mm; lip R4 mm; length 50 mm; external flange 160 mm; bolt square 105 mm with Ø4 mm holes. These are not specifications for a named commercial fan or radiator. Measure hardware, update the YAML, regenerate and check fits before fabrication. Reduced scale is not Reynolds-number similarity to the full assembly.

Manufacturing proposals (±0.3 mm printed fit, ±0.5 mm sheet cut, gasket compression and test limits) are explicit engineering assumptions in the drawings and assembly notes. They require verification on the selected fabrication process.

Selection policy is in `configs/selection.yaml`: choose the least complex feasible candidate within 2% of the nominal best heat/fan-watt objective. This engineering indifference band is not a statistical uncertainty or a measured manufacturing cost. The nominal objective ranking is always retained. Unmeasured design-specific fan efficiency can reverse that ranking; the exact break-even efficiency is calculated from the actual result table.
