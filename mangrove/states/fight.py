"""Fight mode: the reel-in tug-of-war UI driving the pure Fight model."""

from __future__ import annotations

from ..game import State
from .. import art, ui
from ..fight import Fight, weight_lbs

_DISPLAY = {
    "snook": "SNOOK", "redfish": "REDFISH", "tarpon": "TARPON",
    "seatrout": "SEATROUT", "black_drum": "BLACK DRUM",
    "ladyfish": "LADYFISH", "jack_crevalle": "JACK CREVALLE",
}


class FightState(State):
    def __init__(self, game, species: str, size: float,
                 near_structure: bool = False, habitat: str = "open") -> None:
        super().__init__(game)
        self.species = species
        self.size = size
        self.habitat = habitat
        self.fight = Fight(
            species, game.species_cfg.get(species, {}), size, game.rng,
            near_structure=near_structure,
        )
        self._action = "idle"
        self._max_distance = max(1.0, self.fight.distance)

    def handle_input(self, keys: list[str]) -> None:
        if "esc" in keys:
            from .pause import PauseState
            self.game.push(PauseState(self.game))
            return
        if "space" in keys:
            self._action = "reel"
        elif "down" in keys or "s" in keys:
            self._action = "give"
        else:
            self._action = "idle"

    def update(self, dt: float) -> None:
        if self.fight.done:
            return
        self.fight.update(dt, self._action)
        self.fight.tick_red(dt)
        if self.fight.done:
            self._resolve()

    def _resolve(self) -> None:
        res = self.fight.result
        if res is None:
            return
        if res.landed:
            self._land()
        else:
            self._lose(res.reason)

    def _land(self) -> None:
        env = self.game.snapshot()
        length = round(self.size, 1)
        entry = {
            "species": self.species,
            "length": length,
            "weight": weight_lbs(self.species, length),
            "day": env.day,
            "time": env.hhmm,
            "phase": env.phase,
            "tide": env.tide_flow,
            "temp": round(env.water_temp, 1),
            "pressure": round(env.pressure_inhg, 2),
            "spot": self.habitat,
            "landmark": self.game.world.nearest_landmark(*self._boat_xy()),
            "bait": self.game.current_bait,
            "moon": env.moon_label,
        }
        from .catch import CatchState
        self.game.replace(CatchState(self.game, entry))

    def _lose(self, reason: str) -> None:
        pretty = {
            "snapped": "line snapped",
            "threw_hook": "it threw the hook",
            "broke_off": "broke you off in the roots",
        }.get(reason, "lost it")
        # Leave a note on the fishing screen underneath, then drop back to it.
        stack = self.game.stack._stack
        if len(stack) >= 2:
            below = stack[-2]
            if hasattr(below, "_status"):
                below._status = f"Lost it — {pretty}!"
                if hasattr(below, "mode"):
                    below.mode = "waiting"
                    below._rod_tip = "(steady)"
        self.game.pop()

    def _boat_xy(self) -> tuple[int, int]:
        return (self.game.boat.x, self.game.boat.y)

    # -- render -------------------------------------------------------------

    def render(self, r) -> None:
        w, h = r.size
        r.clear(ui.WHITE, ui.DARK)
        f = self.fight
        name = _DISPLAY.get(self.species, self.species.upper())
        trophy = " ~ big one ~" if f.size_frac > 0.7 else ""
        head = f"FIGHTING: {name}   {self.size:.0f}\"{trophy}"
        r.put(ui.center(head, w), 2, head, ui.GOLD, ui.DARK)

        mid = w // 2
        bar_w = max(1, min(40, w - 30))

        # Tension meter (keep out of the red).
        t_color = ui.GREEN
        if f.tension >= 0.82:
            t_color = ui.RED
        elif f.tension >= 0.6:
            t_color = ui.YELLOW
        r.put(mid - bar_w // 2 - 16, 6, "Line tension", ui.WHITE, ui.DARK)
        r.put(mid - bar_w // 2, 6, "[" + ui.bar(min(1.0, f.tension), bar_w) + "]",
              t_color, ui.DARK)
        if f.in_red:
            warn = "<< RED — GIVE LINE! >>"
            r.put(mid + bar_w // 2 + 3, 6, warn, ui.RED, ui.DARK)

        # Stamina meter (drain to land).
        r.put(mid - bar_w // 2 - 16, 8, "Fish stamina", ui.WHITE, ui.DARK)
        r.put(mid - bar_w // 2, 8, "[" + ui.bar(f.stamina, bar_w) + "]",
              ui.CYAN, ui.DARK)

        # Distance track.
        track_w = max(1, min(48, w - 20))
        pos = int((1.0 - min(1.0, f.distance / self._max_distance)) * (track_w - 1))
        track = ["─"] * track_w
        track[max(0, min(track_w - 1, pos))] = "●"
        r.put(mid - bar_w // 2 - 16, 10, f"Distance {f.distance:5.1f} ft", ui.WHITE, ui.DARK)
        r.put(mid - bar_w // 2, 10, "".join(track) + " boat", ui.SILVER, ui.DARK)

        # Structure timer for snook near cover.
        if f.structure_danger:
            r.put(ui.center("!! SNOOK RACING FOR THE MANGROVES — REEL HER OUT !!", w),
                  12, "!! SNOOK RACING FOR THE MANGROVES — REEL HER OUT !!", ui.RED, ui.DARK)

        # Event banner (runs / jumps).
        if f.event:
            color = ui.RED if "JUMP" in f.event else ui.YELLOW
            r.put(ui.center(f.event, w), 14, f.event, color, ui.DARK)

        # Current action indicator.
        act = {"reel": "REELING", "give": "giving line", "idle": "holding"}[self._action]
        r.put(ui.center(act, w), 16, act, ui.DIM, ui.DARK)

        ctl = "[Space/hold] REEL (gain line, +tension)    [↓/S] give line (−tension)    [Esc] menu"
        r.put(ui.center(ctl, w), h - 2, ctl, ui.DIM, ui.DARK)
