"""Traceable measured/synthetic CSV ingestion and first-order uncertainty."""

from __future__ import annotations

import numpy as np
import pandas as pd

from condenserlab.thermal.models import air_properties

COLUMNS = {
    "run_id",
    "data_kind",
    "design",
    "water_mass_flow_kg_s",
    "water_in_c",
    "water_out_c",
    "air_in_c",
    "air_out_c",
    "airflow_m3_s",
    "voltage_v",
    "current_a",
    "core_dp_pa",
    "sigma_water_flow_kg_s",
    "sigma_water_delta_t_k",
    "sigma_air_delta_t_k",
    "sigma_airflow_m3_s",
    "sigma_voltage_v",
    "sigma_current_a",
    "sigma_dp_pa",
    "predicted_airflow_m3_s",
    "predicted_heat_w",
    "predicted_electric_w",
    "predicted_dp_pa",
}


def analyze(frame: pd.DataFrame, conditions: dict, allow_synthetic: bool = False) -> pd.DataFrame:
    if not COLUMNS <= set(frame) or frame.empty:
        raise ValueError(f"Missing experimental columns: {sorted(COLUMNS - set(frame))}")
    kinds = set(frame.data_kind)
    if kinds != {"measured"} and not (allow_synthetic and kinds == {"synthetic_fixture"}):
        raise ValueError(
            "Use only measured data, or explicitly allow a separate synthetic_fixture file"
        )
    if frame.run_id.duplicated().any():
        raise ValueError("Run identifiers must be unique; average stable repeated samples first")
    numeric = frame[list(COLUMNS - {"run_id", "data_kind", "design"})]
    if not np.isfinite(numeric.to_numpy()).all():
        raise ValueError("Measurement contains missing or nonfinite values")
    positive = [n for n in numeric if n.startswith(("sigma_", "predicted_"))]
    positive += ["water_mass_flow_kg_s", "airflow_m3_s", "voltage_v", "current_a", "core_dp_pa"]
    if (frame[positive] < 0).any().any() or (
        frame[
            [
                "water_mass_flow_kg_s",
                "airflow_m3_s",
                "predicted_heat_w",
                "predicted_electric_w",
                "predicted_airflow_m3_s",
                "predicted_dp_pa",
            ]
        ]
        <= 0
    ).any().any():
        raise ValueError("Nonphysical measurement or prediction")
    delta_water = frame.water_in_c - frame.water_out_c
    delta_air = frame.air_out_c - frame.air_in_c
    if (delta_water <= 0).any() or (delta_air < 0).any():
        raise ValueError("Heat rejection requires water cooling and air heating")
    cp = conditions["water_cp_j_kg_k"]
    result = frame.copy()
    result["water_heat_w"] = frame.water_mass_flow_kg_s * cp * delta_water
    result["sigma_water_heat_w"] = np.hypot(
        cp * delta_water * frame.sigma_water_flow_kg_s,
        cp * frame.water_mass_flow_kg_s * frame.sigma_water_delta_t_k,
    )
    rho = np.array([air_properties(float(t), conditions).rho for t in frame.air_in_c])
    cp_air = conditions["air_cp_j_kg_k"]
    result["air_heat_w"] = rho * cp_air * frame.airflow_m3_s * delta_air
    result["sigma_air_heat_w"] = np.hypot(
        rho * cp_air * delta_air * frame.sigma_airflow_m3_s,
        rho * cp_air * frame.airflow_m3_s * frame.sigma_air_delta_t_k,
    )
    result["electric_w"] = frame.voltage_v * frame.current_a
    result["sigma_electric_w"] = np.hypot(
        frame.current_a * frame.sigma_voltage_v, frame.voltage_v * frame.sigma_current_a
    )
    result["energy_closure_pct"] = (
        100 * (result.water_heat_w - result.air_heat_w) / result.water_heat_w
    )
    result["energy_closure_z"] = (result.water_heat_w - result.air_heat_w) / np.maximum(
        np.hypot(result.sigma_water_heat_w, result.sigma_air_heat_w), 1e-12
    )
    for measured, predicted, label in (
        ("water_heat_w", "predicted_heat_w", "heat"),
        ("airflow_m3_s", "predicted_airflow_m3_s", "airflow"),
        ("electric_w", "predicted_electric_w", "electric"),
        ("core_dp_pa", "predicted_dp_pa", "dp"),
    ):
        result[label + "_error_pct"] = (
            100 * (result[measured] - result[predicted]) / result[predicted]
        )
    result["validation_status"] = (
        "synthetic pipeline exercise"
        if kinds == {"synthetic_fixture"}
        else ("measured comparison; calibration and steady-state protocol must be reviewed")
    )
    return result


def error_summary(frame: pd.DataFrame) -> dict:
    out = {}
    for label in ("heat", "airflow", "electric", "dp"):
        errors = frame[label + "_error_pct"].to_numpy()
        out[label] = {
            "bias_pct": float(np.mean(errors)),
            "rms_relative_error_pct": float(np.sqrt(np.mean(errors**2))),
            "mean_absolute_relative_error_pct": float(np.mean(abs(errors))),
        }
    out["data_kind"] = str(frame.data_kind.iloc[0])
    out["physical_validation_claimed"] = False
    return out
