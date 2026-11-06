"""Segmented epsilon-NTU condenser model and finite-capacity prototype model."""

from __future__ import annotations

import math

import numpy as np

from condenserlab.config import area
from condenserlab.thermal.models import air_properties


def conductance(
    c: dict, velocities: np.ndarray, areas: np.ndarray, ambient_c: float
) -> tuple[float, float, float]:
    """Returns G [W/K], total C_air [W/K], summed effective UA [W/K].

    q_i = C_i (1-exp(-UA_i/C_i)) dT; UA_i scales with local mass flux^n.
    Zero-velocity patches reject no heat; no stagnant natural-convection credit.
    Reverse flow cannot be coupled to the fresh-air model and is rejected.
    """
    u, a = np.asarray(velocities, dtype=float), np.asarray(areas, dtype=float)
    if u.ndim != 1 or u.shape != a.shape or not len(u):
        raise ValueError("Velocity and area vectors must be nonempty and match")
    if not np.isfinite(u).all() or not np.isfinite(a).all() or np.any(u < 0) or np.any(a <= 0):
        raise ValueError("Finite nonnegative fresh-air flow and positive patch areas required")
    if not math.isclose(float(a.sum()), area(c), rel_tol=0.005):
        raise ValueError("Sampled areas do not cover the gross condenser face")
    air = air_properties(ambient_c, c["conditions"])
    ref_air = air_properties(c["conditions"]["reference_ambient_c"], c["conditions"])
    r = c["resistance"]
    ref_flux = ref_air.rho * r["reference_flow_m3_s"] / area(c)
    ua = r["ua_reference_w_per_k"] * a / area(c) * (air.rho * u / ref_flux) ** r["ua_flow_exponent"]
    capacity = air.rho * u * a * air.cp
    active = capacity > 0
    g = np.zeros_like(capacity)
    g[active] = -capacity[active] * np.expm1(-ua[active] / capacity[active])
    return float(g.sum()), float(capacity.sum()), float(ua.sum())


def evaluate(
    c: dict, velocities: np.ndarray, areas: np.ndarray, ambient_c: float
) -> dict[str, float]:
    g, capacity, ua = conductance(c, velocities, areas, ambient_c)
    cond = c["conditions"]
    if g <= 0:
        raise ValueError("Positive airflow required for finite required hot temperature")
    return {
        "ambient_c": ambient_c,
        "heat_rejection_w": g * (cond["hot_reference_c"] - ambient_c),
        "required_hot_c": ambient_c + cond["heat_duty_w"] / g,
        "required_approach_k": cond["heat_duty_w"] / g,
        "effectiveness": g / capacity,
        "conductance_w_k": g,
        "effective_ua_w_k": ua,
        "air_capacity_w_k": capacity,
    }


def counterflow(
    ua_w_k: float, c_hot_w_k: float, c_cold_w_k: float, hot_in_c: float, cold_in_c: float
) -> dict[str, float]:
    """Finite-capacity counterflow reference rig; not a crossflow radiator rating.

    Use as an idealized upper-performance comparison until radiator topology is
    characterized. C_r=1 limit handled analytically. Energy conserved exactly.
    """
    if (
        not all(math.isfinite(x) for x in (ua_w_k, c_hot_w_k, c_cold_w_k, hot_in_c, cold_in_c))
        or ua_w_k < 0
        or min(c_hot_w_k, c_cold_w_k) <= 0
        or hot_in_c < cold_in_c
    ):
        raise ValueError("Nonnegative UA, positive capacity rates and hot >= cold required")
    c_min, c_max = sorted((c_hot_w_k, c_cold_w_k))
    cr, ntu = c_min / c_max, ua_w_k / c_min
    if math.isclose(cr, 1.0):
        eps = ntu / (1 + ntu)
    else:
        exp = math.exp(-ntu * (1 - cr))
        eps = (1 - exp) / (1 - cr * exp)
    q = eps * c_min * (hot_in_c - cold_in_c)
    return {
        "heat_w": q,
        "effectiveness": eps,
        "hot_out_c": hot_in_c - q / c_hot_w_k,
        "cold_out_c": cold_in_c + q / c_cold_w_k,
    }


def crossflow_unmixed(
    ua_w_k: float, c_hot_w_k: float, c_cold_w_k: float, hot_in_c: float, cold_in_c: float
) -> dict[str, float]:
    """Common both-fluids-unmixed crossflow epsilon-NTU approximation.

    eps=1-exp[NTU^.22/Cr*(exp(-Cr*NTU^.78)-1)]. Appropriate only for
    unmixed single-pass radiator approximation; topology is a rig assumption.
    """
    # Reuse argument checks and the zero-UA limit.
    checked = counterflow(ua_w_k, c_hot_w_k, c_cold_w_k, hot_in_c, cold_in_c)
    if ua_w_k == 0:
        return checked
    c_min, c_max = sorted((c_hot_w_k, c_cold_w_k))
    cr, ntu = c_min / c_max, ua_w_k / c_min
    eps = -math.expm1(ntu**0.22 / cr * math.expm1(-cr * ntu**0.78))
    q = eps * c_min * (hot_in_c - cold_in_c)
    return {
        "heat_w": q,
        "effectiveness": eps,
        "hot_out_c": hot_in_c - q / c_hot_w_k,
        "cold_out_c": cold_in_c + q / c_cold_w_k,
    }
