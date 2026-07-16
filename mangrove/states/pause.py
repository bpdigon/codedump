"""Pause menu overlay (drawn on top of the state below it)."""

from __future__ import annotations

from ..game import State
from .. import ui

_ITEMS = ["Resume", "Field Guide", "Back to Title", "Quit"]


class PauseState(State):
    transparent = True  # the state below still renders first.

    def __init__(self, game) -> None:
        super().__init__(game)
        self.selected = 0

    def handle_input(self, keys: list[str]) -> None:
        for key in keys:
            if key in ("up", "w"):
                self.selected = (self.selected - 1) % len(_ITEMS)
            elif key in ("down", "s"):
                self.selected = (self.selected + 1) % len(_ITEMS)
            elif key == "esc":
                self.game.pop()
            elif key in ("enter", "space"):
                self._choose()

    def _choose(self) -> None:
        choice = _ITEMS[self.selected]
        if choice == "Resume":
            self.game.pop()
        elif choice == "Field Guide":
            from .guide import GuideState
            self.game.push(GuideState(self.game, tab=0))
        elif choice == "Back to Title":
            from .title import TitleState
            self.game.stack.clear()
            self.game.push(TitleState(self.game))
        elif choice == "Quit":
            self.game.quit()

    def render(self, r) -> None:
        w, h = r.size
        bw, bh = 34, len(_ITEMS) + 4
        bx, by = (w - bw) // 2, (h - bh) // 2
        ui.draw_box(r, bx, by, bw, bh, ui.GOLD, bg=ui.BLACK, fill=True)
        title = " PAUSED "
        r.put(bx + ui.center(title, bw), by, title, ui.GOLD, ui.BLACK)
        for i, item in enumerate(_ITEMS):
            sel = i == self.selected
            prefix = "‣ " if sel else "  "
            r.put(bx + 6, by + 2 + i, prefix + item,
                  ui.YELLOW if sel else ui.WHITE, ui.BLACK)
        r.put(bx + 2, by + bh - 1, " Esc resume ", ui.DIM, ui.BLACK)
