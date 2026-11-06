from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from condenserlab.cfd.postprocess import read_flux, read_surface, uniformity, verify
from condenserlab.optimization.comparison import pareto_flags, rank

FIXTURES = Path(__file__).parent / "fixtures"


def test_conservative_surface_integral():
    s = read_surface(FIXTURES / "two_faces.vtk")
    assert s.areas == pytest.approx([1, 1])
    assert s.fields["U"][:, 0] @ s.areas == pytest.approx(4)
    assert np.average(s.fields["p"][:, 0], weights=s.areas) == pytest.approx(3)


def test_uniformity_definition_and_recirc():
    good = uniformity(np.ones(4), np.ones(4))
    assert good["uniformity_gamma"] == 1
    assert good["velocity_cv"] == 0
    poor = uniformity(np.array([1, 3]), np.ones(2))
    assert poor["uniformity_gamma"] == pytest.approx(0.75)
    assert poor["velocity_cv"] == pytest.approx(0.5)
    reverse = uniformity(np.array([-1, 3]), np.ones(2))
    assert reverse["reverse_flow_fraction"] == pytest.approx(0.25)


def test_missing_cfd_never_succeeds(cfg, tmp_path):
    with pytest.raises(ValueError, match="Missing CFD run manifest"):
        verify(cfg, tmp_path)


def test_case_prepared_is_not_executed(cfg, tmp_path):
    from condenserlab.cfd.case import generate

    generate(cfg, tmp_path)
    with pytest.raises(ValueError, match="not been executed"):
        verify(cfg, tmp_path)


def test_flux_history_rejects_incomplete(tmp_path):
    f = tmp_path / "flux.dat"
    f.write_text("1 2\n2 3\n")
    with pytest.raises(ValueError):
        read_flux(f)


def test_binary_or_point_only_legacy_rejected(tmp_path):
    f = tmp_path / "surface.vtk"
    f.write_text((FIXTURES / "two_faces.vtk").read_text().replace("ASCII", "BINARY"))
    with pytest.raises(ValueError):
        read_surface(f)


def test_pareto_and_practical_constraints():
    f = pd.DataFrame(
        {
            "design": ["a", "b", "c"],
            "heat_per_electric_w": [50, 55, 40],
            "required_hot_c": [60, 61, 62],
            "complexity": [1, 2, 1],
            "fan_pressure_pa": [60, 70, 80],
            "estimated_electric_w": [40, 40, 130],
            "heat_rejection_w": [2000, 2200, 1800],
        }
    )
    assert pareto_flags(f) == [True, True, False]
    r = rank(f, {"max_pressure_pa": 100, "max_electric_w": 120, "minimum_heat_w": 1500})
    assert list(r.design) == ["b", "a", "c"]
    assert not r[r.design == "c"].feasible.iloc[0]
    f.loc[1, "estimated_electric_w"] = float("nan")
    with pytest.raises(ValueError):
        rank(f, {"max_pressure_pa": 100, "max_electric_w": 120, "minimum_heat_w": 1500})


def test_manufacturing_indifference_band_is_explicit():
    from condenserlab.optimization.comparison import select_candidate

    frame = pd.DataFrame(
        {
            "design": ["baseline", "tapered", "combined"],
            "feasible": [True, True, True],
            "heat_per_electric_w": [60, 65, 66],
            "complexity": [1, 2, 3],
            "required_hot_c": [60, 59, 58.9],
        }
    )
    assert select_candidate(frame, 2) == ("combined", "tapered")
    assert select_candidate(frame, 0) == ("combined", "combined")


def test_restart_preserves_active_boundary_model(tmp_path):
    from condenserlab.cfd.runner import copy_internal_field

    old, new = tmp_path / "old", tmp_path / "new"
    old.write_text(
        "dimensions [0 2 -1 0 0 0 0]; internalField uniform .001; "
        "boundaryField {walls {type nutkWallFunction;}}"
    )
    new.write_text(
        "dimensions [0 2 -1 0 0 0 0]; internalField uniform 0; "
        "boundaryField {walls {type nutUSpaldingWallFunction;}}"
    )
    copy_internal_field(old, new)
    assert "internalField uniform .001" in new.read_text()
    assert "nutUSpaldingWallFunction" in new.read_text()
    assert "nutkWallFunction" not in new.read_text()


def test_cfd_sensitivity_power_uses_the_same_flow_as_thermal(cfg, tmp_path, monkeypatch):
    """Synthetic uniform profile isolates the power/thermal consistency contract."""
    from condenserlab.optimization import comparison
    from condenserlab.thermal.models import air_properties, fan_pressure

    case = tmp_path / "cfd/cases/baseline/coarse"
    case.mkdir(parents=True)
    flow = 0.2
    pd.DataFrame({"velocity_m_s": [flow / 0.1764], "area_m2": [0.1764]}).to_csv(
        case / "core_face.csv", index=False
    )
    monkeypatch.setattr(comparison, "verify", lambda config, path: {})
    result = comparison.sensitivity(cfg, tmp_path, "cfd", "coarse").set_index("scenario")
    air = air_properties(43, cfg["conditions"])
    reference = result.loc["reference"]
    expected = flow * fan_pressure(flow, cfg, air) / cfg["fan"]["efficiency"]
    assert reference.airflow_m3_s == pytest.approx(flow)
    assert reference.estimated_electric_w == pytest.approx(expected)
    assert reference.heat_per_electric_w == pytest.approx(reference.heat_rejection_w / expected)
    assert result.loc["efficiency_0.25"].estimated_electric_w == pytest.approx(
        expected * 0.35 / 0.25
    )
    assert result.loc["two_zone_0_and_2mean"].estimated_electric_w == pytest.approx(expected)
    assert result.loc["two_zone_0_and_2mean"].heat_rejection_w < reference.heat_rejection_w


def test_flux_restart_history_preserves_full_iteration_window(tmp_path):
    from condenserlab.cfd.postprocess import flux_history

    for folder, times in (("0", range(1, 31)), ("30", range(31, 41))):
        target = tmp_path / "postProcessing/fanFlux" / folder
        target.mkdir(parents=True)
        np.savetxt(target / "surfaceFieldValue.dat", [[t, 0.05] for t in times])
    values = flux_history(tmp_path, "fan")
    assert values.shape == (40, 2)
    assert values[:, 0] == pytest.approx(np.arange(1, 41))
    assert values[:, 1] == pytest.approx(np.full(40, 0.05))
