"""Non-blocking keyboard input, normalised to stable key names.

Wraps ``blessed.Terminal.inkey`` and drains every key available within a small
timeout, mapping arrows / WASD / space / enter / esc / letters / digits to
stable names the states can switch on without caring about terminal quirks.
"""

from __future__ import annotations

# Names produced by :meth:`InputHandler.poll`. States compare against these.
# Directions: "up"/"down"/"left"/"right" (arrows) and "w"/"a"/"s"/"d" are kept
# distinct so a state can treat WASD as movement while letters keep their menu
# meaning; navigation treats both as movement.

_SPECIAL = {
    "KEY_UP": "up",
    "KEY_DOWN": "down",
    "KEY_LEFT": "left",
    "KEY_RIGHT": "right",
    "KEY_ENTER": "enter",
    "KEY_ESCAPE": "esc",
    "KEY_TAB": "tab",
    "KEY_BACKSPACE": "backspace",
    "KEY_DELETE": "backspace",
}

_LETTERS = set("wasdglmerqhjkitb")
_DIGITS = set("123456789")


class InputHandler:
    """Drains and normalises pending keypresses from a terminal."""

    def __init__(self, term) -> None:
        self.term = term

    def poll(self, timeout: float = 0.0) -> list[str]:
        """Return all normalised key names available within ``timeout`` seconds.

        The first ``inkey`` call waits up to ``timeout``; subsequent calls use a
        zero timeout to drain whatever else is buffered without blocking.
        """
        keys: list[str] = []
        first = True
        while True:
            key = self.term.inkey(timeout=timeout if first else 0.0)
            first = False
            if not key:
                break
            name = self._normalise(key)
            if name:
                keys.append(name)
            # Guard against pathological floods within a single poll.
            if len(keys) >= 32:
                break
        return keys

    def _normalise(self, key) -> str | None:
        # ``key`` is a blessed Keystroke: truthy, may carry ``.name`` for
        # special keys, otherwise stringifies to the literal character.
        name = getattr(key, "name", None)
        if name and name in _SPECIAL:
            return _SPECIAL[name]
        ch = str(key)
        if not ch:
            return None
        # Control / whitespace characters.
        if ch in ("\n", "\r"):
            return "enter"
        if ch == " ":
            return "space"
        if ch == "\t":
            return "tab"
        if ch == "\x1b":
            return "esc"
        if ch in ("\x7f", "\b"):
            return "backspace"
        lower = ch.lower()
        if lower in _LETTERS:
            return lower
        if ch in _DIGITS:
            return ch
        # Punctuation used by menus.
        if ch in ("+", "-", "/", "?"):
            return ch
        return None
