"""Double-buffered, flicker-free terminal renderer (plan section 11).

The renderer keeps a *back* buffer that states draw into and a *front* buffer
holding what is currently on screen. :meth:`flush` diffs the two and emits only
the cells that changed, which kills flicker and keeps redraws cheap.

Cells are ``(char, fg, bg)`` tuples where ``fg``/``bg`` are 256-colour palette
indices (``int``) or ``None`` for the terminal default. On terminals reporting
fewer than 256 colours the renderer degrades to monochrome and drops colour
codes entirely. It is constructable headlessly (``blessed.Terminal`` with
``force_styling=True``) and never touches a real tty on its own.
"""

from __future__ import annotations

import sys
from typing import TextIO

# A cell is (character, foreground index or None, background index or None).
Cell = tuple[str, "int | None", "int | None"]
_BLANK: Cell = (" ", None, None)


class Renderer:
    """A double-buffered character grid over a :class:`blessed.Terminal`."""

    def __init__(
        self,
        term,
        width: int | None = None,
        height: int | None = None,
        stream: TextIO | None = None,
    ) -> None:
        self.term = term
        # Allow explicit dimensions so the renderer is drivable headlessly with
        # no real tty (blessed reports 80x25 by default in that case).
        self._w = int(width or term.width or 80)
        self._h = int(height or term.height or 25)
        # Degrade to monochrome when the terminal can't do 256 colours.
        self.mono = (term.number_of_colors or 0) < 256
        self.stream: TextIO = stream if stream is not None else sys.stdout
        self._back: list[list[Cell]] = []
        self._front: list[list[Cell]] = []
        self._alloc()

    # -- geometry -----------------------------------------------------------

    def _alloc(self) -> None:
        self._back = [[_BLANK for _ in range(self._w)] for _ in range(self._h)]
        # Front starts as None sentinels so the first flush paints everything.
        self._front = [[None for _ in range(self._w)] for _ in range(self._h)]  # type: ignore[list-item]

    @property
    def size(self) -> tuple[int, int]:
        """Current buffer size as ``(width, height)`` in cells."""
        return (self._w, self._h)

    @property
    def width(self) -> int:
        return self._w

    @property
    def height(self) -> int:
        return self._h

    def resize(self, width: int, height: int) -> None:
        """Resize the buffers, forcing a full repaint on the next flush."""
        self._w, self._h = int(width), int(height)
        self._alloc()

    def maybe_resize(self) -> bool:
        """Sync to the live terminal size; return True if it changed."""
        w, h = int(self.term.width or self._w), int(self.term.height or self._h)
        if (w, h) != (self._w, self._h):
            self.resize(w, h)
            return True
        return False

    # -- drawing ------------------------------------------------------------

    def clear(self, fg: int | None = None, bg: int | None = None) -> None:
        """Reset the back buffer to blanks (optionally with a background)."""
        cell: Cell = (" ", fg, bg)
        for row in self._back:
            for x in range(self._w):
                row[x] = cell

    def put_cell(
        self, x: int, y: int, char: str, fg: int | None = None, bg: int | None = None
    ) -> None:
        """Write a single character cell, ignoring out-of-bounds writes."""
        if 0 <= y < self._h and 0 <= x < self._w:
            self._back[y][x] = (char[:1] or " ", fg, bg)

    def put(
        self,
        x: int,
        y: int,
        text: str,
        fg: int | None = None,
        bg: int | None = None,
    ) -> None:
        """Write ``text`` starting at ``(x, y)``, clipping to the buffer."""
        if not (0 <= y < self._h):
            return
        row = self._back[y]
        col = x
        for ch in text:
            if col >= self._w:
                break
            if col >= 0:
                row[col] = (ch, fg, bg)
            col += 1

    def fill_rect(
        self,
        x: int,
        y: int,
        w: int,
        h: int,
        char: str = " ",
        fg: int | None = None,
        bg: int | None = None,
    ) -> None:
        """Fill a rectangle with a single styled character."""
        for yy in range(y, y + h):
            self.put(x, yy, char * w, fg, bg)

    # -- style helpers ------------------------------------------------------

    def _style(self, fg: int | None, bg: int | None) -> str:
        """Return the escape prefix for a cell's colour, or empty in mono."""
        if self.mono:
            return ""
        pre = ""
        if fg is not None:
            pre += self.term.color(fg)
        if bg is not None:
            pre += self.term.on_color(bg)
        return pre

    # -- output -------------------------------------------------------------

    def flush(self) -> None:
        """Diff the back buffer against the front and emit changed cells."""
        term = self.term
        out: list[str] = []
        normal = "" if self.mono else term.normal
        for y in range(self._h):
            back_row = self._back[y]
            front_row = self._front[y]
            x = 0
            while x < self._w:
                cell = back_row[x]
                if cell == front_row[x]:
                    x += 1
                    continue
                # Start a run of changed cells with a single cursor move.
                run_start = x
                segment: list[str] = []
                while x < self._w and back_row[x] != front_row[x]:
                    ch, fg, bg = back_row[x]
                    style = self._style(fg, bg)
                    if style:
                        segment.append(style + ch + normal)
                    else:
                        segment.append(ch)
                    front_row[x] = back_row[x]
                    x += 1
                out.append(term.move_xy(run_start, y) + "".join(segment))
        if out:
            self._write("".join(out))

    def _write(self, data: str) -> None:
        try:
            self.stream.write(data)
            self.stream.flush()
        except (BrokenPipeError, ValueError):  # pragma: no cover - closed stream
            pass

    def bell(self) -> None:
        """Ring the terminal bell (used to telegraph a bite)."""
        self._write("\a")

    def full_repaint(self) -> None:
        """Invalidate the front buffer so the next flush repaints everything."""
        self._front = [[None for _ in range(self._w)] for _ in range(self._h)]  # type: ignore[list-item]

    def hard_clear(self) -> None:
        """Clear the physical screen and force a full repaint next flush."""
        if not self.mono or True:
            self._write(self.term.home + self.term.clear)
        self.full_repaint()
