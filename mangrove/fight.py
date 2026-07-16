"""The reel-in tug-of-war model (plan section 10.3), separate from its state.

Pure-ish and deterministic given an explicit ``random.Random``. The
:class:`FightState` drives it each tick with one of three actions
(``reel`` / ``give`` / ``idle``) and renders the meters; all the physics and
per-species personality live here so they are testable without a terminal.

Two coupled meters plus distance:
  * ``tension`` 0..1 — into the red too long and the line SNAPS.
  * ``stamina`` 0..1 — drain to 0 (and close the distance) to land the fish.
  * ``distance`` feet — reel to bring it to the boat.

Species personalities (from ``species.yaml`` ``fight`` block):
  * redfish  — bulldog: high stamina, forgiving tension, dogged runs.
  * snook    — structure cut-off: near mangrove/dock a timer counts down; pull
    it to open water before it reaches the roots or it breaks you off.
  * tarpon   — jumps: on a jump you must GIVE LINE in a short window or it
    throws the hook; huge stamina, low land rate.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

# Tension geometry.
RED_ZONE = 0.82          # tension at/above this is the danger (red) band.
SNAP_LIMIT_S = 1.9       # seconds allowed in the red before the line snaps.
LAND_DISTANCE = 2.0      # feet: close enough to swing aboard.


@dataclass
class FightResult:
    landed: bool
    reason: str           # "landed" | "snapped" | "threw_hook" | "broke_off"
    size_inches: float


class Fight:
    """Live state of a single fight with one hooked fish."""

    def __init__(
        self,
        species_key: str,
        species_cfg: dict,
        size_inches: float,
        rng: random.Random,
        near_structure: bool = False,
    ) -> None:
        self.species = species_key
        self.cfg = species_cfg
        self.size = float(size_inches)
        self.rng = rng
        self.near_structure = bool(near_structure)

        fight = species_cfg.get("fight", {}) or {}
        self.p_stamina = float(fight.get("stamina", 0.6))
        self.p_strength = float(fight.get("strength", 0.6))
        self.p_run_freq = float(fight.get("run_freq", 0.5))
        self.p_structure = float(fight.get("structure_seek", 0.2))
        self.p_jump = float(fight.get("jump", 0.0))

        # Size skews difficulty: a rare trophy fights much harder.
        size_cfg = species_cfg.get("size_inches", {}) or {}
        lo = float(size_cfg.get("min", 12))
        hi = float(size_cfg.get("max", 40))
        self.size_frac = 0.0 if hi <= lo else max(0.0, min(1.0, (self.size - lo) / (hi - lo)))

        # Derived meters.
        self.tension = 0.35
        self.stamina = 1.0
        self.distance = 24.0 + 46.0 * self.size_frac + 10.0 * self.p_stamina
        self._stamina_pool = 0.6 + 1.4 * self.p_stamina * (0.6 + self.size_frac)

        # Run / event scheduling.
        self._red_time = 0.0
        self._run_time = 0.0            # remaining seconds of an active run
        self._next_run = self._roll_next_run()
        self.event = ""                 # transient banner text for the UI
        self._event_time = 0.0
        self.jumping = False
        self._jump_grace = 0.0

        # Snook structure cut-off: a threat that must be pulled away from.
        self.structure_danger = self.near_structure and self.p_structure >= 0.5
        self._structure_timer = 6.5 if self.structure_danger else 0.0
        self._pulled_away = 0.0

        self.result: FightResult | None = None

    # -- scheduling helpers -------------------------------------------------

    def _roll_next_run(self) -> float:
        base = 4.0 - 2.2 * self.p_run_freq
        return max(1.2, self.rng.uniform(0.6, 1.4) * base)

    def _set_event(self, text: str, hold: float = 1.4) -> None:
        self.event = text
        self._event_time = hold

    # -- main step ----------------------------------------------------------

    def update(self, dt: float, action: str) -> None:
        """Advance one tick. ``action`` is ``"reel"``, ``"give"`` or ``"idle"``."""
        if self.result is not None:
            return
        if self._event_time > 0.0:
            self._event_time -= dt
            if self._event_time <= 0.0:
                self.event = ""

        self._update_runs(dt)

        # Base tension dynamics per action.
        strength = self.p_strength * (0.7 + 0.6 * self.size_frac)
        if action == "reel":
            self.tension += (0.55 + 0.7 * strength) * dt
            self.stamina -= (0.9 / self._stamina_pool) * dt
            close = (7.0 + 5.0 * (1.0 - self.tension)) * dt
            self.distance = max(0.0, self.distance - close)
            self._pulled_away += close
        elif action == "give":
            self.tension -= 1.15 * dt
            self.stamina = min(1.0, self.stamina + 0.045 * dt)
            self.distance += (3.0 + 5.0 * self.p_run_freq) * dt
        else:  # idle
            self.tension -= 0.5 * dt
            self.stamina = min(1.0, self.stamina + 0.012 * dt)
            self.distance += 1.0 * dt

        # Active run adds tension pressure and takes line — UNLESS you bow to
        # the fish by giving line, which relieves the surge.
        if self._run_time > 0.0:
            if action == "give":
                self.distance += (6.0 + 8.0 * self.p_run_freq) * dt
            else:
                self.tension += (0.75 + 0.8 * strength) * dt
                self.distance += (6.0 + 8.0 * self.p_run_freq) * dt

        self.tension = _clamp(self.tension, 0.0, 1.2)
        self.stamina = _clamp(self.stamina, 0.0, 1.0)

        self._update_jump(dt, action)
        self._update_structure(dt, action)
        self._check_end()

    # -- sub-systems --------------------------------------------------------

    def _update_runs(self, dt: float) -> None:
        if self._run_time > 0.0:
            self._run_time -= dt
            if self._run_time <= 0.0:
                self._run_time = 0.0
                self.jumping = False
                self._next_run = self._roll_next_run()
            return
        self._next_run -= dt
        if self._next_run <= 0.0 and self.stamina > 0.08:
            self._run_time = self.rng.uniform(1.0, 2.2)
            if self.p_jump > 0.5 and self.rng.random() < self.p_jump:
                self.jumping = True
                self._jump_grace = 0.55
                self._set_event("! JUMP — GIVE LINE ! ", self._run_time)
            else:
                self._set_event("~ it's running — ease off ~", self._run_time)

    def _update_jump(self, dt: float, action: str) -> None:
        if not self.jumping:
            return
        # During a jump you must bow to the fish (give line) or throw the hook.
        if action == "give":
            self._jump_grace = 0.55  # keep bowing, safe
        else:
            self._jump_grace -= dt
            if self._jump_grace <= 0.0:
                self.result = FightResult(False, "threw_hook", self.size)

    def _update_structure(self, dt: float, action: str) -> None:
        if not self.structure_danger:
            return
        # The snook bolts for the roots; pull it toward open water in time.
        if self._pulled_away >= 22.0 or self.distance <= 8.0:
            self.structure_danger = False
            self._set_event("pulled her out of the roots!", 1.2)
            return
        self._structure_timer -= dt
        if self._structure_timer <= 1.8:
            self._set_event("!! SNOOK DIVING FOR COVER — REEL !!", 0.4)
        if self._structure_timer <= 0.0:
            self.result = FightResult(False, "broke_off", self.size)

    def _check_end(self) -> None:
        if self.result is not None:
            return
        # Red-zone dwell -> snap is accumulated in tick_red() with the real dt;
        # do NOT also add to it here or the dwell is double-counted and the line
        # snaps ~25% sooner than SNAP_LIMIT_S intends.
        # Landing: worn out and at the boat.
        if self.stamina <= 0.0 and self.distance <= LAND_DISTANCE:
            self.result = FightResult(True, "landed", self.size)

    # The state calls this each fixed tick so red-dwell uses the real dt.
    def tick_red(self, dt: float) -> None:
        if self.result is not None:
            return
        if self.tension >= RED_ZONE:
            self._red_time += dt
            if self._red_time >= SNAP_LIMIT_S:
                self.result = FightResult(False, "snapped", self.size)
        else:
            self._red_time = max(0.0, self._red_time - dt * 1.5)

    # -- readouts -----------------------------------------------------------

    @property
    def in_red(self) -> bool:
        return self.tension >= RED_ZONE

    @property
    def done(self) -> bool:
        return self.result is not None

    @property
    def red_frac(self) -> float:
        return _clamp(self._red_time / SNAP_LIMIT_S, 0.0, 1.0)


def roll_size(species_cfg: dict, rng: random.Random) -> float:
    """Roll a length from the species' skewed distribution (rare trophies)."""
    s = species_cfg.get("size_inches", {}) or {}
    lo = float(s.get("min", 12))
    hi = float(s.get("max", 40))
    mode = float(s.get("mode", (lo + hi) / 2))
    mode = min(max(mode, lo + 1e-3), hi - 1e-3)
    try:
        val = rng.triangular(lo, hi, mode)
    except Exception:  # pragma: no cover - defensive
        val = rng.uniform(lo, hi)
    # A touch of extra skew toward the small side, keeping trophies rare.
    val = lo + (val - lo) ** 1.08 / (hi - lo) ** 0.08
    return round(_clamp(val, lo, hi), 1)


def weight_lbs(species_key: str, length_in: float) -> float:
    """Rough length->weight for the logbook (girth-agnostic estimate)."""
    coeff = {
        "snook": 0.9, "redfish": 1.1, "tarpon": 1.15, "seatrout": 0.7,
        "black_drum": 1.2, "ladyfish": 0.5, "jack_crevalle": 1.0,
    }.get(species_key, 0.9)
    return round(coeff * (length_in ** 3) / 1200.0, 1)


def _clamp(x: float, lo: float, hi: float) -> float:
    return lo if x < lo else hi if x > hi else x
