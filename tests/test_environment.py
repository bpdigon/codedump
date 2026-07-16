"""Tests for the pure environment simulation."""

from __future__ import annotations

import math

from mangrove.clock import Clock
from mangrove.config import load_config
from mangrove.environment import Environment, EnvSnapshot, moon_label

WEATHER = load_config().weather


def _make_env(seed: int = 1234, season: str = "summer") -> tuple[Clock, Environment]:
    clock = Clock(time_scale_real_min_per_day=12.0, start_game_minutes=5 * 60)
    env = Environment(clock, WEATHER, seed=seed, season=season)
    return clock, env


def _series(steps: int, dt: float, seed: int = 1234, season: str = "summer",
            tide_influence: float = 1.0) -> list[EnvSnapshot]:
    clock, env = _make_env(seed=seed, season=season)
    out = []
    for _ in range(steps):
        env.update(dt)
        out.append(env.snapshot(tide_influence=tide_influence))
        clock.update(dt)
    return out


def test_tide_bounded_and_periodic():
    # Sample a couple of tide cycles at fine resolution.
    snaps = _series(steps=800, dt=1.0)  # ~ many game-minutes per step
    heights = [s.tide_height for s in snaps]
    assert all(0.0 <= h <= 1.0 for h in heights)
    # Height should span most of the 0..1 range over multiple cycles.
    assert min(heights) < 0.1
    assert max(heights) > 0.9


def test_tide_periodicity_by_time():
    # The tide is a pure function of game-minutes with period ~6 game-hours.
    clock, env = _make_env()
    period_min = 6.0 * 60.0
    h0, _ = env._tide(1000.0)
    h1, _ = env._tide(1000.0 + period_min)
    assert math.isclose(h0, h1, abs_tol=1e-6)


def test_tide_flow_transitions_exist():
    snaps = _series(steps=800, dt=1.0)
    flows = {s.tide_flow for s in snaps}
    assert {"incoming", "outgoing", "slack"} <= flows


def test_tide_strength_scaled_by_influence():
    strong = _series(steps=1, dt=0.0, tide_influence=1.0)[0]
    weak = _series(steps=1, dt=0.0, tide_influence=0.1)[0]
    assert strong.tide_strength > weak.tide_strength
    assert 0.5 <= strong.tide_strength <= 1.6


def test_front_drives_pressure_down_then_up():
    # Step far enough (in game time) to capture a full frontal passage.
    # At 12 real-min/day, 1 real-second == 2 game-minutes.
    clock, env = _make_env(seed=7)
    dt = 1.0
    pressures = []
    for _ in range(2600):  # ~5200 game-minutes ~ 86 game-hours
        env.update(dt)
        pressures.append(env.snapshot().pressure_inhg)
        clock.update(dt)

    lo_idx = min(range(len(pressures)), key=lambda i: pressures[i])
    # A real trough well below baseline occurred (the golden fall).
    assert pressures[lo_idx] < 29.85
    # Pressure recovered sharply to a bluebird high afterward.
    later = max(pressures[lo_idx:])
    assert later > 30.15
    # And the recovery came after the trough, not before.
    assert pressures.index(later) > lo_idx


def test_pressure_trend_labels():
    clock, env = _make_env(seed=7)
    dt = 1.0
    trends = set()
    for _ in range(2600):
        env.update(dt)
        trends.add(env.snapshot().pressure_trend)
        clock.update(dt)
    assert {"falling", "rising", "steady"} <= trends


def test_temp_within_sane_band_all_seasons():
    for season in ("summer", "spring", "fall", "winter"):
        snaps = _series(steps=500, dt=1.0, season=season)
        temps = [s.water_temp for s in snaps]
        assert all(40.0 <= t <= 100.0 for t in temps), (
            season, min(temps), max(temps),
        )


def test_moon_phase_advances_and_bounded():
    snaps = _series(steps=500, dt=1.0)
    phases = [s.moon_phase for s in snaps]
    assert all(0.0 <= p < 1.0 for p in phases)
    assert phases[-1] != phases[0]
    assert moon_label(0.0) == "New"
    assert moon_label(0.5) == "Full"


def test_snapshot_fields_present():
    snap = _series(steps=1, dt=0.0)[0]
    for field in (
        "water_temp", "tide_height", "tide_flow", "tide_strength",
        "tide_influence", "pressure_inhg", "pressure_trend", "wind_speed",
        "wind_dir", "cloud", "rain", "moon_phase", "moon_label", "season",
        "phase", "hhmm", "day",
    ):
        assert hasattr(snap, field), field
    assert snap.tide_flow in {"incoming", "outgoing", "slack"}
    assert snap.pressure_trend in {"falling", "steady", "rising"}


def test_determinism_same_seed_identical_snapshots():
    a = _series(steps=400, dt=1.0, seed=99)
    b = _series(steps=400, dt=1.0, seed=99)
    assert a == b


def test_different_seed_differs():
    a = _series(steps=400, dt=1.0, seed=1)
    b = _series(steps=400, dt=1.0, seed=2)
    assert a != b
