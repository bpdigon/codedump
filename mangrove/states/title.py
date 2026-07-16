"""Title / landing screen with an animated ASCII aquarium (plan section 7)."""

from __future__ import annotations

from ..game import State
from .. import art, ui


_FISH_TYPES = [
    ("tarpon", ui.SILVER),
    ("snook", 180),
    ("redfish", ui.BROWN),
    ("seatrout", 108),
    ("ladyfish", 152),
]

_MENU = [
    ("Launch the boat", "enter"),
    ("Field Guide", "g"),
    ("Logbook", "l"),
    ("Quit", "q"),
]


class TitleState(State):
    def __init__(self, game) -> None:
        super().__init__(game)
        self.selected = 0
        self._fish: list[dict] = []
        self._bubbles: list[dict] = []
        self._t = 0.0

    def on_enter(self) -> None:
        rng = self.game.rng
        w, h = self.game.renderer.size
        self._fish = []
        for i in range(9):
            name, color = _FISH_TYPES[rng.randrange(len(_FISH_TYPES))]
            facing = "right" if rng.random() < 0.5 else "left"
            # art.sprite() already returns the correct left/right variant for
            # `facing`, so the drifting fish face the way they swim.
            sprite = art.sprite(name, facing)
            line = sprite[0] if sprite else ">°>"
            self._fish.append(
                {
                    "line": line,
                    "color": color,
                    "x": float(rng.randrange(0, max(1, w))),
                    "y": rng.randint(7, max(8, h - 6)),
                    "vx": (1 if facing == "right" else -1)
                    * rng.uniform(3.0, 9.0),
                }
            )
        self._bubbles = [
            {"x": rng.randrange(0, max(1, w)),
             "y": float(rng.randint(8, max(8, h - 3))),
             "vy": rng.uniform(2.0, 5.0)}
            for _ in range(14)
        ]

    def handle_input(self, keys: list[str]) -> None:
        for key in keys:
            if key in ("up", "w"):
                self.selected = (self.selected - 1) % len(_MENU)
            elif key in ("down", "s"):
                self.selected = (self.selected + 1) % len(_MENU)
            elif key in ("enter", "space", "e"):
                self._activate(_MENU[self.selected][1])
            elif key in ("g", "l", "q"):
                self._activate(key)

    def _activate(self, action: str) -> None:
        from .navigation import NavigationState
        from .guide import GuideState
        if action == "enter":
            self.game.replace(NavigationState(self.game))
        elif action == "g":
            self.game.push(GuideState(self.game, tab=0))
        elif action == "l":
            self.game.push(GuideState(self.game, tab=4))  # logbook tab
        elif action == "q":
            self.game.quit()

    def update(self, dt: float) -> None:
        self._t += dt
        w, h = self.game.renderer.size
        for f in self._fish:
            f["x"] += f["vx"] * dt
            span = len(f["line"])
            if f["vx"] > 0 and f["x"] > w + 2:
                f["x"] = -span - 2
            elif f["vx"] < 0 and f["x"] < -span - 2:
                f["x"] = w + 2
        for b in self._bubbles:
            b["y"] -= b["vy"] * dt
            if b["y"] < 7:
                b["y"] = float(h - 3)
                b["x"] = self.game.rng.randrange(0, max(1, w))

    def render(self, r) -> None:
        w, h = r.size
        phase = self.game.clock.phase
        water = ui.phase_water_fg(phase)
        # Subtle water shimmer background under the scene.
        for y in range(6, h - 2):
            if (y + int(self._t * 2)) % 4 == 0:
                r.put(0, y, "".join(
                    "~" if (x + y) % 7 == 0 else " " for x in range(w)
                ), ui.DKBLUE)

        # Bubbles behind fish.
        for b in self._bubbles:
            r.put_cell(int(b["x"]), int(b["y"]), "o", ui.CYAN)

        # Drifting fish.
        for f in self._fish:
            r.put(int(f["x"]), f["y"], f["line"], f["color"])

        # Banner.
        banner = art.load("title")
        lines = banner.get("banner", [])
        accent = ui.phase_accent(phase)
        top = 1
        for i, line in enumerate(lines):
            r.put(ui.center(line, w), top + i, line, accent)
        tag = (banner.get("tagline") or [""])[0]
        r.put(ui.center(tag, w), top + len(lines), tag, ui.SAND)

        # Mangrove waterline near the bottom.
        waterline = h - 2
        r.put(0, waterline, "~" * w, water)
        r.put(0, waterline + 1, ("^v" * (w // 2 + 1))[:w], ui.DKGREEN)

        # Menu box.
        box_w = 40
        box_h = len(_MENU) + 4
        bx = ui.center("x" * box_w, w)
        by = waterline - box_h - 1
        ui.draw_box(r, bx, by, box_w, box_h, ui.GREY, fill=True)
        title = "SET SAIL"
        r.put(bx + ui.center(title, box_w), by, f" {title} ", ui.GOLD)
        for i, (label, _key) in enumerate(_MENU):
            sel = i == self.selected
            prefix = "‣ " if sel else "  "
            color = ui.YELLOW if sel else ui.WHITE
            r.put(bx + 3, by + 2 + i, prefix + label, color)
        hint = "[↑/↓ select]  [Enter] choose  [G]uide [L]og [Q]uit"
        r.put(ui.center(hint, w), by + box_h, hint, ui.DIM)

        # Seed + season corner.
        info = f"seed {self.game.seed}   season: {self.game.season}"
        r.put(w - len(info) - 2, h - 1, info, ui.DIM)
        r.put(2, h - 1, "MANGROVE MADNESS", ui.phase_accent(phase))
