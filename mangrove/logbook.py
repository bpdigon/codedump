"""Logbook: caught-fish history, personal bests, and achievements.

Persists to ``logbook.json`` at the repo root (gitignored). Each landed fish is
one entry dict carrying species, length, weight, the conditions it was caught in
and a timestamp. Progression is cosmetic: personal bests per species, an
"inshore slam" (snook + redfish + trout in one in-game day) and a rare
"tarpon landed" badge.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any


def _default_path() -> Path:
    # Repo root is two levels up from this file (mangrove/ -> repo).
    return Path(__file__).resolve().parent.parent / "logbook.json"


class Logbook:
    """In-memory log of catches with JSON persistence."""

    SLAM_SPECIES = ("snook", "redfish", "seatrout")

    def __init__(self, path: str | Path | None = None) -> None:
        self.path = Path(path) if path is not None else _default_path()
        self.entries: list[dict[str, Any]] = []
        self.achievements: list[str] = []
        self.load()

    # -- persistence --------------------------------------------------------

    def load(self) -> None:
        if not self.path.is_file():
            return
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError, ValueError):
            data = None
        # A corrupt file may parse to valid JSON that isn't the expected
        # object shape (a list, number, string, or null); ignore it rather
        # than crash on ``.get``.
        if not isinstance(data, dict):
            self.entries = []
            self.achievements = []
            return
        entries = data.get("entries", [])
        achievements = data.get("achievements", [])
        self.entries = list(entries) if isinstance(entries, list) else []
        self.achievements = (
            list(achievements) if isinstance(achievements, list) else []
        )

    def save(self) -> None:
        data = {"entries": self.entries, "achievements": self.achievements}
        try:
            self.path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        except OSError:  # pragma: no cover - read-only fs
            pass

    # -- mutation -----------------------------------------------------------

    def add(self, entry: dict[str, Any]) -> list[str]:
        """Record a catch; returns any NEW achievements unlocked by it."""
        entry.setdefault("ts", time.time())
        self.entries.append(entry)
        new = self._check_achievements(entry)
        self.save()
        return new

    # -- queries ------------------------------------------------------------

    def personal_best(self, species: str) -> dict[str, Any] | None:
        best = None
        for e in self.entries:
            if e.get("species") == species:
                if best is None or e.get("length", 0) > best.get("length", 0):
                    best = e
        return best

    def personal_bests(self) -> dict[str, dict[str, Any]]:
        out: dict[str, dict[str, Any]] = {}
        for e in self.entries:
            sp = e.get("species", "?")
            if sp not in out or e.get("length", 0) > out[sp].get("length", 0):
                out[sp] = e
        return out

    def count(self, species: str | None = None) -> int:
        if species is None:
            return len(self.entries)
        return sum(1 for e in self.entries if e.get("species") == species)

    def recent(self, n: int = 10) -> list[dict[str, Any]]:
        return list(reversed(self.entries[-n:]))

    # -- achievements -------------------------------------------------------

    def _check_achievements(self, entry: dict[str, Any]) -> list[str]:
        new: list[str] = []

        def unlock(name: str) -> None:
            if name not in self.achievements:
                self.achievements.append(name)
                new.append(name)

        if entry.get("species") == "tarpon":
            unlock("Tarpon Landed — Silver King")

        # Inshore slam: snook + redfish + seatrout on the same in-game day.
        day = entry.get("day")
        if day is not None:
            caught_today = {
                e.get("species")
                for e in self.entries
                if e.get("day") == day
            }
            if all(sp in caught_today for sp in self.SLAM_SPECIES):
                unlock(f"Inshore Slam — Day {day}")

        # First-of-species little nods.
        if self.count(entry.get("species", "")) == 1:
            unlock(f"First {entry.get('species', 'fish')}")

        return new
