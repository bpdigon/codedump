"""Bite engine: the pure multiplicative feeding-activity model (plan section 10.4).

Activity for a species under given conditions is the product of a handful of
independent factor functions, each returning roughly 0.0..2.0 around a neutral
1.0. The product is clamped to a sane ceiling. Everything here is pure: no I/O,
no ``blessed``, deterministic given inputs and an explicit ``random.Random``.
"""

from __future__ import annotations

import math
import random
from typing import Iterable

from .environment import EnvSnapshot

# Clamp on the final activity product so a stack of favorable factors can't
# explode the bite rate.
ACTIVITY_CEILING = 12.0
_EPS = 1e-9


# -- individual factor functions --------------------------------------------

def f_temp(species_cfg: dict, water_temp: float) -> float:
    """Piecewise-linear interpolation of the species' ``temp_curve``."""
    curve = species_cfg.get("temp_curve") or []
    if not curve:
        return 1.0
    # curve is a sorted list of [tempF, multiplier].
    if water_temp <= curve[0][0]:
        return float(curve[0][1])
    if water_temp >= curve[-1][0]:
        return float(curve[-1][1])
    for (t0, m0), (t1, m1) in zip(curve, curve[1:]):
        if t0 <= water_temp <= t1:
            span = t1 - t0
            if span <= 0:
                return float(m0)
            frac = (water_temp - t0) / span
            return float(m0 + (m1 - m0) * frac)
    return 1.0


def f_time(species_cfg: dict, phase: str) -> float:
    """Time-of-day (light phase) multiplier."""
    table = species_cfg.get("time") or {}
    return float(table.get(phase, 1.0))


def f_tide(species_cfg: dict, flow: str, strength: float) -> float:
    """Tide multiplier; strength scales the deviation from neutral.

    A stronger moving tide amplifies both the boost of a preferred flow and the
    penalty of a disliked one. Slack water ignores strength.
    """
    table = species_cfg.get("tide") or {}
    base = float(table.get(flow, 1.0))
    if flow == "slack":
        return base
    return 1.0 + (base - 1.0) * max(0.0, strength)


def f_pressure(species_cfg: dict, pressure_inhg: float, trend: str) -> float:
    """Barometric factor.

    Falling pressure (the golden pre-front window) fires fish up; the sharp
    bluebird high behind a front locks their jaws. Magnitude scales with the
    species' ``pressure_sensitivity``. Neutral (30.0 inHg, steady) => ~1.0.
    """
    sens = float(species_cfg.get("pressure_sensitivity", 1.0))
    trend_comp = {"falling": 0.45, "rising": -0.40, "steady": 0.0}.get(trend, 0.0)
    # Absolute-level nudge: low pressure helps, high pressure hurts.
    abs_comp = _clamp((30.0 - pressure_inhg) * 1.2, -0.5, 0.5)
    factor = 1.0 + sens * (trend_comp + 0.5 * abs_comp)
    return _clamp(factor, 0.3, 1.9)


def f_moon(species_cfg: dict, moon_phase: float) -> float:
    """Lunar factor: spring tides (new/full moon) boost feeding."""
    bonus = float(species_cfg.get("moon_bonus", 0.0))
    spring = 0.5 * (1.0 + math.cos(4.0 * math.pi * moon_phase))  # 0..1
    return 1.0 + bonus * (spring - 0.5) * 2.0  # neutral 1.0 at half-spring


def f_habitat(species_cfg: dict, habitat: str) -> float:
    """Habitat-preference multiplier for the tile the boat is anchored over."""
    table = species_cfg.get("habitat") or {}
    return float(table.get(habitat, 1.0))


def f_season(species_cfg: dict, season: str) -> float:
    """Seasonal presence/abundance multiplier."""
    table = species_cfg.get("season") or {}
    return float(table.get(season, 1.0))


# Exposed flats where a hard wind muddies the water and wrecks sight-fishing.
# Wind has little effect in sheltered channels/structure/mangrove/inlet, so the
# gale penalty is habitat-dependent (plan section 10.4 / 5.4).
_EXPOSED_FLATS = frozenset({"flat", "pothole", "open"})


def f_conditions(species_cfg: dict, env: EnvSnapshot, habitat: str = "") -> float:
    """Sky / wind fine-tuning: overcast and light chop help; a gale hurts.

    High wind muddies the *exposed flats* (grass flat, pothole, open water) and
    kills sight-fishing there, but barely dents the bite in sheltered
    channels/structure/mangrove/inlet. The cloud-cover bonus and glassy-calm
    low-light behaviour are habitat-independent.
    """
    factor = 1.0 + 0.15 * env.cloud
    if env.rain:
        factor *= 1.05
    if env.wind_speed > 18.0:
        over = env.wind_speed - 18.0
        if habitat in _EXPOSED_FLATS:
            factor *= max(0.6, 1.0 - over * 0.03)   # muddy, hard to sight-fish
        else:
            factor *= max(0.9, 1.0 - over * 0.006)  # sheltered: minor effect
    elif env.wind_speed < 2.0:
        factor *= 0.95  # glassy-calm slows the reaction bite
    return _clamp(factor, 0.5, 1.4)


def f_bait(species_cfg: dict, bait: str, bait_cfg: dict | None = None) -> float:
    """Species-specific effectiveness of the chosen bait/lure."""
    table = species_cfg.get("bait") or {}
    return float(table.get(bait, 1.0))


# -- aggregate model --------------------------------------------------------

def activity(
    species_key: str,
    species_cfg: dict,
    habitat: str,
    env: EnvSnapshot,
    bait: str,
    bait_cfg: dict | None = None,
) -> float:
    """Combined feeding activity for one species, clamped to the ceiling."""
    base = float(species_cfg.get("base", 1.0))
    product = (
        base
        * f_temp(species_cfg, env.water_temp)
        * f_time(species_cfg, env.phase)
        * f_tide(species_cfg, env.tide_flow, env.tide_strength)
        * f_pressure(species_cfg, env.pressure_inhg, env.pressure_trend)
        * f_moon(species_cfg, env.moon_phase)
        * f_habitat(species_cfg, habitat)
        * f_season(species_cfg, env.season)
        * f_conditions(species_cfg, env, habitat)
        * f_bait(species_cfg, bait, bait_cfg)
    )
    return _clamp(product, 0.0, ACTIVITY_CEILING)


def activity_all(
    species_cfg_map: dict[str, dict],
    habitat: str,
    env: EnvSnapshot,
    bait: str,
    bait_cfg: dict | None = None,
) -> dict[str, float]:
    """Activity for every species in ``species_cfg_map``."""
    return {
        key: activity(key, cfg, habitat, env, bait, bait_cfg)
        for key, cfg in species_cfg_map.items()
    }


def bite_outlook(
    species_cfg_map: dict[str, dict],
    habitat: str,
    env: EnvSnapshot,
    bait: str,
    bait_cfg: dict | None = None,
) -> int:
    """Coarse 0..5 dot readout of summed activity for the HUD."""
    total = sum(
        activity_all(species_cfg_map, habitat, env, bait, bait_cfg).values()
    )
    # Thresholds on the summed activity across the passed species set.
    thresholds = (0.5, 1.5, 3.0, 5.0, 8.0)
    dots = 0
    for th in thresholds:
        if total >= th:
            dots += 1
    return max(0, min(5, dots))


def resolve_bite(
    total_activity: float,
    dt_ticks: float,
    base_ttb: float,
    rng: random.Random,
) -> bool:
    """Poisson arrival test for a bite over ``dt_ticks`` in-game minutes.

    ``mean_ttb = base_ttb / total_activity`` is the expected minutes to a bite;
    the per-step probability is ``1 - exp(-dt_ticks / mean_ttb)``.
    """
    total = max(total_activity, _EPS)
    mean_ttb = base_ttb / total
    if mean_ttb <= _EPS:
        return True
    p = 1.0 - math.exp(-dt_ticks / mean_ttb)
    return rng.random() < p


def choose_species(activity_map: dict[str, float], rng: random.Random) -> str:
    """Pick a species weighted by activity. Falls back to uniform if all zero."""
    if not activity_map:
        raise ValueError("choose_species requires a non-empty activity map")
    keys = list(activity_map.keys())
    weights = [max(0.0, activity_map[k]) for k in keys]
    total = sum(weights)
    if total <= _EPS:
        return rng.choice(keys)
    roll = rng.random() * total
    acc = 0.0
    for key, w in zip(keys, weights):
        acc += w
        if roll <= acc:
            return key
    return keys[-1]


# -- helpers ----------------------------------------------------------------

def _clamp(x: float, lo: float, hi: float) -> float:
    return lo if x < lo else hi if x > hi else x
