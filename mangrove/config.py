"""Configuration loading for Mangrove Madness.

Reads every YAML file under ``mangrove/config/`` into a single :class:`Config`
object. The four core files (``game``, ``species``, ``weather``, ``bait``) are
required and their absence raises loudly.

This module performs file I/O and therefore is NOT part of the pure engine; the
engine consumes the already-parsed dictionaries it produces.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

# Config files that must exist for the game to run.
REQUIRED_FILES = ("game", "species", "weather", "bait")


@dataclass
class Config:
    """Parsed game configuration.

    Attributes mirror the config file stems. ``raw`` holds every YAML file found
    under the config directory keyed by stem, so extra files are still reachable
    via :meth:`get`.
    """

    game: dict[str, Any]
    species: dict[str, Any]
    weather: dict[str, Any]
    bait: dict[str, Any]
    raw: dict[str, Any] = field(default_factory=dict)
    root: Path | None = None

    def get(self, path: str, default: Any = None) -> Any:
        """Look up a dotted ``path`` (e.g. ``"game.base_ttb"``).

        Traversal starts at the top-level file stem and walks nested mappings.
        Returns ``default`` if any segment is missing.
        """
        node: Any = self.raw
        for part in path.split("."):
            if isinstance(node, dict) and part in node:
                node = node[part]
            else:
                return default
        return node


def _config_dir(root: Path | None) -> Path:
    """Resolve the config directory from an optional project/package root."""
    if root is None:
        # Default to the directory containing this module (the package root).
        return Path(__file__).resolve().parent / "config"
    root = Path(root)
    # Accept either the package root or the config dir itself.
    if root.name == "config":
        return root
    candidate = root / "config"
    if candidate.is_dir():
        return candidate
    # Allow passing a repo root that contains the package.
    pkg_candidate = root / "mangrove" / "config"
    if pkg_candidate.is_dir():
        return pkg_candidate
    return candidate


def load_config(root: Path | None = None) -> Config:
    """Load all YAML config files and return a :class:`Config`.

    Args:
        root: Optional path to the package root, repo root, or the ``config``
            directory itself. Defaults to this package's ``config`` folder.

    Raises:
        FileNotFoundError: if the config directory or any required file is
            missing, with a message pointing at the offending path.
    """
    cfg_dir = _config_dir(root)
    if not cfg_dir.is_dir():
        raise FileNotFoundError(
            f"Mangrove config directory not found: {cfg_dir}. "
            "Expected a 'config/' folder inside the mangrove package."
        )

    raw: dict[str, Any] = {}
    for yaml_path in sorted(cfg_dir.glob("*.yaml")):
        with yaml_path.open("r", encoding="utf-8") as fh:
            raw[yaml_path.stem] = yaml.safe_load(fh) or {}

    missing = [name for name in REQUIRED_FILES if name not in raw]
    if missing:
        raise FileNotFoundError(
            "Missing required config file(s) in "
            f"{cfg_dir}: {', '.join(name + '.yaml' for name in missing)}"
        )

    return Config(
        game=raw["game"],
        species=raw["species"],
        weather=raw["weather"],
        bait=raw["bait"],
        raw=raw,
        root=cfg_dir.parent,
    )
