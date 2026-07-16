"""Navigation mode: scrolling overhead map, boat driving, anchor, HUD, minimap."""

from __future__ import annotations

from ..game import State
from .. import art, ui
from ..bite_engine import bite_outlook

HUD_H = 3  # rows reserved at the bottom for the status bar.

_HABITAT_NAME = {
    "flat": "Grass Flat",
    "oyster": "Oyster Bar",
    "mangrove": "Mangrove",
    "channel": "Channel",
    "inlet": "Inlet",
    "pothole": "Pothole",
    "open": "Open Water",
    "dock": "Dock",
    "island_point": "Spoil Island",
    "": "Open Water",
}

_MOVE_KEYS = {
    "up": (0, -1), "w": (0, -1),
    "down": (0, 1), "s": (0, 1),
    "left": (-1, 0), "a": (-1, 0),
    "right": (1, 0), "d": (1, 0),
}


class NavigationState(State):
    def __init__(self, game) -> None:
        super().__init__(game)
        self.show_minimap = False
        self._move_intent: tuple[int, int] | None = None
        self._msg = ""
        self._msg_t = 0.0
        self._snap = None

    def on_enter(self) -> None:
        self.game.boat.anchored = False
        self._snap = self.game.snapshot()

    # -- input --------------------------------------------------------------

    def handle_input(self, keys: list[str]) -> None:
        from .guide import GuideState
        from .pause import PauseState
        self._move_intent = None
        for key in keys:
            if key in _MOVE_KEYS:
                self._move_intent = _MOVE_KEYS[key]
            elif key == "space":
                self._toggle_anchor()
            elif key == "m":
                self.show_minimap = not self.show_minimap
            elif key == "g":
                self.game.push(GuideState(self.game, tab=0))
            elif key == "l":
                self.game.push(GuideState(self.game, tab=4))
            elif key == "esc":
                self.game.push(PauseState(self.game))

    def _toggle_anchor(self) -> None:
        boat = self.game.boat
        world = self.game.world
        tide = self._snap.tide_height if self._snap else 0.5
        if boat.anchored:
            boat.anchored = False
            self._flash("Anchor up.")
            return
        ok, tx, ty, hab = world.anchorable_here_or_adjacent(boat.x, boat.y, tide)
        if not ok:
            self._flash("Can't anchor here — too shallow or nothing to fish.")
            return
        boat.anchored = True
        from .fishing import FishingState
        self.game.push(FishingState(self.game, habitat=hab, tile=(tx, ty)))

    def _flash(self, text: str, hold: float = 2.5) -> None:
        self._msg = text
        self._msg_t = hold

    # -- update -------------------------------------------------------------

    def update(self, dt: float) -> None:
        boat = self.game.boat
        boat.update(dt)
        self._snap = self.game.snapshot()
        if self._msg_t > 0:
            self._msg_t -= dt
            if self._msg_t <= 0:
                self._msg = ""
        if self._move_intent and boat.ready and not boat.anchored:
            self._apply_move(*self._move_intent)

    def _apply_move(self, dx: int, dy: int) -> None:
        boat = self.game.boat
        world = self.game.world
        boat.face(dx, dy)
        nx, ny = boat.x + dx, boat.y + dy
        tide = self._snap.tide_height if self._snap else 0.5
        if world.would_ground(nx, ny, tide):
            boat.stall()
            tile = world.tile_at(nx, ny)
            what = _HABITAT_NAME.get(tile.habitat, "the bar")
            self._flash(f"Aground on {what}! You spooked the flat.")
        else:
            boat.commit_move(nx, ny)
            world.discover_near(nx, ny)

    # -- render -------------------------------------------------------------

    def render(self, r) -> None:
        w, h = r.size
        cam = self.game.camera
        cam.view_w = w
        cam.view_h = max(1, h - HUD_H)
        cam.center_on(self.game.boat.x, self.game.boat.y)
        self._draw_world(r, cam)
        self._draw_landmarks(r, cam)
        self._draw_boat(r, cam)
        self._draw_hud(r)
        if self.show_minimap:
            self._draw_minimap(r)

    def _draw_world(self, r, cam) -> None:
        world = self.game.world
        ox, oy, vw, vh = cam.visible_rect()
        for sy in range(vh):
            wy = oy + sy
            for sx in range(vw):
                wx = ox + sx
                tile = world.tile_at(wx, wy)
                r.put_cell(sx, sy, tile.glyph, tile.fg, tile.bg)

    def _draw_landmarks(self, r, cam) -> None:
        world = self.game.world
        ox, oy, vw, vh = cam.visible_rect()
        for name, lx, ly in world.landmarks:
            sx, sy = cam.world_to_screen(lx, ly)
            if 0 <= sx < vw and 0 <= sy < vh:
                r.put_cell(sx, sy, "¤", ui.GOLD)
                if name in world.discovered:
                    label = f" {name}"
                    lx0 = sx + 1
                    if lx0 + len(label) < vw:
                        r.put(lx0, sy, label, ui.SAND)

    def _draw_boat(self, r, cam) -> None:
        boat = self.game.boat
        sx, sy = cam.world_to_screen(boat.x, boat.y)
        ox, oy, vw, vh = cam.visible_rect()
        if not (0 <= sy < vh):
            return
        if boat.anchored:
            glyph = art.sprite("boat", "anchored")
        else:
            facing = {
                "N": "up", "S": "down",
                "E": "right", "W": "left",
                "NE": "right", "SE": "right",
                "NW": "left", "SW": "left",
            }.get(boat.heading, "right")
            glyph = art.sprite("boat", facing)
        line = glyph[0] if glyph else "[>]"
        color = ui.RED if boat.spooked else ui.WHITE
        # Centre the small sprite on the boat tile.
        start = sx - len(line) // 2
        r.put(start, sy, line, color)

    # -- HUD ----------------------------------------------------------------

    def _draw_hud(self, r) -> None:
        w, h = r.size
        env = self._snap
        world = self.game.world
        boat = self.game.boat
        y0 = h - HUD_H
        r.fill_rect(0, y0, w, HUD_H, " ", ui.WHITE, ui.DARK)

        tide = env.tide_height
        ok, tx, ty, hab = world.anchorable_here_or_adjacent(boat.x, boat.y, tide)
        outlook = bite_outlook(
            self.game.species_cfg, hab, env, self.game.current_bait, self.game.bait_cfg
        )
        if boat.spooked:
            outlook = max(0, outlook - 3)

        moon = ui.moon_symbol(env.moon_phase)
        line1 = (
            f"{env.hhmm} {env.phase.upper()} {moon}   "
            f"Tide: {ui.tide_arrow(env.tide_flow)} ({ui.strength_word(env.tide_strength)})   "
            f"Temp {env.water_temp:.0f}°F   "
            f"Baro {env.pressure_inhg:.2f} {ui.trend_arrow(env.pressure_trend)}"
        )
        r.put(1, y0, line1[: w - 2], ui.WHITE, ui.DARK)

        cloud = int(env.cloud * 100)
        spot = _HABITAT_NAME.get(hab, "Water")
        landmark = world.nearest_landmark(boat.x, boat.y)
        rain = " RAIN" if env.rain else ""
        line2 = (
            f"Wind {env.wind_speed:.0f}kt {env.wind_dir}  ☁{cloud}%{rain}   "
            f"Spot: {spot} nr {landmark}   "
            f"Bite outlook: {ui.dots(outlook)}"
        )
        r.put(1, y0 + 1, line2[: w - 2], ui.SILVER, ui.DARK)

        if self._msg:
            r.put(1, y0 + 2, self._msg[: w - 2], ui.YELLOW, ui.DARK)
        else:
            ctl = ("[WASD] move  [Space] anchor & fish  [M] map  "
                   "[G] guide  [L] log  [Esc] menu")
            r.put(1, y0 + 2, ctl[: w - 2], ui.DIM, ui.DARK)

    # -- minimap ------------------------------------------------------------

    def _draw_minimap(self, r) -> None:
        w, h = r.size
        world = self.game.world
        mw = min(72, w - 6)
        mh = min(34, h - HUD_H - 4)
        if mw < 10 or mh < 8:
            return
        bx = (w - mw) // 2
        by = (h - HUD_H - mh) // 2
        ui.draw_box(r, bx, by, mw, mh, ui.CYAN, bg=ui.BLACK, fill=True)
        title = " NEW SMYRNA — MOSQUITO LAGOON "
        r.put(bx + ui.center(title, mw), by, title, ui.GOLD, ui.BLACK)
        inner_w, inner_h = mw - 2, mh - 2
        for iy in range(inner_h):
            wy = int(iy / inner_h * world.height)
            row_chars = []
            for ix in range(inner_w):
                wx = int(ix / inner_w * world.width)
                tile = world.tile_at(wx, wy)
                row_chars.append((tile.glyph, tile.fg))
            for ix, (glyph, fg) in enumerate(row_chars):
                r.put_cell(bx + 1 + ix, by + 1 + iy, glyph, fg, ui.BLACK)
        # Discovered landmarks.
        for name, lx, ly in world.landmarks:
            if name not in world.discovered:
                continue
            ix = int(lx / world.width * inner_w)
            iy = int(ly / world.height * inner_h)
            r.put_cell(bx + 1 + ix, by + 1 + iy, "*", ui.GOLD, ui.BLACK)
        # Boat.
        bxi = int(self.game.boat.x / world.width * inner_w)
        byi = int(self.game.boat.y / world.height * inner_h)
        r.put_cell(bx + 1 + bxi, by + 1 + byi, "@", ui.RED, ui.BLACK)
        hint = " [M] close "
        r.put(bx + ui.center(hint, mw), by + mh - 1, hint, ui.DIM, ui.BLACK)
