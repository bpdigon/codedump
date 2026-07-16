"""Catch summary card: shows the landed fish, logs it, returns to navigation."""

from __future__ import annotations

from ..game import State
from .. import art, ui

_DISPLAY = {
    "snook": "snook", "redfish": "redfish", "tarpon": "tarpon",
    "seatrout": "seatrout", "black_drum": "black drum",
    "ladyfish": "ladyfish", "jack_crevalle": "jack crevalle",
}


class CatchState(State):
    def __init__(self, game, entry: dict) -> None:
        super().__init__(game)
        self.entry = entry
        self.new_achievements: list[str] = []

    def on_enter(self) -> None:
        self.new_achievements = self.game.logbook.add(dict(self.entry))

    def handle_input(self, keys: list[str]) -> None:
        if keys:
            self._continue()

    def _continue(self) -> None:
        # Stack is [.., navigation, fishing, catch]; drop catch + fishing.
        self.game.pop()  # remove catch
        if self.game.top is not None and self.game.top.__class__.__name__ == "FishingState":
            self.game.pop()  # remove fishing -> back to navigation
        self.game.boat.anchored = False

    def render(self, r) -> None:
        w, h = r.size
        r.clear(ui.WHITE, ui.NAVY)
        species = self.entry["species"]
        length = self.entry["length"]
        weight = self.entry["weight"]

        bx, by = max(2, w // 2 - 34), max(1, h // 2 - 12)
        bw, bh = min(68, w - 4), min(24, h - 2)
        ui.draw_box(r, bx, by, bw, bh, ui.GOLD, bg=ui.NAVY, fill=True)
        title = "  FISH ON THE BOARD!  "
        r.put(bx + ui.center(title, bw), by, title, ui.GOLD, ui.NAVY)

        headline = f"You landed a {length:.0f}\" {_DISPLAY.get(species, species)}!"
        r.put(bx + ui.center(headline, bw), by + 2, headline, ui.YELLOW, ui.NAVY)

        # Portrait.
        portrait = art.load(species).get("portrait", [])
        py = by + 4
        for i, line in enumerate(portrait[: bh - 10]):
            r.put(bx + ui.center(line, bw), py + i, line, ui.SILVER, ui.NAVY)

        # Stats + conditions.
        e = self.entry
        info_y = py + len(portrait[: bh - 10]) + 1
        rows = [
            f"Length {length:.1f}\"    Weight ~{weight:.1f} lb",
            f"Caught: Day {e['day']} {e['time']} ({e['phase']})   on {e['bait']}",
            f"Conditions: {e['tide']} tide, {e['temp']:.0f}°F, "
            f"baro {e['pressure']:.2f}, {e['moon']} moon",
            f"Spot: {e['spot']} near {e['landmark']}",
        ]
        for i, row in enumerate(rows):
            r.put(bx + 3, info_y + i, row[: bw - 4], ui.WHITE, ui.NAVY)

        # Personal best?
        pb = self.game.logbook.personal_best(species)
        if pb and abs(pb.get("length", 0) - length) < 1e-6:
            r.put(bx + 3, info_y + len(rows), "★ New personal best!", ui.GOLD, ui.NAVY)

        for i, ach in enumerate(self.new_achievements):
            r.put(bx + 3, info_y + len(rows) + 1 + i, f"🏆 {ach}", ui.GOLD, ui.NAVY)

        cont = "[ press any key to keep fishing ]"
        r.put(bx + ui.center(cont, bw), by + bh - 1, cont, ui.DIM, ui.NAVY)
