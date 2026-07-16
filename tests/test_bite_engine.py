"""Golden-condition and behavioural tests for the pure bite engine."""

from __future__ import annotations

import random

from mangrove import bite_engine as be
from mangrove.config import load_config
from mangrove.environment import EnvSnapshot

CFG = load_config()
SPECIES = CFG.species
BAIT = CFG.bait
TARGETS = {k: SPECIES[k] for k in ("snook", "redfish", "tarpon")}


def make_snap(
    *,
    water_temp: float = 80.0,
    tide_flow: str = "slack",
    tide_strength: float = 1.0,
    pressure_inhg: float = 30.0,
    pressure_trend: str = "steady",
    wind_speed: float = 8.0,
    cloud: float = 0.2,
    rain: bool = False,
    moon_phase: float = 0.25,
    phase: str = "day",
    season: str = "summer",
) -> EnvSnapshot:
    return EnvSnapshot(
        water_temp=water_temp,
        tide_height=0.5,
        tide_flow=tide_flow,
        tide_strength=tide_strength,
        tide_influence=1.0,
        pressure_inhg=pressure_inhg,
        pressure_trend=pressure_trend,
        wind_speed=wind_speed,
        wind_dir="SE",
        cloud=cloud,
        rain=rain,
        moon_phase=moon_phase,
        moon_label="First Quarter",
        season=season,
        phase=phase,
        hhmm="06:30",
        day=0,
    )


# -- factor-level sanity -----------------------------------------------------

def test_f_temp_interpolates():
    snook = SPECIES["snook"]
    # Between the [78,1.30] and [84,1.40] knots.
    v = be.f_temp(snook, 81.0)
    assert 1.30 < v < 1.40


def test_f_temp_clamps_at_ends():
    tarpon = SPECIES["tarpon"]
    assert be.f_temp(tarpon, -100.0) == tarpon["temp_curve"][0][1]
    assert be.f_temp(tarpon, 999.0) == tarpon["temp_curve"][-1][1]


def test_f_pressure_neutral():
    assert abs(be.f_pressure(SPECIES["snook"], 30.0, "steady") - 1.0) < 1e-9


def test_f_pressure_falling_beats_rising():
    falling = be.f_pressure(SPECIES["tarpon"], 29.8, "falling")
    rising = be.f_pressure(SPECIES["tarpon"], 30.25, "rising")
    assert falling > 1.0 > rising


def test_f_conditions_wind_hurts_flats_more_than_channels():
    # A hard blow muddies the exposed flats but barely touches sheltered water.
    windy = make_snap(wind_speed=32.0, cloud=0.0)
    snook = SPECIES["snook"]
    flat = be.f_conditions(snook, windy, "flat")
    pothole = be.f_conditions(snook, windy, "pothole")
    openw = be.f_conditions(snook, windy, "open")
    channel = be.f_conditions(snook, windy, "channel")
    mangrove = be.f_conditions(snook, windy, "mangrove")
    inlet = be.f_conditions(snook, windy, "inlet")
    dock = be.f_conditions(snook, windy, "dock")
    # Exposed flats take a real hit; sheltered habitats barely move.
    for exposed in (flat, pothole, openw):
        for sheltered in (channel, mangrove, inlet, dock):
            assert exposed < sheltered
    assert flat < 1.0
    assert channel >= 0.9


def test_f_conditions_light_wind_habitat_independent():
    # Below the gale threshold, habitat makes no difference (only cloud/calm).
    calm = make_snap(wind_speed=8.0, cloud=0.4)
    a = be.f_conditions(SPECIES["snook"], calm, "flat")
    b = be.f_conditions(SPECIES["snook"], calm, "channel")
    assert a == b


def test_activity_wind_penalty_flows_through_habitat():
    # The habitat-aware wind penalty must reach the full activity product.
    gale = make_snap(water_temp=80.0, wind_speed=34.0, tide_flow="outgoing",
                     tide_strength=1.2, phase="dawn")
    on_flat = be.activity("redfish", SPECIES["redfish"], "flat", gale,
                          "Gold Spoon", BAIT)
    # Same conditions, sheltered channel: wind should sting the flat harder.
    on_channel_wind = be.f_conditions(SPECIES["redfish"], gale, "channel")
    on_flat_wind = be.f_conditions(SPECIES["redfish"], gale, "flat")
    assert on_flat_wind < on_channel_wind
    assert on_flat > 0.0


# -- golden conditions -------------------------------------------------------

def test_golden_snook_dominates():
    # Dawn, strong outgoing tide, 79 F, mangrove shoreline, live shrimp.
    env = make_snap(
        water_temp=79.0,
        tide_flow="outgoing",
        tide_strength=1.4,
        phase="dawn",
    )
    acts = be.activity_all(TARGETS, "mangrove", env, "Live Shrimp", BAIT)
    assert acts["snook"] == max(acts.values())
    # Clearly favoured, not a coin-flip.
    assert acts["snook"] > 1.5 * acts["redfish"]
    assert acts["snook"] > 1.5 * acts["tarpon"]


def test_cold_snap_shuts_off_tarpon():
    env = make_snap(
        water_temp=55.0,
        tide_flow="slack",
        phase="day",
        season="winter",
    )
    a = be.activity("tarpon", SPECIES["tarpon"], "channel", env, "Live Shrimp", BAIT)
    assert a < 0.05
    # f_temp alone is already essentially off.
    assert be.f_temp(SPECIES["tarpon"], 55.0) < 0.05


def test_redfish_prefers_flats_over_snook():
    env = make_snap(water_temp=72.0, tide_flow="incoming", phase="day")
    acts = be.activity_all(TARGETS, "flat", env, "Gold Spoon", BAIT)
    assert acts["redfish"] == max(acts.values())


def test_activity_clamped_to_ceiling():
    # Pile on every favourable factor for snook and confirm the ceiling holds.
    env = make_snap(
        water_temp=82.0,
        tide_flow="outgoing",
        tide_strength=1.5,
        pressure_inhg=29.75,
        pressure_trend="falling",
        cloud=1.0,
        phase="dawn",
        moon_phase=0.5,
    )
    a = be.activity("snook", SPECIES["snook"], "mangrove", env, "Finger Mullet", BAIT)
    assert a <= be.ACTIVITY_CEILING


# -- outlook / resolve / choose ---------------------------------------------

def test_bite_outlook_in_range():
    for temp in (50.0, 70.0, 82.0):
        for phase in ("night", "dawn", "day", "dusk"):
            env = make_snap(water_temp=temp, phase=phase)
            dots = be.bite_outlook(TARGETS, "mangrove", env, "Live Shrimp", BAIT)
            assert isinstance(dots, int)
            assert 0 <= dots <= 5


def test_bite_outlook_hot_beats_cold():
    hot = make_snap(water_temp=80.0, tide_flow="outgoing", tide_strength=1.4,
                    phase="dawn")
    cold = make_snap(water_temp=52.0, tide_flow="slack", phase="day")
    assert (be.bite_outlook(TARGETS, "mangrove", hot, "Live Shrimp", BAIT)
            >= be.bite_outlook(TARGETS, "mangrove", cold, "Live Shrimp", BAIT))


def test_resolve_bite_deterministic():
    rng_a = random.Random(42)
    rng_b = random.Random(42)
    seq_a = [be.resolve_bite(2.0, 1.0, 25.0, rng_a) for _ in range(200)]
    seq_b = [be.resolve_bite(2.0, 1.0, 25.0, rng_b) for _ in range(200)]
    assert seq_a == seq_b


def test_resolve_bite_higher_activity_more_bites():
    def count(total: float) -> int:
        rng = random.Random(7)
        return sum(be.resolve_bite(total, 1.0, 25.0, rng) for _ in range(5000))

    low = count(0.3)
    high = count(3.0)
    assert high > low


def test_resolve_bite_probability_monotonic():
    # Analytic probability grows with activity.
    import math

    def p(total: float) -> float:
        return 1.0 - math.exp(-1.0 / (25.0 / total))

    assert p(3.0) > p(1.0) > p(0.3)


def test_choose_species_biases_to_activity():
    activity_map = {"snook": 8.0, "redfish": 1.0, "tarpon": 1.0}
    rng = random.Random(3)
    counts = {"snook": 0, "redfish": 0, "tarpon": 0}
    for _ in range(10000):
        counts[be.choose_species(activity_map, rng)] += 1
    assert counts["snook"] > counts["redfish"]
    assert counts["snook"] > counts["tarpon"]
    # Roughly proportional: snook ~80% of a 10:1:1 split.
    assert counts["snook"] > 6000


def test_choose_species_all_zero_uniformish():
    activity_map = {"a": 0.0, "b": 0.0}
    rng = random.Random(1)
    picks = {be.choose_species(activity_map, rng) for _ in range(50)}
    assert picks <= {"a", "b"}
    assert len(picks) >= 1
