"""Game states (screens) for Mangrove Madness.

Each state subclasses :class:`mangrove.game.State` and implements the hooks it
needs (``handle_input`` / ``update`` / ``render`` / ``on_enter`` / ``on_exit``).
Importing this package pulls the concrete state classes into one namespace.
"""

from __future__ import annotations

from .title import TitleState
from .navigation import NavigationState
from .fishing import FishingState
from .fight import FightState
from .catch import CatchState
from .guide import GuideState
from .pause import PauseState

__all__ = [
    "TitleState",
    "NavigationState",
    "FishingState",
    "FightState",
    "CatchState",
    "GuideState",
    "PauseState",
]
