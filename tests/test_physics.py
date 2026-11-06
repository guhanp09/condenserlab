import copy

import numpy as np
import pytest

from condenserlab.config import area
from condenserlab.thermal.heat_exchanger import (
    conductance,
    counterflow,
    crossflow_unmixed,
    evaluate,
)
from condenserlab.thermal.models import (
    air_properties,
    core_pressure,
    dynamic_pressure,
    fan_pressure,
    mass_flow,
    operating_point,
    porous_coefficients,
    reynolds,
    system_pressure,
)


def test_air_mass_and_dynamic_pressure(cfg):
    a = air_properties(43, cfg["conditions"])
    assert 1.1 < a.rho < 1.13
    assert mass_flow(0.2, 1.1) == pytest.approx(0.22)
    assert dynamic_pressure(3, 1.1) == pytest.approx(4.95)
    assert reynolds(2, 0.1, a) == pytest.approx(a.rho * 0.2 / a.mu)


def test_porous_dimensional_conversion(cfg):
    a = air_properties(43, cfg["conditions"])
    d, f = porous_coefficients(cfg)
    # (Pa s)*(1/m²)*(m)*(m/s) and (kg/m³)*(1/m)*(m)*(m/s)² both Pa.
    assert a.mu * d * 0.04 == pytest.approx(12)
    assert 0.5 * a.rho * f * 0.04 == pytest.approx(18)
    assert core_pressure(2, cfg, a) == pytest.approx(96)
    assert core_pressure(-2, cfg, a) == pytest.approx(-96)
    assert np.all(np.diff(core_pressure(np.linspace(0, 4, 40), cfg, a)) > 0)


def test_operating_point_equilibrium_and_power(cfg):
    a = air_properties(43, cfg["conditions"])
    p = operating_point(cfg)
    assert 0 < p.flow_m3_s < cfg["fan_table"][-1][0]
    assert fan_pressure(p.flow_m3_s, cfg, a) == pytest.approx(
        system_pressure(p.flow_m3_s, cfg, a), abs=1e-8
    )
    assert p.hydraulic_power_w == pytest.approx(p.fan_pressure_pa * p.flow_m3_s)
    assert p.estimated_electric_w * cfg["fan"]["efficiency"] == pytest.approx(p.hydraulic_power_w)
    assert p.mass_flow_kg_s == pytest.approx(a.rho * p.flow_m3_s)


def test_linear_intersection_independent_solution(cfg):
    c = copy.deepcopy(cfg)
    c["fan_table"] = [[0, 100], [0.2, 50], [0.4, 0]]
    c["resistance"]["linear_pa_s_per_m"] = 20
    c["resistance"]["quadratic_pa_s2_per_m2"] = 0
    c["analysis"]["entry_K"] = c["analysis"]["exit_K"] = 0
    expected = 100 / (250 + 20 / area(c))
    assert operating_point(c).flow_m3_s == pytest.approx(expected, rel=1e-10)


def test_more_core_resistance_reduces_flow(cfg):
    c = copy.deepcopy(cfg)
    c["resistance"]["quadratic_pa_s2_per_m2"] *= 2
    assert operating_point(c).flow_m3_s < operating_point(cfg).flow_m3_s


def test_thermal_energy_bound_and_temperature_inversion(cfg):
    u, a = np.array([1.0, 2.0]), np.full(2, area(cfg) / 2)
    for t in cfg["conditions"]["ambient_c"]:
        r = evaluate(cfg, u, a, t)
        assert 0 < r["effectiveness"] < 1
        assert r["heat_rejection_w"] < r["air_capacity_w_k"] * (60 - t)
        assert r["conductance_w_k"] * (r["required_hot_c"] - t) == pytest.approx(2500)
        assert r["conductance_w_k"] <= r["effective_ua_w_k"]


def test_ua_limits_and_no_flow(cfg):
    g, capacity, ua = conductance(cfg, np.zeros(1), np.array([area(cfg)]), 43)
    assert (g, capacity, ua) == (0, 0, 0)
    with pytest.raises(ValueError):
        evaluate(cfg, np.zeros(1), np.array([area(cfg)]), 43)
    c = copy.deepcopy(cfg)
    c["resistance"]["ua_reference_w_per_k"] = 1e6
    g, capacity, _ = conductance(c, np.ones(1), np.array([area(c)]), 43)
    assert g == pytest.approx(capacity)
    c["resistance"]["ua_reference_w_per_k"] = 0.001
    g, _, ua = conductance(c, np.ones(1), np.array([area(c)]), 43)
    assert g == pytest.approx(ua, rel=1e-4)


def test_split_invariance_and_maldistribution_penalty(cfg):
    a = area(cfg)
    uniform = conductance(cfg, np.array([1.0]), np.array([a]), 43)[0]
    split = conductance(cfg, np.ones(10), np.full(10, a / 10), 43)[0]
    poor = conductance(cfg, np.array([0.0, 2.0]), np.full(2, a / 2), 43)[0]
    assert split == pytest.approx(uniform)
    assert poor < uniform


@pytest.mark.parametrize("model", [counterflow, crossflow_unmixed])
def test_finite_capacity_energy_conservation(model):
    r = model(100, 125.4, 70, 50, 35)
    assert 0 <= r["heat_w"] <= 70 * 15
    assert 125.4 * (50 - r["hot_out_c"]) == pytest.approx(r["heat_w"])
    assert 70 * (r["cold_out_c"] - 35) == pytest.approx(r["heat_w"])
    assert model(0, 20, 20, 50, 35)["heat_w"] == 0


def test_counterflow_equal_capacities_limit():
    assert counterflow(100, 100, 100, 50, 30)["heat_w"] == pytest.approx(1000)


@pytest.mark.parametrize(
    "u,a", [([-1], [0.1764]), ([1], [0.1]), ([float("nan")], [0.1764]), ([1, 2], [0.1764])]
)
def test_bad_thermal_inputs(cfg, u, a):
    with pytest.raises(ValueError):
        conductance(cfg, np.array(u), np.array(a), 43)


def test_invalid_operating_inputs(cfg):
    a = air_properties(43, cfg["conditions"])
    for q in (-0.01, 1):
        with pytest.raises(ValueError):
            fan_pressure(q, cfg, a)
    with pytest.raises(ValueError):
        mass_flow(1, 0)
