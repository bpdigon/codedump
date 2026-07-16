"""Fishing mode: the side-on rod scene, bait select, bite telegraph & hookset."""

from __future__ import annotations

from ..game import State
from .. import art, ui
from ..bite_engine import activity_all, choose_species, resolve_bite, bite_outlook
from ..fight import roll_size

# Hookset window per species (seconds): fast fish give a snappier window.
_HOOKSET_BASE = 0.9
_NIBBLE_S = 0.35   # telegraph lead-in before the window opens
_SPOOK_ON_MISS = 0.3

_HABITAT_NAME = {
    "flat": "Grass Flat", "oyster": "Oyster Bar", "mangrove": "Mangrove",
    "channel": "Channel", "inlet": "Inlet", "pothole": "Pothole",
    "open": "Open Water", "dock": "Dock", "island_point": "Spoil Island",
    "": "Open Water",
}

_TELEGRAPH = {
    "tarpon": "a huge boil erupts —",
    "snook": "a sharp THUMP —",
    "redfish": "a heavy steady load —",
    "seatrout": "a soft tap —",
    "ladyfish": "a frantic rattle —",
    "black_drum": "a slow mush —",
    "jack_crevalle": "a savage yank —",
}


class FishingState(State):
    def __init__(self, game, habitat: str, tile: tuple[int, int]) -> None:
        super().__init__(game)
        self.habitat = habitat
        self.tile = tile
        self.mode = "waiting"        # waiting | nibble | window | resolved
        self.hooked_species: str | None = None
        self._last_gm = 0.0
        self._timer = 0.0            # seconds within the current nibble/window
        self._window = _HOOKSET_BASE
        self._status = "Waiting on a bite..."
        self._rod_tip = "(steady)"
        self._activity: dict[str, float] = {}
        self._snap = None

    def on_enter(self) -> None:
        self._last_gm = self.game.clock.game_minutes
        self._snap = self.game.snapshot()

    # -- input --------------------------------------------------------------

    def handle_input(self, keys: list[str]) -> None:
        for key in keys:
            if key in "12345":
                self._select_bait(int(key) - 1)
            elif key == "space":
                self._on_space()
            elif key in ("r", "esc"):
                self._leave()
            elif key == "g":
                from .guide import GuideState
                self.game.push(GuideState(self.game, tab=0))

    def _select_bait(self, idx: int) -> None:
        order = self.game.bait_order
        if 0 <= idx < len(order):
            self.game.current_bait = order[idx]
            self._flash(f"Tied on {order[idx]}.")

    def _on_space(self) -> None:
        if self.mode == "nibble":
            # Struck too early — pulled it from the fish's mouth.
            self._miss("Too early — you pulled it away!")
        elif self.mode == "window":
            self._hookset()
        # otherwise ignore (nothing to set)

    def _leave(self) -> None:
        self.game.boat.anchored = False
        self.game.pop()  # back to navigation

    def _flash(self, text: str) -> None:
        self._status = text

    # -- update -------------------------------------------------------------

    def update(self, dt: float) -> None:
        self._snap = self.game.snapshot()
        gm = self.game.clock.game_minutes
        dt_ticks = max(0.0, gm - self._last_gm)
        self._last_gm = gm

        if self.mode == "waiting":
            self._roll_bite(dt_ticks)
        elif self.mode == "nibble":
            self._timer += dt
            self._rod_tip = "(nibble...)"
            if self._timer >= _NIBBLE_S:
                self.mode = "window"
                self._timer = 0.0
                self._rod_tip = "(TAP TAP!)"
        elif self.mode == "window":
            self._timer += dt
            if self._timer >= self._window:
                self._miss("Too slow — it dropped the bait.")

    def _roll_bite(self, dt_ticks: float) -> None:
        env = self._snap
        self._activity = activity_all(
            self.game.species_cfg, self.habitat, env,
            self.game.current_bait, self.game.bait_cfg,
        )
        total = sum(self._activity.values())
        if self.game.boat.spooked:
            total *= 0.3
        if total <= 0 or dt_ticks <= 0:
            return
        if resolve_bite(total, dt_ticks, self.game.base_ttb, self.game.rng):
            self._trigger_bite()

    def _trigger_bite(self) -> None:
        species = choose_species(self._activity, self.game.rng)
        self.hooked_species = species
        self.mode = "nibble"
        self._timer = 0.0
        # Species-dependent hookset window (400-900 ms).
        run_freq = float(
            self.game.species_cfg.get(species, {}).get("fight", {}).get("run_freq", 0.5)
        )
        self._window = max(0.4, _HOOKSET_BASE - 0.5 * run_freq)
        self._status = f"{_TELEGRAPH.get(species, 'a bite —')} SET THE HOOK!"
        self.game.renderer.bell()

    def _hookset(self) -> None:
        species = self.hooked_species
        cfg = self.game.species_cfg.get(species, {})
        size = roll_size(cfg, self.game.rng)
        near_structure = self.habitat in ("mangrove", "dock")
        from .fight import FightState
        self.mode = "waiting"
        self._rod_tip = "(steady)"
        self._status = "Hooked up! Hang on!"
        self.game.push(
            FightState(self.game, species, size, near_structure=near_structure,
                       habitat=self.habitat)
        )

    def _miss(self, why: str) -> None:
        self.mode = "waiting"
        self._rod_tip = "(steady)"
        self.hooked_species = None
        self._timer = 0.0
        if self.game.rng.random() < _SPOOK_ON_MISS:
            self.game.boat.spook_ticks = 120
            why += " The spot went quiet."
        self._status = why

    # -- render -------------------------------------------------------------

    def render(self, r) -> None:
        w, h = r.size
        env = self._snap
        r.clear(ui.WHITE, ui.NAVY)
        spot = _HABITAT_NAME.get(self.habitat, "Water")
        landmark = self.game.world.nearest_landmark(*self.tile)
        title = f"MANGROVE MADNESS — anchored at {spot} ({landmark})"
        r.put(ui.center(title, w), 1, title, ui.GOLD, ui.NAVY)

        outlook = bite_outlook(
            self.game.species_cfg, self.habitat, env,
            self.game.current_bait, self.game.bait_cfg,
        )
        cond = (
            f"Temp {env.water_temp:.0f}°F   {ui.tide_arrow(env.tide_flow)} "
            f"({ui.strength_word(env.tide_strength)})   "
            f"Baro {env.pressure_inhg:.2f} {ui.trend_arrow(env.pressure_trend)}   "
            f"{env.phase.title()}   Bite outlook {ui.dots(outlook)}"
        )
        r.put(ui.center(cond, w), 2, cond, ui.SILVER, ui.NAVY)

        # Rod, drawn from the top-left down to the waterline.
        rod = art.sprite("rod")
        rod_x = max(6, w // 6)
        rod_y = 5
        for i, line in enumerate(rod):
            r.put(rod_x, rod_y + i, line, ui.SAND, ui.NAVY)
        r.put(rod_x + 24, rod_y + 1, f"rod tip: {self._rod_tip}",
              ui.YELLOW if self.mode != "waiting" else ui.DIM, ui.NAVY)

        waterline = rod_y + len(rod) + 1
        water_fg = ui.phase_water_fg(env.phase)
        r.put(0, waterline, "~" * w, water_fg, ui.NAVY)
        # The line dropping into the water.
        line_x = rod_x + 21
        for yy in range(rod_y + len(rod), h - 4):
            ch = "|"
            r.put_cell(line_x, yy, ch, ui.GREY, ui.DKBLUE if yy > waterline else ui.NAVY)
        # Simple wave shimmer below the surface.
        for yy in range(waterline + 1, h - 4):
            row = "".join("~" if (x + yy) % 6 == 0 and x != line_x else " "
                          for x in range(w))
            r.put(0, yy, row, water_fg, ui.DKBLUE)
            r.put_cell(line_x, yy, "|", ui.GREY, ui.DKBLUE)

        # Status banner.
        status_y = h - 3
        status_color = ui.YELLOW if self.mode in ("nibble", "window") else ui.WHITE
        if self.mode == "window":
            status_color = ui.RED
        r.put(ui.center(self._status, w), status_y, self._status, status_color, ui.NAVY)

        # Controls.
        baits = " ".join(
            f"[{i+1}]{name}" + ("*" if name == self.game.current_bait else "")
            for i, name in enumerate(self.game.bait_order)
        )
        r.put(2, h - 2, baits[: w - 2], ui.CYAN, ui.NAVY)
        ctl = "[1-5] bait   [Space] set hook   [R] reel up / leave   [G] guide"
        r.put(2, h - 1, ctl[: w - 2], ui.DIM, ui.NAVY)
