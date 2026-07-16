"""Loader for ASCII art assets under ``mangrove/assets/ascii``.

Art is *data*, not code. Each file may contain one or more labelled blocks:

    [right]
    ><(((°>
    [left]
    <°)))><

Blocks are returned as ``{label: [line, ...]}``. A file with no ``[label]``
headers is returned under the label ``"default"``. Results are cached.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

_ASSET_DIR = Path(__file__).resolve().parent / "assets" / "ascii"


def _parse(text: str) -> dict[str, list[str]]:
    blocks: dict[str, list[str]] = {}
    label = "default"
    for line in text.split("\n"):
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]") and len(stripped) > 2:
            label = stripped[1:-1].strip().lower()
            blocks.setdefault(label, [])
            continue
        blocks.setdefault(label, []).append(line)
    # Trim leading/trailing blank lines from each block.
    for key, lines in blocks.items():
        while lines and lines[0].strip() == "":
            lines.pop(0)
        while lines and lines[-1].strip() == "":
            lines.pop()
    return blocks


@lru_cache(maxsize=None)
def load(name: str) -> dict[str, list[str]]:
    """Return the labelled art blocks for ``name`` (without extension)."""
    path = _ASSET_DIR / f"{name}.txt"
    if not path.is_file():
        return {"default": [name]}
    return _parse(path.read_text(encoding="utf-8"))


def sprite(name: str, facing: str = "right") -> list[str]:
    """Convenience: the ``facing`` variant (or the first available block)."""
    blocks = load(name)
    if facing in blocks:
        return blocks[facing]
    if "default" in blocks:
        return blocks["default"]
    return next(iter(blocks.values()), [name])
