# Prototype measurement and validation protocol

**Status: designed but not physically built or tested.** Included fixtures are synthetic software inputs. Nominal CAD dimensions are generic interface assumptions; inspect the assembly guide before fabrication. The rig is a lower-power water-to-air analogue, not a refrigeration system or a scale-similar aerodynamic model of the 300 mm study.

## Instrumentation layout

See `sensor_layout.svg`. Place matched immersed water-temperature probes immediately before/after radiator ports, with insulation and enough mixing to avoid wall readings. Measure water mass flow by calibrated meter or timed gravimetric collection in a separate calibration. Use a temperature probe array upstream and a mixed/flow-weighted downstream air measurement. A single hot point downstream is not the outlet mean.

Provide four flush static taps around each side of the radiator, manifolded for a mean core pressure difference. Taps must avoid jets or pitot pickup. Add a calibrated nozzle or a velocity traverse in a straight measurement duct. Report the measurement system pressure drop: a restrictive nozzle shifts the fan operating point. CFD/prediction geometry must include the same restriction, or use a separately calibrated low-loss airflow method and propagate its uncertainty. The qualification CFD uses a slip upstream extension and an ideal fan boundary; it is not automatically an exact model of this measurement duct.

Measure voltage at fan terminals and current in the fan branch; exclude pump/heater current. Record supply setting, fan speed if instrumented, guard geometry and ambient absolute pressure. Record radiator model, fan SKU, serials, calibration dates and exact shroud revision/configuration hash.

## Calibration

1. Check all probes in a well-stirred reference bath at approximately 25, 40 and 50°C against a traceable reference. Fit offsets/slopes and retain residuals. Calibrate the **paired temperature difference** directly; common bath offsets may cancel. Record one-standard-deviation uncertainty of ΔT, not just the probe manufacturer's resolution.
2. Calibrate water flow at three operating points by collected mass/time with a scale and timer. Repeat at least three times; include scale, time and repeatability contributions. Restore a vented closed-circulation path after calibration. Pump nameplate flow is not a measurement.
3. Zero the differential-pressure instrument with stopped fan, inspect tubing for water/kinks, and verify span against an appropriate reference. Check zero again after every candidate.
4. Calibrate/traverse airflow over the installed duct area. Include sensor calibration, placement, directional response and integration uncertainty. For the small rig, a target 5% standard flow uncertainty may be practical; establish rather than assume it.
5. Check DC voltage/current meters near the operating point. Include wiring drop and meter burden. Verify the water temperature cutoff independently before heating.

## Data acquisition and steady-state screening

Raw samples: time_s, run_id, design, configuration_sha256, water_in_c, water_out_c, air_in_c, air_out_c, water_mass_flow_kg_s, airflow_m3_s, fan_voltage_v, fan_current_a, core_dp_pa, ambient_pressure_pa, fan_speed_rpm (optional), notes. Use local CSV files. No electronics or remote data service is required.

Acquire at ≥1 Hz for at least 5 minutes after equilibration. A proposed steady window is the final 180 s with water mean drift <0.02 K/min and heat/power coefficient of variation <2%. These are protocol targets, not achieved performance. Increase dwell time if sensor or tank time constants require it. Store raw samples, the selected window, rejected windows and reasons. Retain at least three independent reassemblies/runs per design; alternate A–candidate–A to expose ambient or instrument drift. Keep fan voltage/speed, water inlet temperature, pump setting and guard arrangement fixed. Do not tune UA independently per candidate to conceal prediction errors.

The ingestion command expects **one stable-window average per row**, with uncertainty combining calibration, finite-sample variability, drift and spatial sampling. A mean of thousands of correlated samples does not erase sensor calibration uncertainty. Do not submit transient data as a stable run.

## Thermal prediction and comparison

Use `thermal.heat_exchanger.crossflow_unmixed` with finite `C_water=m_water*cp_water` and `C_air=rho*Qv*cp_air`. Determine radiator topology before choosing the both-unmixed approximation. Determine rig UA from an independent baseline characterization and reserve other runs for validation. Use a purchased/measured fan curve and core pressure law for this rig; the large assembly's assumed UA/resistance are not transferable. Save the actual input values and prediction method with each run. A counterflow mode is available for a reference calculation, not as an automatic rating of a crossflow radiator.

Compute `Qwater=m_water*4180*(Twin-Twout)`. Where air temperatures are meaningful, compute `Qair=rho*Qv*1006*(Taout-Tain)`. Heat loss from tubing/tank and pump heat must be characterized by an insulated bypass/blank run; do not force the two heat rates to agree. Compare predicted/measured airflow, core Δp, heat and fan input separately. The experimental analysis outputs signed relative errors (measurement−prediction)/prediction, RMS relative errors, uncertainty and energy-closure z-score. Review closure against combined uncertainty plus characterized environmental heat losses. Poor closure invalidates an absolute thermal validation claim.

For the synthetic fixture, only arithmetic is tested; the values are never represented as readings from a rig. The proposed ≤100 W heater range is appropriate to a small demonstrator; the full 2.5 kW study duty is not an instruction to heat this water loop to that load.

## Safety and stop conditions

Use an open vented reservoir, isolated low-voltage components, fused branches, guarded rotors, secured hoses, catch tray and mechanical restraint. Target water ≤50°C; independent cutoff ≤55°C is a design assumption to verify. No pressurized refrigerant is used. Disconnect electrical power before swapping shrouds. Stop for leaks, unstable rotor clearance, excessive current, overheating, dry heater/pump or failed instrumentation. Supervise the heated loop continuously.

## Reproducible analysis

```bash
condenserlab experiment experiments/data/measured_runs.csv --output validation/experimental/measured_analysis.csv
# Software exercise only; never validation evidence:
condenserlab experiment tests/fixtures/synthetic_measurements.csv \
  --allow-synthetic --output validation/experimental/synthetic_fixture_analysis.csv
```

No measured CSV is included. Both the data-kind column and explicit opt-in are required to analyze a synthetic fixture. Mixing measured and synthetic rows is rejected.
