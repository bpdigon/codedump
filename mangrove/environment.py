"""Environmental simulation: tide, barometric fronts, temperature, wind, moon.

Pure and I/O-free (no ``blessed``, no printing, no file access). Every quantity
is a deterministic function of the :class:`~mangrove.clock.Clock` time plus a
seeded RNG used only for scheduling stochastic frontal systems. Two environments
built with the same seed and stepped identically produce identical snapshots.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass

from .clock import Clock

MINUTES_PER_DAY = 24 * 60


@dataclass(frozen=True)
class EnvSnapshot:
    """Immutable snapshot of all environmental state at one instant.

    Consumed by :mod:`mangrove.bite_engine` and the HUD. All fields are plain
    values so the snapshot is hashable and cheaply comparable (used for
    determinism tests).
    """

    water_temp: float           # degrees F
    tide_height: float          # 0..1
    tide_flow: str              # incoming | outgoing | slack
    tide_strength: float        # ~0.7..1.5, already scaled by tide_influence
    tide_influence: float       # 0..1 local coupling to the ocean
    pressure_inhg: float        # inches of mercury
    pressure_trend: str         # falling | steady | rising
    wind_speed: float           # knots
    wind_dir: str               # compass point
    cloud: float                # 0..1 sky cover
    rain: bool
    moon_phase: float           # 0..1 (0/1 new, 0.5 full)
    moon_label: str
    season: str
    phase: str                  # copied from clock
    hhmm: str
    day: int


# Front lifecycle segments computed lazily as game time advances.
@dataclass
class _Front:
    start: float        # game-minute the fall begins
    fall_dur: float     # minutes of falling pressure (golden window)
    rise_dur: float     # minutes of sharp rise (frontal passage)
    high_dur: float     # minutes of decaying bluebird high (lockjaw)
    low: float          # trough pressure (inHg)
    high: float         # crest pressure (inHg)

    @property
    def end(self) -> float:
        return self.start + self.fall_dur + self.rise_dur + self.high_dur


class Environment:
    """Advancing model of the fishery's physical conditions."""

    def __init__(
        self,
        clock: Clock,
        weather_cfg: dict,
        seed: int,
        season: str = "summer",
    ) -> None:
        self.clock = clock
        self.cfg = weather_cfg or {}
        self.season = season
        self._rng = random.Random(seed)

        # Random per-seed phase offsets so worlds don't all share one tide/sky.
        self._tide_phase = self._rng.uniform(0.0, 2.0 * math.pi)
        self._drift_phase = self._rng.uniform(0.0, 2.0 * math.pi)
        self._wind_phase = self._rng.uniform(0.0, 2.0 * math.pi)
        self._cloud_phase = self._rng.uniform(0.0, 2.0 * math.pi)
        self._wind_dir_seed = self._rng.random()

        # Frontal systems, scheduled lazily and monotonically.
        self._fronts: list[_Front] = []
        self._schedule_horizon: float = 0.0

        # Config-derived constants -----------------------------------------
        tide_cfg = self.cfg.get("tide", {})
        self._tide_period_min = float(tide_cfg.get("period_hours", 6.0)) * 60.0
        self._slack_threshold = float(tide_cfg.get("slack_threshold", 0.18))
        self._strength_min = float(tide_cfg.get("strength_min", 0.7))
        self._strength_max = float(tide_cfg.get("strength_max", 1.5))

        p_cfg = self.cfg.get("pressure", {})
        self._p_base = float(p_cfg.get("baseline", 30.0))
        self._p_drift = float(p_cfg.get("drift_amplitude", 0.06))
        self._trend_eps = float(p_cfg.get("trend_epsilon", 0.01))
        self._front_cfg = p_cfg.get("fronts", {})

        wt_cfg = self.cfg.get("water_temp", {})
        self._temp_baselines = wt_cfg.get("season_baseline", {})
        self._diurnal_swing = float(wt_cfg.get("diurnal_swing", 3.0))
        self._cloud_cooling = float(wt_cfg.get("cloud_cooling", 1.5))
        self._front_cooling = float(wt_cfg.get("front_cooling", 2.5))

        w_cfg = self.cfg.get("wind", {})
        self._wind_min = float(w_cfg.get("speed_min", 3.0))
        self._wind_max = float(w_cfg.get("speed_max", 16.0))
        self._wind_gust = float(w_cfg.get("front_gust", 12.0))
        self._wind_dirs = list(
            w_cfg.get("directions", ["N", "NE", "E", "SE", "S", "SW", "W", "NW"])
        )

        c_cfg = self.cfg.get("cloud", {})
        self._cloud_fair = float(c_cfg.get("fair_max", 0.35))
        self._cloud_front = float(c_cfg.get("front_min", 0.6))
        self._rain_chance = float(self.cfg.get("rain", {}).get("front_chance", 0.6))

        m_cfg = self.cfg.get("moon", {})
        self._synodic_min = float(m_cfg.get("synodic_days", 29.53)) * MINUTES_PER_DAY
        self._moon_start = float(m_cfg.get("start_phase", 0.0))

        # Prime the schedule a little ahead of the starting time.
        self._ensure_fronts(self.clock.game_minutes + self._tide_period_min)

    # -- stepping -----------------------------------------------------------

    def update(self, dt_real_seconds: float) -> None:
        """Advance environmental scheduling to the clock's current time.

        The clock itself is advanced by the game loop; here we only make sure
        stochastic frontal systems are scheduled up to (and a bit beyond) now.
        """
        self._ensure_fronts(self.clock.game_minutes + self._tide_period_min)

    # -- frontal scheduling -------------------------------------------------

    def _ensure_fronts(self, until: float) -> None:
        """Lazily schedule frontal systems so at least one covers ``until``."""
        fc = self._front_cfg
        first_lo, first_hi = fc.get("first_after_hours", [8, 20])
        int_lo, int_hi = fc.get("interval_hours", [24, 72])
        fall_lo, fall_hi = fc.get("fall_hours", [5, 10])
        rise_lo, rise_hi = fc.get("rise_hours", [2, 4])
        high_lo, high_hi = fc.get("high_decay_hours", [12, 48])
        low_p = float(fc.get("low_inhg", 29.72))
        high_p = float(fc.get("high_inhg", 30.28))

        while self._schedule_horizon < until:
            if not self._fronts:
                start = self.clock.game_minutes + self._rng.uniform(
                    first_lo * 60.0, first_hi * 60.0
                )
            else:
                start = self._fronts[-1].end + self._rng.uniform(
                    int_lo * 60.0, int_hi * 60.0
                )
            front = _Front(
                start=start,
                fall_dur=self._rng.uniform(fall_lo * 60.0, fall_hi * 60.0),
                rise_dur=self._rng.uniform(rise_lo * 60.0, rise_hi * 60.0),
                high_dur=self._rng.uniform(high_lo * 60.0, high_hi * 60.0),
                low=low_p,
                high=high_p,
            )
            self._fronts.append(front)
            self._schedule_horizon = front.end

    def _active_front(self, gm: float) -> _Front | None:
        for front in self._fronts:
            if front.start <= gm < front.end:
                return front
        return None

    # -- pure field functions (deterministic in game-minutes) ---------------

    def _base_pressure(self, gm: float) -> float:
        """Fair-weather pressure wander inside the band."""
        return self._p_base + self._p_drift * math.sin(
            gm / 620.0 + self._drift_phase
        )

    def pressure_at(self, gm: float) -> float:
        """Pressure (inHg) at game-minute ``gm`` including any active front."""
        front = self._active_front(gm)
        if front is None:
            return self._base_pressure(gm)

        t = gm - front.start
        base = self._base_pressure(front.start)
        if t < front.fall_dur:
            # Smooth fall from base to trough (golden feeding window).
            frac = t / front.fall_dur
            return base + (front.low - base) * _smoothstep(frac)
        t -= front.fall_dur
        if t < front.rise_dur:
            # Sharp rise from trough to the bluebird crest.
            frac = t / front.rise_dur
            return front.low + (front.high - front.low) * _smoothstep(frac)
        t -= front.rise_dur
        # Slow decay of the high back toward baseline (lockjaw hangover).
        frac = min(1.0, t / front.high_dur)
        end_base = self._base_pressure(front.end)
        return front.high + (end_base - front.high) * _smoothstep(frac)

    def _pressure_trend(self, gm: float) -> str:
        """Classify the pressure trend using a symmetric sample window."""
        window = 30.0  # game-minutes each side
        before = self.pressure_at(max(0.0, gm - window))
        after = self.pressure_at(gm + window)
        delta = after - before
        if delta <= -self._trend_eps:
            return "falling"
        if delta >= self._trend_eps:
            return "rising"
        return "steady"

    def _tide(self, gm: float) -> tuple[float, float]:
        """Return (height 0..1, derivative) of the tide at ``gm``."""
        omega = 2.0 * math.pi / self._tide_period_min
        angle = omega * gm + self._tide_phase
        height = 0.5 * (1.0 + math.sin(angle))
        deriv = math.cos(angle)  # normalized derivative sign/magnitude
        return height, deriv

    def _tide_flow(self, deriv: float) -> str:
        if abs(deriv) < self._slack_threshold:
            return "slack"
        return "incoming" if deriv > 0 else "outgoing"

    def _spring_factor(self, moon_phase: float) -> float:
        """0..1 spring-tide strength: peaks at new (0/1) and full (0.5) moon."""
        return 0.5 * (1.0 + math.cos(4.0 * math.pi * moon_phase))

    def _moon_phase(self, gm: float) -> float:
        return (gm / self._synodic_min + self._moon_start) % 1.0

    def _water_temp(self, gm: float, cloud: float, front: _Front | None) -> float:
        baseline = float(self._temp_baselines.get(self.season, 75.0))
        frac = (gm % MINUTES_PER_DAY) / MINUTES_PER_DAY
        # Warmest ~15:00 (frac 0.625), coolest ~03:00.
        diurnal = self._diurnal_swing * math.cos(2.0 * math.pi * (frac - 0.625))
        offset = -self._cloud_cooling * cloud
        if front is not None:
            # Extra cooling once the front has passed (rain-cooled water).
            t = gm - front.start
            if t >= front.fall_dur:
                offset -= self._front_cooling
        return baseline + diurnal + offset

    def _cloud(self, gm: float, front: _Front | None) -> float:
        base = 0.5 * self._cloud_fair * (
            1.0 + math.sin(gm / 430.0 + self._cloud_phase)
        )
        if front is None:
            return _clamp(base, 0.0, self._cloud_fair)
        t = gm - front.start
        passage = front.fall_dur + front.rise_dur
        if t < passage:
            # Build to heavy overcast through the passage.
            frac = t / max(1e-6, passage)
            return _clamp(
                self._cloud_front + (1.0 - self._cloud_front) * frac, 0.0, 1.0
            )
        # Clearing to bluebird skies behind the front.
        frac = min(1.0, (t - passage) / max(1e-6, front.high_dur))
        return _clamp(self._cloud_front * (1.0 - frac), 0.0, 1.0)

    def _rain(self, gm: float, front: _Front | None) -> bool:
        if front is None:
            return False
        t = gm - front.start
        passage_start = front.fall_dur * 0.6
        passage_end = front.fall_dur + front.rise_dur
        if passage_start <= t < passage_end:
            # Deterministic per-front rain decision keyed off the front start.
            r = random.Random(int(front.start * 1000)).random()
            return r < self._rain_chance
        return False

    def _wind(self, gm: float, front: _Front | None) -> tuple[float, str]:
        base = self._wind_min + 0.5 * (self._wind_max - self._wind_min) * (
            1.0 + math.sin(gm / 350.0 + self._wind_phase)
        )
        speed = base
        if front is not None:
            t = gm - front.start
            passage = front.fall_dur + front.rise_dur
            if t < passage:
                gust = self._wind_gust * (t / max(1e-6, passage))
                speed += gust
        speed = _clamp(speed, 0.0, self._wind_max + self._wind_gust)

        # Wind direction clocks slowly; fronts swing it toward NW behind them.
        idx = int((gm / (self._tide_period_min * 4.0) + self._wind_dir_seed
                   * len(self._wind_dirs))) % len(self._wind_dirs)
        if front is not None and (gm - front.start) >= front.fall_dur:
            idx = self._wind_dirs.index("NW") if "NW" in self._wind_dirs else idx
        return speed, self._wind_dirs[idx]

    # -- public snapshot ----------------------------------------------------

    def snapshot(self, tide_influence: float = 1.0) -> EnvSnapshot:
        """Build an immutable :class:`EnvSnapshot` for the current instant."""
        gm = self.clock.game_minutes
        self._ensure_fronts(gm + 2.0 * self._tide_period_min)
        front = self._active_front(gm)

        height, deriv = self._tide(gm)
        flow = self._tide_flow(deriv)

        moon_phase = self._moon_phase(gm)
        spring = self._spring_factor(moon_phase)
        strength_base = self._strength_min + (
            self._strength_max - self._strength_min
        ) * spring
        ti = _clamp(tide_influence, 0.0, 1.0)
        tide_strength = strength_base * (0.4 + 0.6 * ti)

        cloud = self._cloud(gm, front)
        rain = self._rain(gm, front)
        wind_speed, wind_dir = self._wind(gm, front)
        water_temp = self._water_temp(gm, cloud, front)
        pressure = self.pressure_at(gm)
        trend = self._pressure_trend(gm)

        return EnvSnapshot(
            water_temp=water_temp,
            tide_height=height,
            tide_flow=flow,
            tide_strength=tide_strength,
            tide_influence=ti,
            pressure_inhg=pressure,
            pressure_trend=trend,
            wind_speed=wind_speed,
            wind_dir=wind_dir,
            cloud=cloud,
            rain=rain,
            moon_phase=moon_phase,
            moon_label=moon_label(moon_phase),
            season=self.season,
            phase=self.clock.phase,
            hhmm=self.clock.hhmm(),
            day=self.clock.day,
        )


# -- module helpers ---------------------------------------------------------

def _clamp(x: float, lo: float, hi: float) -> float:
    return lo if x < lo else hi if x > hi else x


def _smoothstep(x: float) -> float:
    """Classic smoothstep easing on [0, 1]."""
    x = _clamp(x, 0.0, 1.0)
    return x * x * (3.0 - 2.0 * x)


_MOON_LABELS = [
    (0.0, "New"),
    (0.125, "Waxing Crescent"),
    (0.25, "First Quarter"),
    (0.375, "Waxing Gibbous"),
    (0.5, "Full"),
    (0.625, "Waning Gibbous"),
    (0.75, "Last Quarter"),
    (0.875, "Waning Crescent"),
]


def moon_label(phase: float) -> str:
    """Human-readable lunar phase label for a 0..1 phase value."""
    phase = phase % 1.0
    best = "New"
    best_d = 2.0
    for center, name in _MOON_LABELS:
        d = min(abs(phase - center), 1.0 - abs(phase - center))
        if d < best_d:
            best_d = d
            best = name
    return best
