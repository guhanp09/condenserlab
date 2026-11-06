# Stable-window CSV schema

Every row is a stable-window summary, not an arbitrary instantaneous reading. See the test protocol for selecting a window. All `sigma_*` values are **one standard deviation**; no automatic coverage factor is assumed. The pipeline assumes independent flow/temperature/electrical errors and accepts differential-temperature uncertainty directly. Include covariance in the uncertainty inputs if common references create correlations. cp and rho model uncertainty is not included in the implemented propagation and remains a documented systematic term.

| Columns | Units / requirement |
|---|---|
| run_id, design | Unique run identifier, shroud revision |
| data_kind | `measured` or `synthetic_fixture`, one kind per file |
| water_mass_flow_kg_s | Positive measured stable mass flow [kg/s] |
| water_in_c, water_out_c | Water inlet/outlet [°C], inlet > outlet |
| air_in_c, air_out_c | Mixed/flow-weighted dry-air means [°C] |
| airflow_m3_s | Measured integrated airflow [m³/s], positive |
| voltage_v, current_a | Fan-only terminal voltage/current [V, A] |
| core_dp_pa | Measured core static-tap pressure difference [Pa] |
| sigma_water_flow_kg_s | Flow standard uncertainty [kg/s] |
| sigma_water_delta_t_k | Calibrated water differential-temperature uncertainty [K] |
| sigma_air_delta_t_k | Air differential uncertainty including spatial sampling [K] |
| sigma_airflow_m3_s | Integrated air volume-flow uncertainty [m³/s] |
| sigma_voltage_v, sigma_current_a | Electrical standard uncertainties [V, A] |
| sigma_dp_pa | Pressure standard uncertainty [Pa] |
| predicted_airflow_m3_s, predicted_heat_w, predicted_electric_w, predicted_dp_pa | Independently saved rig predictions, positive; never auto-filled from a fixture |

Store run metadata and calibration records beside the CSV: ambient pressure, sample window, measured hardware identifiers, prediction model/method, configuration hash, UA fit/calibration dataset, covariance assumptions and test deviations. Additive columns are retained. This initial complete-comparison schema requires all four instruments; an uninstrumented pressure comparison must not be represented as a measured zero. Omit a validation claim until the complete measurements are available or explicitly extend the schema to carry missing-instrument status.

Water-side propagation:

`sigma_Qw²=(cp*ΔTw*sigma_mw)²+(cp*mw*sigma_ΔTw)²`.

Air-side propagation:

`sigma_Qa²=(rho*cp*ΔTa*sigma_Qv)²+(rho*cp*Qv*sigma_ΔTa)²`.

Electrical propagation:

`sigma_P²=(I*sigma_V)²+(V*sigma_I)²`.

Energy closure z-score uses `(Qw−Qa)/sqrt(sigma_Qw²+sigma_Qa²)`; it is diagnostic, not a stand-alone hypothesis test or proof of validation. The report includes no physical validation unless real readings and the protocol establish it.
