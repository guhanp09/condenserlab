from pathlib import Path

import pandas as pd
import pytest

from condenserlab.validation.experiment import analyze, error_summary


def fixture():
    return pd.read_csv(Path(__file__).parent / "fixtures/synthetic_measurements.csv")


def test_synthetic_explicit_opt_in(cfg):
    with pytest.raises(ValueError, match="synthetic"):
        analyze(fixture(), cfg["conditions"])
    f = analyze(fixture(), cfg["conditions"], allow_synthetic=True)
    assert f.water_heat_w.iloc[0] == pytest.approx(62.7)
    assert f.electric_w.iloc[0] == pytest.approx(7.2)
    assert f.heat_error_pct.iloc[0] == pytest.approx(0)
    assert f.sigma_water_heat_w.iloc[0] == pytest.approx(62.7 * (0.02**2 + 0.02**2) ** 0.5)
    assert abs(f.energy_closure_pct.iloc[0]) < 1
    assert error_summary(f)["physical_validation_claimed"] is False


def test_measured_ingestion_and_bad_measurements(cfg):
    f = fixture()
    f["data_kind"] = "measured"
    assert "measured" in analyze(f, cfg["conditions"]).validation_status.iloc[0]
    f.loc[0, "water_out_c"] = 52
    with pytest.raises(ValueError):
        analyze(f, cfg["conditions"])


def test_missing_and_nonfinite_measurements(cfg):
    f = fixture()
    with pytest.raises(ValueError):
        analyze(f.drop(columns="current_a"), cfg["conditions"], True)
    f.loc[0, "airflow_m3_s"] = float("nan")
    with pytest.raises(ValueError):
        analyze(f, cfg["conditions"], True)
