"""Air properties, gross-area porous loss, and monotone fan equilibrium."""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np
from scipy.optimize import brentq

from condenserlab.config import area


@dataclass(frozen=True)
class Air:
    rho: float  # kg/m3
    mu: float  # Pa s
    cp: float  # J/kg K

    @property
    def nu(self) -> float:
        return self.mu / self.rho


def air_properties(ambient_c: float, conditions: dict) -> Air:
    t = ambient_c + 273.15
    if t <= 0:
        raise ValueError("Absolute temperature must be positive")
    rho = conditions["pressure_pa"] / (conditions["air_R_j_kg_k"] * t)
    mu = conditions["sutherland_mu0_pa_s"] * (t / conditions["sutherland_t0_k"]) ** 1.5
    mu *= (conditions["sutherland_t0_k"] + conditions["sutherland_S_k"]) / (
        t + conditions["sutherland_S_k"]
    )
    return Air(rho, mu, conditions["air_cp_j_kg_k"])


def mass_flow(flow_m3_s: float, rho: float) -> float:
    if flow_m3_s < 0 or rho <= 0:
        raise ValueError("Expected nonnegative flow and positive density")
    return rho * flow_m3_s


def dynamic_pressure(velocity: float, rho: float) -> float:
    if rho <= 0:
        raise ValueError("Expected positive density")
    return 0.5 * rho * velocity**2


def reynolds(velocity: float, length: float, air: Air) -> float:
    if length <= 0:
        raise ValueError("Expected positive characteristic length")
    return abs(velocity) * length / air.nu


def porous_coefficients(c: dict, air: Air | None = None) -> tuple[float, float]:
    """OpenFOAM S=-(mu*d + rho*f*|U|/2)*U, d [m^-2], f [m^-1].

    Intrinsic coefficients fixed at reference properties; dp through thickness L
    is a*U+b*U|U|. U is superficial velocity. No extra porosity scaling.
    """
    cond, r = c["conditions"], c["resistance"]
    ref = air_properties(cond["reference_ambient_c"], cond)
    length = c["core"]["thickness_m"]
    return (
        r["linear_pa_s_per_m"] / (ref.mu * length),
        2 * r["quadratic_pa_s2_per_m2"] / (ref.rho * length),
    )


def core_pressure(velocity: float | np.ndarray, c: dict, air: Air) -> float | np.ndarray:
    d, f = porous_coefficients(c)
    return c["core"]["thickness_m"] * (air.mu * d + 0.5 * air.rho * f * abs(velocity)) * velocity


def fan_pressure(flow: float, c: dict, air: Air) -> float:
    q, dp = np.asarray(c["fan_table"]).T
    if flow < 0 or flow > q[-1] + 1e-10:
        raise ValueError("Operating flow outside characterized fan curve")
    ref = air_properties(c["conditions"]["reference_ambient_c"], c["conditions"])
    return float(np.interp(flow, q, dp) * air.rho / ref.rho)


def system_pressure(flow: float, c: dict, air: Air) -> float:
    if flow < 0:
        raise ValueError("Expected positive forward flow")
    fan_area = np.pi * (c["fan"]["diameter_m"] / 2 + c["shroud"]["tip_clearance_m"]) ** 2
    return float(core_pressure(flow / area(c), c, air)) + dynamic_pressure(
        flow / fan_area, air.rho
    ) * (c["analysis"]["entry_K"] + c["analysis"]["exit_K"])


@dataclass(frozen=True)
class OperatingPoint:
    flow_m3_s: float
    mass_flow_kg_s: float
    core_velocity_m_s: float
    core_pressure_pa: float
    fan_pressure_pa: float
    hydraulic_power_w: float
    estimated_electric_w: float
    reynolds_frontal: float
    equilibrium_error_pa: float

    def to_dict(self) -> dict:
        return asdict(self)


def operating_point(c: dict, ambient_c: float | None = None) -> OperatingPoint:
    air = air_properties(
        ambient_c if ambient_c is not None else c["conditions"]["reference_ambient_c"],
        c["conditions"],
    )
    q = brentq(
        lambda v: fan_pressure(v, c, air) - system_pressure(v, c, air),
        0,
        c["fan_table"][-1][0],
        xtol=1e-13,
    )
    dp = fan_pressure(q, c, air)
    return OperatingPoint(
        q,
        mass_flow(q, air.rho),
        q / area(c),
        float(core_pressure(q / area(c), c, air)),
        dp,
        q * dp,
        q * dp / c["fan"]["efficiency"],
        reynolds(q / area(c), c["core"]["width_m"], air),
        dp - system_pressure(q, c, air),
    )
