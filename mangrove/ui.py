"""Shared UI helpers: colour palette, boxes, bars, and small formatters.

Colours are 256-palette indices; the renderer degrades to monochrome under 256
colours, so glyph choices must stay readable without colour too.
"""

from __future__ import annotations

from .renderer import Renderer

# -- palette ----------------------------------------------------------------
WHITE = 231
GREY = 245
DIM = 240
DARK = 236
BLACK = 232
YELLOW = 227
GOLD = 220
ORANGE = 208
RED = 196
GREEN = 46
DKGREEN = 22
CYAN = 51
BLUE = 39
DKBLUE = 25
NAVY = 17
SAND = 223
BROWN = 130
PINK = 213
SILVER = 250

# Water tint by day phase.
_PHASE_WATER = {
    "night": DKBLUE,
    "dawn": 74,
    "day": BLUE,
    "dusk": 68,
}
_PHASE_BANNER = {
    "night": 63,
    "dawn": 216,
    "day": CYAN,
    "dusk": 209,
}


def phase_water_fg(phase: str) -> int:
    return _PHASE_WATER.get(phase, BLUE)


def phase_accent(phase: str) -> int:
    return _PHASE_BANNER.get(phase, CYAN)


# -- habitat labels ---------------------------------------------------------
# Single source of truth for turning a tile's habitat tag into a display name,
# shared by the navigation HUD, the fishing scene and the field guide so the
# three can never drift apart.
HABITAT_LABEL = {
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


def habitat_label(habitat: str, default: str = "Water") -> str:
    """Title-case display name for a habitat tag (``default`` if unknown)."""
    return HABITAT_LABEL.get(habitat, default)


# -- box drawing ------------------------------------------------------------
def draw_box(
    r: Renderer,
    x: int,
    y: int,
    w: int,
    h: int,
    fg: int | None = GREY,
    bg: int | None = None,
    fill: bool = False,
) -> None:
    """Draw a single-line box; optionally clear its interior first."""
    if w < 2 or h < 2:
        return
    if fill:
        for yy in range(y + 1, y + h - 1):
            r.put(x + 1, yy, " " * (w - 2), fg, bg)
    top = "┌" + "─" * (w - 2) + "┐"
    bot = "└" + "─" * (w - 2) + "┘"
    r.put(x, y, top, fg, bg)
    r.put(x, y + h - 1, bot, fg, bg)
    for yy in range(y + 1, y + h - 1):
        r.put(x, yy, "│", fg, bg)
        r.put(x + w - 1, yy, "│", fg, bg)


def center(text: str, width: int) -> int:
    """X offset to centre ``text`` within ``width``."""
    return max(0, (width - len(text)) // 2)


# -- meters -----------------------------------------------------------------
def bar(value: float, width: int, fill_ch: str = "■", empty_ch: str = "□") -> str:
    value = 0.0 if value < 0 else 1.0 if value > 1 else value
    n = int(round(value * width))
    return fill_ch * n + empty_ch * (width - n)


def dots(n: int, total: int = 5, fill_ch: str = "●", empty_ch: str = "○") -> str:
    n = max(0, min(total, n))
    return fill_ch * n + empty_ch * (total - n)


def trend_arrow(trend: str) -> str:
    return {"falling": "↓falling", "rising": "↑rising", "steady": "→steady"}.get(
        trend, trend
    )


def tide_arrow(flow: str) -> str:
    return {"incoming": "▲ INCOMING", "outgoing": "▼ OUTGOING", "slack": "= SLACK"}.get(
        flow, flow
    )


def strength_word(strength: float) -> str:
    if strength >= 1.25:
        return "strong"
    if strength >= 0.95:
        return "moderate"
    return "weak"


def moon_symbol(phase: float) -> str:
    # Ascii-safe crescent/full indicator.
    p = phase % 1.0
    if p < 0.06 or p > 0.94:
        return "●"  # new (dark)
    if abs(p - 0.5) < 0.06:
        return "○"  # full
    if p < 0.5:
        return "☽"
    return "☾"
