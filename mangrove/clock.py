"""Game clock: maps real elapsed seconds to accelerated in-game time.

Pure and I/O-free. Deterministic given the same sequence of ``update`` calls.
"""

from __future__ import annotations

MINUTES_PER_DAY = 24 * 60


class Clock:
    """Tracks in-game time, advancing far faster than wall-clock time.

    A full in-game day is compressed into ``time_scale_real_min_per_day`` real
    minutes.
    """

    def __init__(
        self,
        time_scale_real_min_per_day: float,
        start_game_minutes: float = 5 * 60,
    ) -> None:
        if time_scale_real_min_per_day <= 0:
            raise ValueError("time_scale_real_min_per_day must be positive")
        self.time_scale_real_min_per_day = float(time_scale_real_min_per_day)
        # In-game minutes advanced per real second.
        real_seconds_per_day = self.time_scale_real_min_per_day * 60.0
        self._game_min_per_real_sec = MINUTES_PER_DAY / real_seconds_per_day
        self.game_minutes: float = float(start_game_minutes)

    def update(self, dt_real_seconds: float) -> None:
        """Advance the in-game clock by ``dt_real_seconds`` of real time."""
        self.game_minutes += dt_real_seconds * self._game_min_per_real_sec

    # -- derived read-only properties ---------------------------------------

    @property
    def day(self) -> int:
        """0-based in-game day index."""
        return int(self.game_minutes // MINUTES_PER_DAY)

    @property
    def _minutes_in_day(self) -> float:
        return self.game_minutes % MINUTES_PER_DAY

    @property
    def hour(self) -> int:
        return int(self._minutes_in_day // 60)

    @property
    def minute(self) -> int:
        return int(self._minutes_in_day % 60)

    @property
    def time_of_day_frac(self) -> float:
        """Fraction through the current day, 0.0 at midnight, ~1.0 at 23:59."""
        return self._minutes_in_day / MINUTES_PER_DAY

    @property
    def phase(self) -> str:
        """Coarse light phase.

        Boundaries: night 20:00-05:00, dawn 05:00-08:00, day 08:00-17:00,
        dusk 17:00-20:00.
        """
        h = self._minutes_in_day / 60.0
        if 5.0 <= h < 8.0:
            return "dawn"
        if 8.0 <= h < 17.0:
            return "day"
        if 17.0 <= h < 20.0:
            return "dusk"
        return "night"

    def hhmm(self) -> str:
        """Return the time as a zero-padded ``HH:MM`` string."""
        return f"{self.hour:02d}:{self.minute:02d}"

    def __repr__(self) -> str:  # pragma: no cover - debug aid
        return f"Clock(day={self.day}, {self.hhmm()}, phase={self.phase})"
