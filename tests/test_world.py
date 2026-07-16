"""World, camera, and grounding tests plus a headless end-to-end smoke test.

These run with no real tty: a ``force_styling`` blessed terminal drives the
renderer, and frames are stepped manually through the Game's frame primitives.
"""

from __future__ import annotations

import io
from pathlib import Path

import blessed
import pytest

from mangrove.config import load_config
from mangrove.game import Game, DT_SIM
from mangrove.renderer import Renderer
from mangrove.world import World, Camera

MAP_DIR = Path(__file__).resolve().parent.parent / "mangrove" / "config" / "map"


def _world() -> World:
    return World.load(MAP_DIR / "newsmyrna.tiles", MAP_DIR / "newsmyrna.meta")


def _headless_game(width: int = 100, height: int = 30) -> Game:
    term = blessed.Terminal(force_styling=True)
    renderer = Renderer(term, width=width, height=height, stream=io.StringIO())
    return Game(load_config(), term=term, seed=42, renderer=renderer)


# -- world --------------------------------------------------------------------

def test_map_dimensions():
    w = _world()
    assert w.width >= 240
    assert w.height >= 140


def test_borders_non_navigable():
    w = _world()
    assert not w.tile_at(0, 0).navigable
    assert not w.tile_at(0, w.height // 2).navigable
    assert not w.tile_at(w.width - 1, 70).navigable
    assert not w.tile_at(w.width // 2, w.height - 1).navigable


def test_camera_clamps_at_corners():
    w = _world()
    cam = Camera(90, 24, w.width, w.height)
    cam.center_on(0, 0)
    assert cam.origin_x == 0 and cam.origin_y == 0
    cam.center_on(w.width + 999, w.height + 999)
    assert cam.origin_x == w.width - 90
    assert cam.origin_y == w.height - 24


def test_grounding_on_oyster_and_land():
    w = _world()
    oyster = _find_char(w, "%")
    land = _find_char(w, "#")
    assert oyster is not None and land is not None
    # Oyster bars and land ground the boat at any tide.
    assert w.would_ground(*oyster, 1.0)
    assert w.would_ground(*land, 1.0)
    # A deep open-water tile does not ground at a normal tide.
    start = w.find_start()
    assert not w.would_ground(*start, 0.5)


def test_tide_influence_gradient():
    w = _world()
    west = w.tide_influence_at(30, 70)
    east = w.tide_influence_at(w.width - 12, 18)
    assert east > west


def _find_char(world: World, ch: str):
    for y in range(world.height):
        for x in range(world.width):
            if world.char_at(x, y) == ch:
                return (x, y)
    return None


# -- headless game smoke ------------------------------------------------------

def test_title_then_navigation_scrolls_the_world():
    from mangrove.states.title import TitleState
    from mangrove.states.navigation import NavigationState

    game = _headless_game()
    game.push(TitleState(game))

    # A few title frames of animation must not crash and must flush.
    for _ in range(5):
        game.frame(DT_SIM, [])
    assert game.top.__class__.__name__ == "TitleState"

    # Menu selection moves down then back up to "Launch".
    game.frame(DT_SIM, ["down"])
    assert game.top.selected == 1
    game.frame(DT_SIM, ["up"])
    assert game.top.selected == 0

    # Launch into navigation.
    game.frame(DT_SIM, ["enter"])
    assert isinstance(game.top, NavigationState)

    # Render once so the camera picks up the viewport size, then record origin.
    game.frame(DT_SIM, [])
    ox0, oy0, _, _ = game.camera.visible_rect()
    bx0 = game.boat.x

    # Drive east for ~30 frames; the boat and the camera origin must move.
    for _ in range(30):
        game.frame(DT_SIM, ["right"])
    assert game.boat.x > bx0, "boat did not move east"
    ox1, _, _, _ = game.camera.visible_rect()
    assert ox1 != ox0, "camera did not scroll as the boat moved"

    # Drive south too and confirm vertical scroll.
    oy_before = game.camera.origin_y
    by_before = game.boat.y
    for _ in range(30):
        game.frame(DT_SIM, ["down"])
    assert game.boat.y > by_before
    assert game.camera.origin_y != oy_before

    # Flushing the renderer must never raise.
    game.renderer.flush()


def test_grounding_spooks_when_driven_into_structure():
    from mangrove.states.navigation import NavigationState

    game = _headless_game()
    game.push(NavigationState(game))
    game.frame(DT_SIM, [])

    # Place the boat one tile west of a land/oyster wall and drive into it.
    world = game.world
    # Find a navigable tile with a non-navigable tile to its east.
    target = None
    for y in range(20, world.height - 20):
        for x in range(3, world.width - 3):
            if world.tile_at(x, y).navigable and not world.tile_at(x + 1, y).navigable:
                target = (x, y)
                break
        if target:
            break
    assert target is not None
    game.boat.x, game.boat.y = target
    game.boat._cooldown_left = 0.0
    for _ in range(4):
        game.frame(DT_SIM, ["right"])
    assert game.boat.spooked, "driving into structure should spook the flat"


def test_anchor_enters_fishing_and_hookset_reaches_fight():
    """Vertical slice: anchor -> fishing -> forced bite -> hookset -> fight."""
    from mangrove.states.navigation import NavigationState
    from mangrove.states.fishing import FishingState
    from mangrove.states.fight import FightState

    game = _headless_game()
    # Make bites near-certain so the tick reliably fires.
    game.config.game["base_ttb"] = 0.01
    game.push(NavigationState(game))
    game.frame(DT_SIM, [])

    # Move the boat onto a mangrove edge so there is something to anchor to.
    world = game.world
    spot = None
    for y in range(5, world.height - 5):
        for x in range(5, world.width - 5):
            if world.tile_at(x, y).navigable and _adjacent_habitat(world, x, y, "mangrove"):
                spot = (x, y)
                break
        if spot:
            break
    assert spot is not None
    game.boat.x, game.boat.y = spot
    game.frame(DT_SIM, ["space"])  # drop anchor -> fishing
    assert isinstance(game.top, FishingState)

    # Run fishing frames until a bite opens the hookset window, then set.
    reached_fight = False
    for _ in range(200):
        game.frame(DT_SIM, [])
        top = game.top
        if isinstance(top, FishingState) and top.mode == "window":
            game.frame(DT_SIM, ["space"])  # set the hook
        if isinstance(game.top, FightState):
            reached_fight = True
            break
    assert reached_fight, "never reached the fight after forcing bites"


def _adjacent_habitat(world, x, y, habitat) -> bool:
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        if world.tile_at(x + dx, y + dy).habitat == habitat:
            return True
    return False
