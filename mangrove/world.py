"""The scrolling tile world: tiles, map loading, camera, and the boat.

The world is a large char grid (>= 240x140) hand-painted in
``config/map/newsmyrna.tiles`` with a companion ``newsmyrna.meta`` YAML that
carries the char->tile legend, named landmarks, and the depth / tide-influence
scheme. A :class:`Camera` provides a scrolling viewport that keeps the boat
near centre while clamping at the world borders, so the world scrolls *under* a
roughly-centred boat. The :class:`Boat` drives around with an 8-way heading, a
short per-step cooldown, and a grounding hazard that stalls it and spooks the
flat.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

import yaml

# Physical grounding model (feet). A tile grounds the skiff when it is not
# navigable, or when the tide-adjusted water over it is thinner than the draft.
BOAT_DRAFT_FT = 1.0
TIDE_RANGE_FT = 1.6

# How long (in sim ticks fed to Boat.update) a grounding keeps the flat spooked.
SPOOK_TICKS = 240  # ~12s of real time at dt=0.05; suppresses the bite briefly.


@dataclass(frozen=True)
class Tile:
    """A single map cell's static properties."""

    glyph: str
    fg: int | None
    bg: int | None
    navigable: bool
    anchorable: bool
    habitat: str
    depth: float  # feet at mean tide

    def effective_depth(self, tide_height: float) -> float:
        """Water depth over the tile at a 0..1 tide height."""
        return self.depth + tide_height * TIDE_RANGE_FT


# Fallback tile for out-of-bounds queries: behaves like solid border.
_VOID = Tile(
    glyph="#", fg=239, bg=None, navigable=False, anchorable=False,
    habitat="", depth=0.0,
)


class World:
    """The tile map plus landmarks and the tide-influence field."""

    def __init__(
        self,
        grid: list[list[str]],
        legend: dict[str, Tile],
        landmarks: list[tuple[str, int, int]],
        tide_cfg: dict,
        default_char: str = ".",
    ) -> None:
        self._grid = grid
        self._legend = legend
        self._default_char = default_char
        self.height = len(grid)
        self.width = len(grid[0]) if grid else 0
        self.landmarks: list[tuple[str, int, int]] = list(landmarks)
        self._tide_cfg = tide_cfg or {}
        self._ti_west = float(self._tide_cfg.get("west", 0.2))
        self._ti_east = float(self._tide_cfg.get("east", 1.0))
        self._ti_inlet = float(self._tide_cfg.get("inlet_boost", 1.0))
        # Landmarks the player has driven near, for the minimap.
        self.discovered: set[str] = set()

    # -- construction -------------------------------------------------------

    @classmethod
    def load(
        cls,
        tiles_path: str | Path,
        meta_path: str | Path,
        tile_defs: dict | None = None,
    ) -> "World":
        """Build a :class:`World` from a painted grid and its meta YAML.

        ``tile_defs`` (the char->tile legend) may be passed explicitly; if
        ``None`` it is read from the meta file's ``legend`` block.
        """
        tiles_path = Path(tiles_path)
        meta_path = Path(meta_path)
        if not tiles_path.is_file():
            raise FileNotFoundError(f"Map tiles not found: {tiles_path}")
        if not meta_path.is_file():
            raise FileNotFoundError(f"Map meta not found: {meta_path}")

        raw = tiles_path.read_text(encoding="utf-8").split("\n")
        # Drop a trailing empty line from the file's final newline.
        while raw and raw[-1] == "":
            raw.pop()
        width = max((len(line) for line in raw), default=0)
        # Pad every row to a rectangle so indexing is safe.
        grid = [list(line.ljust(width)) for line in raw]

        meta = yaml.safe_load(meta_path.read_text(encoding="utf-8")) or {}
        legend_src = tile_defs if tile_defs is not None else meta.get("legend", {})
        legend = cls._parse_legend(legend_src)

        landmarks: list[tuple[str, int, int]] = []
        for lm in meta.get("landmarks", []) or []:
            landmarks.append((str(lm["name"]), int(lm["x"]), int(lm["y"])))

        default_char = str(meta.get("default_char", "."))
        return cls(
            grid=grid,
            legend=legend,
            landmarks=landmarks,
            tide_cfg=meta.get("tide_influence", {}),
            default_char=default_char,
        )

    @staticmethod
    def _parse_legend(src: dict) -> dict[str, Tile]:
        legend: dict[str, Tile] = {}
        for ch, spec in (src or {}).items():
            spec = spec or {}
            legend[ch] = Tile(
                glyph=str(spec.get("glyph", ch))[:1] or ch,
                fg=spec.get("fg"),
                bg=spec.get("bg"),
                navigable=bool(spec.get("navigable", False)),
                anchorable=bool(spec.get("anchorable", False)),
                habitat=str(spec.get("habitat", "")),
                depth=float(spec.get("depth", 0.0)),
            )
        return legend

    # -- tile access --------------------------------------------------------

    def in_bounds(self, x: int, y: int) -> bool:
        return 0 <= x < self.width and 0 <= y < self.height

    def char_at(self, x: int, y: int) -> str:
        if not self.in_bounds(x, y):
            return "#"
        return self._grid[y][x]

    def tile_at(self, x: int, y: int) -> Tile:
        """Return the :class:`Tile` at ``(x, y)`` (a solid border if OOB)."""
        if not self.in_bounds(x, y):
            return _VOID
        ch = self._grid[y][x]
        tile = self._legend.get(ch)
        if tile is None:
            tile = self._legend.get(self._default_char, _VOID)
        return tile

    def habitat_at(self, x: int, y: int) -> str:
        return self.tile_at(x, y).habitat or "open"

    # -- navigation helpers -------------------------------------------------

    def would_ground(self, x: int, y: int, tide_height: float) -> bool:
        """True if moving onto ``(x, y)`` at this tide would run aground."""
        if not self.in_bounds(x, y):
            return True
        tile = self.tile_at(x, y)
        if not tile.navigable:
            return True
        return tile.effective_depth(tide_height) < BOAT_DRAFT_FT

    def is_anchorable(self, x: int, y: int, tide_height: float) -> bool:
        """True if the tile can be fished right now.

        Anchorable tiles include structure (oyster/mangrove/dock) that the boat
        cannot occupy but can fish from an adjacent cell. Navigable anchorable
        tiles must also still hold enough water at the current tide.
        """
        tile = self.tile_at(x, y)
        if not tile.anchorable:
            return False
        if tile.navigable and tile.effective_depth(tide_height) < BOAT_DRAFT_FT:
            return False
        return True

    def anchorable_here_or_adjacent(
        self, x: int, y: int, tide_height: float
    ) -> tuple[bool, int, int, str]:
        """Resolve the fishable habitat at or next to the boat.

        Returns ``(ok, tx, ty, habitat)`` where ``(tx, ty)`` is the tile being
        fished. Prefers a rich adjacent structure tile (mangrove/oyster/dock)
        over plain open water under the boat, so anchoring on a mangrove edge
        fishes the mangrove.
        """
        here = self.tile_at(x, y)
        best: tuple[int, int, str, int] | None = None  # x,y,habitat,priority
        # Priority: structure edges beat generic water.
        prio = {
            "mangrove": 5, "dock": 5, "inlet": 4, "channel": 3,
            "oyster": 4, "pothole": 2, "flat": 2, "open": 1,
        }
        # Consider the tile under the boat if fishable.
        if self.is_anchorable(x, y, tide_height):
            best = (x, y, here.habitat or "open", prio.get(here.habitat, 1))
        for dx, dy in ((0, 1), (0, -1), (1, 0), (-1, 0),
                       (1, 1), (1, -1), (-1, 1), (-1, -1)):
            nx, ny = x + dx, y + dy
            t = self.tile_at(nx, ny)
            if not t.anchorable:
                continue
            # Structure tiles (non-navigable) are fished from the adjacent
            # water cell the boat sits on.
            p = prio.get(t.habitat, 1)
            # Only let non-navigable structure win via adjacency; a deeper
            # navigable neighbour doesn't override the tile you're on.
            if not t.navigable:
                if best is None or p > best[3]:
                    best = (nx, ny, t.habitat or "open", p)
        if best is None:
            # Boat sits on water that has dried out or an odd cell: not fishable.
            if here.navigable:
                return (False, x, y, here.habitat or "open")
            return (False, x, y, here.habitat or "open")
        return (True, best[0], best[1], best[2])

    def nearest_landmark(self, x: int, y: int) -> str:
        """Name of the closest landmark to ``(x, y)`` ("open water" if none)."""
        if not self.landmarks:
            return "open water"
        best_name = "open water"
        best_d = float("inf")
        for name, lx, ly in self.landmarks:
            d = (lx - x) ** 2 + (ly - y) ** 2
            if d < best_d:
                best_d = d
                best_name = name
        return best_name

    def discover_near(self, x: int, y: int, radius: int = 18) -> None:
        """Mark landmarks within ``radius`` as discovered (for the minimap)."""
        r2 = radius * radius
        for name, lx, ly in self.landmarks:
            if (lx - x) ** 2 + (ly - y) ** 2 <= r2:
                self.discovered.add(name)

    def tide_influence_at(self, x: int, y: int) -> float:
        """Local 0..1 coupling to the ocean: high near the inlet/east."""
        if self.width <= 1:
            return self._ti_east
        frac = x / (self.width - 1)
        ti = self._ti_west + (self._ti_east - self._ti_west) * frac
        # The inlet channel pulses hardest of all.
        if self.tile_at(x, y).habitat == "inlet":
            ti = max(ti, self._ti_inlet)
        return max(0.0, min(1.0, ti))

    def find_start(self) -> tuple[int, int]:
        """A sensible navigable spawn tile near the centre of open water."""
        cx, cy = self.width // 2, self.height // 2
        best = None
        best_d = float("inf")
        # Search outward from centre for deep-ish open water.
        for y in range(self.height):
            for x in range(self.width):
                t = self.tile_at(x, y)
                if t.navigable and t.depth >= 3.0:
                    d = (x - cx) ** 2 + (y - cy) ** 2
                    if d < best_d:
                        best_d = d
                        best = (x, y)
        return best or (cx, cy)


# 8-way heading vectors and their compass labels.
_DIRS: dict[tuple[int, int], str] = {
    (0, -1): "N", (1, -1): "NE", (1, 0): "E", (1, 1): "SE",
    (0, 1): "S", (-1, 1): "SW", (-1, 0): "W", (-1, -1): "NW",
}


@dataclass
class Boat:
    """The player's skiff: position, 8-way heading, anchor + move cooldown."""

    x: int
    y: int
    heading: str = "E"
    anchored: bool = False
    move_cooldown: float = 0.10  # seconds between grid steps
    _cooldown_left: float = field(default=0.0, repr=False)
    spook_ticks: int = field(default=0, repr=False)

    def update(self, dt_real_seconds: float) -> None:
        if self._cooldown_left > 0.0:
            self._cooldown_left = max(0.0, self._cooldown_left - dt_real_seconds)
        if self.spook_ticks > 0:
            self.spook_ticks -= 1

    @property
    def ready(self) -> bool:
        return self._cooldown_left <= 0.0

    @property
    def spooked(self) -> bool:
        return self.spook_ticks > 0

    def face(self, dx: int, dy: int) -> None:
        if (dx, dy) in _DIRS:
            self.heading = _DIRS[(dx, dy)]

    def commit_move(self, x: int, y: int) -> None:
        self.x, self.y = x, y
        self._cooldown_left = self.move_cooldown

    def stall(self) -> None:
        """Bump into a hazard: brief stall + spook the flat."""
        self._cooldown_left = self.move_cooldown
        self.spook_ticks = SPOOK_TICKS


class Camera:
    """A scrolling viewport that keeps the boat centred and clamps at borders."""

    def __init__(
        self, view_w: int, view_h: int, world_w: int, world_h: int
    ) -> None:
        self.view_w = int(view_w)
        self.view_h = int(view_h)
        self.world_w = int(world_w)
        self.world_h = int(world_h)
        self.origin_x = 0
        self.origin_y = 0

    def center_on(self, x: int, y: int) -> None:
        """Recentre on ``(x, y)`` then clamp so the view stays in-world."""
        ox = x - self.view_w // 2
        oy = y - self.view_h // 2
        max_x = max(0, self.world_w - self.view_w)
        max_y = max(0, self.world_h - self.view_h)
        self.origin_x = max(0, min(ox, max_x))
        self.origin_y = max(0, min(oy, max_y))

    def world_to_screen(self, wx: int, wy: int) -> tuple[int, int]:
        return (wx - self.origin_x, wy - self.origin_y)

    def visible_rect(self) -> tuple[int, int, int, int]:
        """Return ``(origin_x, origin_y, view_w, view_h)``."""
        return (self.origin_x, self.origin_y, self.view_w, self.view_h)
