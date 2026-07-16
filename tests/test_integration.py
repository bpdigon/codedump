"""Headless end-to-end integration + edge-case coverage for Mangrove Madness.

These tests drive the whole game with no real tty: a ``force_styling`` blessed
terminal backs a :class:`Renderer` writing to an ``io.StringIO``, and frames are
stepped through the :class:`Game` headless primitives (``frame`` / ``sim_step``
/ ``dispatch_keys`` / ``push`` / ``pop`` / ``render`` / ``snapshot``). They prove
the vertical slice (title -> navigate -> anchor -> fish -> hook -> fight -> land
-> logbook) and harden the degrade / edge paths.
"""

from __future__ import annotations

import io
import random
from pathlib import Path

import blessed
import pytest

from mangrove.config import load_config
from mangrove.environment import EnvSnapshot
from mangrove.fight import Fight
from mangrove.game import Game, DT_SIM
from mangrove.logbook import Logbook
from mangrove.renderer import Renderer
from mangrove.world import Tile, World

MAP_DIR = Path(__file__).resolve().parent.parent / "mangrove" / "config" / "map"


# -- helpers ------------------------------------------------------------------

def _headless_game(width: int = 100, height: int = 30, seed: int = 42) -> Game:
    term = blessed.Terminal(force_styling=True)
    renderer = Renderer(term, width=width, height=height, stream=io.StringIO())
    return Game(load_config(), term=term, seed=seed, renderer=renderer)


def _env_snapshot(**overrides) -> EnvSnapshot:
    base = dict(
        water_temp=82.0, tide_height=0.5, tide_flow="outgoing",
        tide_strength=1.2, tide_influence=1.0, pressure_inhg=30.0,
        pressure_trend="steady", wind_speed=6.0, wind_dir="SE", cloud=0.3,
        rain=False, moon_phase=0.5, moon_label="Full", season="summer",
        phase="dawn", hhmm="06:00", day=0,
    )
    base.update(overrides)
    return EnvSnapshot(**base)


def _find_navigable_near(world: World, habitats: set[str]):
    """A navigable tile whose own or adjacent tile carries one of ``habitats``."""
    for y in range(5, world.height - 5):
        for x in range(5, world.width - 5):
            if not world.tile_at(x, y).navigable:
                continue
            for dx, dy in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)):
                if world.tile_at(x + dx, y + dy).habitat in habitats:
                    return (x, y)
    return None


# -- 1. the full vertical slice ----------------------------------------------

def test_end_to_end_title_to_catch_writes_logbook(tmp_path: Path):
    from mangrove.states.title import TitleState
    from mangrove.states.navigation import NavigationState
    from mangrove.states.fishing import FishingState
    from mangrove.states.fight import FightState
    from mangrove.states.catch import CatchState

    game = _headless_game()
    game.logbook = Logbook(path=tmp_path / "logbook.json")
    # Make bites near-certain so a fishing tick reliably fires.
    game.config.game["base_ttb"] = 0.01

    # Boot on the title screen; a few animation frames must not crash.
    game.push(TitleState(game))
    for _ in range(5):
        game.frame(DT_SIM, [])
    assert isinstance(game.top, TitleState)

    # Press Enter to launch into navigation.
    game.frame(DT_SIM, ["enter"])
    assert isinstance(game.top, NavigationState)
    game.frame(DT_SIM, [])

    # --- drive the boat and prove the camera scrolls -----------------------
    ox0, oy0, _, _ = game.camera.visible_rect()
    bx0 = game.boat.x
    for _ in range(30):
        game.frame(DT_SIM, ["right"])
    assert game.boat.x > bx0, "boat did not move east"
    assert game.camera.visible_rect()[0] != ox0, "camera did not scroll east"

    oy_before, by_before = game.camera.origin_y, game.boat.y
    for _ in range(30):
        game.frame(DT_SIM, ["down"])
    assert game.boat.y > by_before
    assert game.camera.origin_y != oy_before

    # --- anchor on an anchorable tile -> auto-enter fishing ----------------
    spot = _find_navigable_near(game.world, {"oyster", "flat", "pothole", "open"})
    assert spot is not None
    game.boat.x, game.boat.y = spot
    game.boat._cooldown_left = 0.0
    game.frame(DT_SIM, ["space"])
    assert isinstance(game.top, FishingState)

    # --- force a bite, hit the hookset window, land in the fight -----------
    reached_fight = False
    for _ in range(400):
        game.frame(DT_SIM, [])
        if isinstance(game.top, FishingState) and game.top.mode == "window":
            game.frame(DT_SIM, ["space"])  # set the hook
        if isinstance(game.top, FightState):
            reached_fight = True
            break
    assert reached_fight, "never reached the fight after forcing bites"

    # --- play the fight to a LAND with good technique ----------------------
    landed_frames = 0
    while isinstance(game.top, FightState) and landed_frames < 12000:
        f = game.top.fight
        if f.jumping:
            keys = ["down"]          # bow to a jumping fish
        elif f.tension < 0.55:
            keys = ["space"]         # reel when there's slack in the tension
        else:
            keys = ["down"]          # ease off before the red zone
        game.frame(DT_SIM, keys)
        landed_frames += 1
    assert isinstance(game.top, CatchState), "fight did not end in a landed fish"

    # A logbook entry was written for the landed fish.
    assert game.logbook.count() == 1
    entry = game.logbook.entries[-1]
    assert "species" in entry and "length" in entry

    # Render the catch card, then dismiss it back to navigation.
    game.frame(DT_SIM, [])
    game.frame(DT_SIM, ["space"])
    assert isinstance(game.top, NavigationState)
    assert game.boat.anchored is False


def test_navigation_grounding_and_border_block():
    from mangrove.states.navigation import NavigationState

    game = _headless_game()
    game.push(NavigationState(game))
    game.frame(DT_SIM, [])
    world = game.world

    # Find a navigable tile with a non-navigable tile to its east and drive in.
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
    # Boat could not cross onto the non-navigable tile and got spooked.
    assert game.boat.x == target[0]
    assert game.boat.spooked


def test_all_states_render_and_flush_without_exception(tmp_path: Path):
    from mangrove.states.title import TitleState
    from mangrove.states.navigation import NavigationState
    from mangrove.states.fishing import FishingState
    from mangrove.states.fight import FightState
    from mangrove.states.catch import CatchState
    from mangrove.states.guide import GuideState
    from mangrove.states.pause import PauseState

    game = _headless_game()
    game.logbook = Logbook(path=tmp_path / "logbook.json")
    entry = {
        "species": "redfish", "length": 30.0, "weight": 6.5, "day": 0,
        "time": "06:30", "phase": "dawn", "tide": "outgoing", "temp": 80,
        "pressure": 29.9, "spot": "flat", "landmark": "the Clinkers",
        "bait": "Gold Spoon", "moon": "Full",
    }
    states = [
        TitleState(game),
        NavigationState(game),
        FishingState(game, habitat="mangrove", tile=(game.boat.x, game.boat.y)),
        FightState(game, "tarpon", 60.0, near_structure=True, habitat="inlet"),
        CatchState(game, dict(entry)),
        GuideState(game, tab=0),
        PauseState(game),
    ]
    for st in states:
        game.stack.clear()
        game.push(NavigationState(game))   # a base layer for overlays
        game.push(st)
        game.frame(DT_SIM, [])             # dispatch + sim + render + flush
        game.render()                      # render + flush again
    # An explicit final flush must never raise.
    game.renderer.flush()


# -- 2. guide tabs + pause ----------------------------------------------------

def test_every_guide_tab_renders(tmp_path: Path):
    from mangrove.states.navigation import NavigationState
    from mangrove.states.guide import GuideState, _TABS

    game = _headless_game()
    game.logbook = Logbook(path=tmp_path / "logbook.json")
    game.logbook.add({"species": "snook", "length": 28, "day": 0, "time": "06:00",
                      "bait": "Topwater", "weight": 5.0})
    game.push(NavigationState(game))
    game.push(GuideState(game, tab=0))

    # Cycle through every tab with the arrow key and render each.
    for i in range(len(_TABS)):
        game.top.tab = i
        game.frame(DT_SIM, [])
    # Also scroll through every species page on the species tab.
    game.top.tab = 0
    for _ in range(len(game.species_cfg) + 1):
        game.frame(DT_SIM, ["down"])
    # Tab navigation keys don't crash and close returns to navigation.
    game.frame(DT_SIM, ["right"])
    game.frame(DT_SIM, ["left"])
    game.frame(DT_SIM, ["esc"])
    assert isinstance(game.top, NavigationState)


def test_pause_opens_and_resumes_cleanly():
    from mangrove.states.navigation import NavigationState
    from mangrove.states.pause import PauseState

    game = _headless_game()
    game.push(NavigationState(game))
    game.frame(DT_SIM, ["esc"])
    assert isinstance(game.top, PauseState)
    game.frame(DT_SIM, [])
    # Esc resumes back to navigation.
    game.frame(DT_SIM, ["esc"])
    assert isinstance(game.top, NavigationState)


# -- 3. bait cycling ----------------------------------------------------------

def test_cycle_all_baits_in_fishing():
    from mangrove.states.navigation import NavigationState
    from mangrove.states.fishing import FishingState

    game = _headless_game()
    game.push(NavigationState(game))
    game.push(FishingState(game, habitat="flat", tile=(game.boat.x, game.boat.y)))
    order = game.bait_order
    assert len(order) >= 1
    for i in range(len(order)):
        game.frame(DT_SIM, [str(i + 1)])
        assert game.current_bait == order[i]
    # Digits past the bait list are ignored (no crash, bait unchanged).
    last = game.current_bait
    game.frame(DT_SIM, ["9"])
    assert game.current_bait == last


# -- 4. too-small terminal size gate -----------------------------------------

def test_size_gate_renders_resize_screen(tmp_path: Path):
    from mangrove.states.title import TitleState
    from mangrove.states.navigation import NavigationState
    from mangrove.states.fight import FightState

    # A cramped terminal must show the resize notice, not crash or draw a state.
    game = _headless_game(width=40, height=12)
    game.logbook = Logbook(path=tmp_path / "logbook.json")
    assert game.too_small()

    # Pushing and framing several very different states must never raise, even
    # the ones with layout maths that would divide a tiny viewport.
    for st in (TitleState(game), NavigationState(game),
               FightState(game, "tarpon", 80.0, habitat="inlet")):
        game.stack.clear()
        game.push(st)
        game.frame(DT_SIM, [])

    # The rendered buffer carries the resize prompt text.
    text = _buffer_text(game.renderer)
    assert "resize" in text.lower()


def test_size_gate_clears_once_big_enough():
    from mangrove.states.navigation import NavigationState

    game = _headless_game(width=40, height=12)
    game.push(NavigationState(game))
    game.frame(DT_SIM, [])
    assert "resize" in _buffer_text(game.renderer).lower()

    # Grow the buffer to a playable size; the state renders normally now.
    game.renderer.resize(100, 30)
    game.frame(DT_SIM, [])
    assert not game.too_small()
    assert "resize your terminal" not in _buffer_text(game.renderer).lower()


def _buffer_text(renderer: Renderer) -> str:
    rows = []
    for y in range(renderer.height):
        rows.append("".join(cell[0] for cell in renderer._back[y]))
    return "\n".join(rows)


# -- 5. extreme environment values -------------------------------------------

def test_cold_snap_shuts_off_tarpon():
    from mangrove.bite_engine import activity_all

    cfg = load_config()
    cold = _env_snapshot(water_temp=52.0, season="winter")
    acts = activity_all(cfg.species, "inlet", cold, "Finger Mullet", cfg.bait)
    # The silver king is a tropical fish; a cold snap gates it out.
    assert acts["tarpon"] < 0.05
    assert acts["tarpon"] < acts["redfish"]


@pytest.mark.parametrize("overrides", [
    dict(water_temp=120.0),
    dict(water_temp=-15.0),
    dict(pressure_inhg=25.0, pressure_trend="falling"),   # golden window
    dict(pressure_inhg=31.5, pressure_trend="rising"),    # bluebird lockjaw
    dict(tide_flow="slack", tide_strength=0.7),           # slack tide
    dict(tide_strength=6.0),
    dict(wind_speed=55.0, cloud=1.0, rain=True),
    dict(moon_phase=0.0), dict(moon_phase=1.0),
])
def test_extreme_environment_never_breaks_outlook(overrides):
    from mangrove.bite_engine import bite_outlook, activity_all

    cfg = load_config()
    env = _env_snapshot(**overrides)
    outlook = bite_outlook(cfg.species, "flat", env, "Live Shrimp", cfg.bait)
    assert 0 <= outlook <= 5
    for value in activity_all(cfg.species, "flat", env, "Live Shrimp", cfg.bait).values():
        assert value >= 0.0


def test_falling_baro_beats_bluebird_high():
    from mangrove.bite_engine import activity

    cfg = load_config()
    golden = _env_snapshot(pressure_inhg=29.75, pressure_trend="falling")
    bluebird = _env_snapshot(pressure_inhg=30.35, pressure_trend="rising")
    a_gold = activity("redfish", cfg.species["redfish"], "flat", golden,
                      "Live Shrimp", cfg.bait)
    a_blue = activity("redfish", cfg.species["redfish"], "flat", bluebird,
                      "Live Shrimp", cfg.bait)
    assert a_gold > a_blue


def test_hud_renders_under_extreme_conditions():
    """The navigation HUD must format extreme env values without raising."""
    from mangrove.states.navigation import NavigationState

    game = _headless_game()
    nav = NavigationState(game)
    game.push(nav)
    nav._snap = _env_snapshot(water_temp=-20.0, wind_speed=60.0, cloud=1.0,
                              rain=True, tide_flow="slack", tide_strength=0.7,
                              pressure_inhg=31.9, pressure_trend="rising")
    game.render()  # exercises _draw_hud with the crafted snapshot


# -- 6. anchoring rules -------------------------------------------------------

def _mini_world(legend_src: dict, grid_rows: list[str]) -> World:
    legend = World._parse_legend(legend_src)
    grid = [list(row) for row in grid_rows]
    return World(grid=grid, legend=legend, landmarks=[], tide_cfg={}, default_char=".")


def test_anchoring_refuses_nonanchorable_and_too_shallow():
    legend = {
        "#": {"navigable": False, "anchorable": False, "habitat": "", "depth": 0.0},
        "s": {"navigable": True, "anchorable": True, "habitat": "flat", "depth": 0.5},
        "d": {"navigable": True, "anchorable": True, "habitat": "open", "depth": 4.0},
    }
    world = _mini_world(legend, ["###", "#sd", "###"])
    # Non-anchorable land is always refused.
    assert world.is_anchorable(0, 0, 0.5) is False
    # A shallow navigable tile is refused near low tide, allowed when it floods.
    assert world.is_anchorable(1, 1, 0.0) is False     # 0.5 ft, dried out
    assert world.is_anchorable(1, 1, 1.0) is True       # 0.5 + 1.6 ft, floated
    # A deep tile is fishable at any tide.
    assert world.is_anchorable(2, 1, 0.0) is True


def test_navigation_refuses_to_anchor_when_nothing_fishable():
    """The state must refuse (flash, stay un-anchored) when a tile isn't fishable."""
    from mangrove.states.navigation import NavigationState

    game = _headless_game()
    game.push(NavigationState(game))
    game.frame(DT_SIM, [])
    nav = game.top

    # Force the "nothing to fish / too shallow" resolution the real map never
    # reaches (its shallowest navigable tile still floats the skiff).
    nav.game.world.anchorable_here_or_adjacent = (
        lambda x, y, tide: (False, x, y, "open")
    )
    game.frame(DT_SIM, ["space"])
    assert isinstance(game.top, NavigationState)   # did NOT enter fishing
    assert game.boat.anchored is False
    assert "anchor" in nav._msg.lower()


# -- 7. fight model edge behaviours ------------------------------------------

def test_red_zone_too_long_snaps_the_line():
    cfg = load_config()
    rng = random.Random(1)
    fight = Fight("redfish", cfg.species["redfish"], 30.0, rng)
    for _ in range(10000):
        fight.update(DT_SIM, "reel")   # never let off the tension
        fight.tick_red(DT_SIM)
        if fight.done:
            break
    assert fight.done and not fight.result.landed
    assert fight.result.reason == "snapped"


def test_red_dwell_is_not_double_counted():
    """Time in the red must accumulate at the real dt, once per fixed tick.

    Regression: ``_check_end`` used to add ~1/60s of red-dwell on top of the
    ``tick_red`` accumulation, so the line snapped ~25% sooner than
    ``SNAP_LIMIT_S`` intends. Drive both calls (as ``FightState`` does) while
    pinned in the red and assert the dwell equals exactly N*dt.
    """
    from mangrove.fight import Fight, RED_ZONE, SNAP_LIMIT_S

    cfg = load_config()
    fight = Fight("redfish", cfg.species["redfish"], 30.0, random.Random(1))
    fight.tension = 1.0  # solidly in the red
    n = 10               # 0.5s of dwell < SNAP_LIMIT_S, so it must not snap yet
    for _ in range(n):
        fight.update(DT_SIM, "reel")   # reeling keeps tension pinned in the red
        fight.tick_red(DT_SIM)
        if fight.done:
            break
    assert fight.tension >= RED_ZONE
    assert not fight.done, "snapped early — red-dwell is being double-counted"
    assert abs(fight._red_time - n * DT_SIM) < 1e-6


def test_missing_the_tarpon_bow_throws_the_hook():
    cfg = load_config()
    reasons = set()
    for seed in range(12):
        rng = random.Random(seed)
        fight = Fight("tarpon", cfg.species["tarpon"], 70.0, rng)
        for _ in range(20000):
            # Deliberately never bow during a jump (reel through it).
            if fight.jumping:
                action = "reel"
            else:
                action = "reel" if fight.tension < 0.5 else "give"
            fight.update(DT_SIM, action)
            fight.tick_red(DT_SIM)
            if fight.done:
                break
        if fight.result is not None:
            reasons.add(fight.result.reason)
    assert "threw_hook" in reasons


def test_giving_line_relieves_a_run():
    import copy

    cfg = load_config()
    rng = random.Random(3)
    fight = Fight("redfish", cfg.species["redfish"], 30.0, rng)
    # Advance (idle) until a run is active.
    for _ in range(6000):
        fight.update(DT_SIM, "idle")
        if fight._run_time > 0:
            break
    assert fight._run_time > 0, "no run started to relieve"
    reeling = copy.deepcopy(fight)
    giving = copy.deepcopy(fight)
    t0 = reeling.tension
    reeling.update(DT_SIM, "reel")
    giving.update(DT_SIM, "give")
    # During a surge, giving line lowers tension while reeling raises it.
    assert giving.tension < t0 < reeling.tension


def test_redfish_lands_with_good_technique():
    cfg = load_config()
    rng = random.Random(7)
    fight = Fight("redfish", cfg.species["redfish"], 24.0, rng)
    reeling = True
    for _ in range(6000):
        if fight.jumping:
            action = "give"
        else:
            if reeling and fight.tension > 0.6:
                reeling = False
            elif not reeling and fight.tension < 0.4:
                reeling = True
            action = "reel" if reeling else "give"
        fight.update(DT_SIM, action)
        fight.tick_red(DT_SIM)
        if fight.done:
            break
    assert fight.done and fight.result.landed


# -- 8. logbook persistence + achievements + corruption ----------------------

def test_logbook_save_load_round_trip(tmp_path: Path):
    path = tmp_path / "logbook.json"
    lb = Logbook(path=path)
    lb.add({"species": "redfish", "length": 27, "day": 1, "bait": "Gold Spoon"})
    lb.add({"species": "snook", "length": 31, "day": 1, "bait": "Finger Mullet"})
    lb2 = Logbook(path=path)
    assert lb2.count() == 2
    assert lb2.personal_best("snook")["length"] == 31


def test_logbook_slam_and_tarpon_achievements(tmp_path: Path):
    lb = Logbook(path=tmp_path / "logbook.json")
    lb.add({"species": "snook", "length": 24, "day": 1})
    lb.add({"species": "redfish", "length": 27, "day": 1})
    new = lb.add({"species": "seatrout", "length": 18, "day": 1})
    assert any("Inshore Slam" in a for a in new)
    tarpon_new = lb.add({"species": "tarpon", "length": 55, "day": 2})
    assert any("Tarpon" in a for a in tarpon_new)


def test_slam_requires_same_day(tmp_path: Path):
    lb = Logbook(path=tmp_path / "logbook.json")
    lb.add({"species": "snook", "length": 24, "day": 1})
    lb.add({"species": "redfish", "length": 27, "day": 2})
    new = lb.add({"species": "seatrout", "length": 18, "day": 3})
    assert not any("Inshore Slam" in a for a in new)


@pytest.mark.parametrize("content", ["[1, 2, 3]", "42", '"nope"', "null",
                                     "{ broken json", ""])
def test_corrupt_logbook_is_handled_gracefully(tmp_path: Path, content: str):
    path = tmp_path / "logbook.json"
    path.write_text(content, encoding="utf-8")
    lb = Logbook(path=path)          # must not raise
    assert lb.count() == 0
    # And it recovers: a new catch can still be written and reloaded.
    lb.add({"species": "ladyfish", "length": 14, "day": 0})
    assert Logbook(path=path).count() == 1


# -- 9. renderer diff / resize / degrade -------------------------------------

def test_flush_twice_with_no_change_emits_nothing():
    term = blessed.Terminal(force_styling=True)
    stream = io.StringIO()
    r = Renderer(term, width=60, height=20, stream=stream)
    r.clear()
    r.put(2, 2, "steady state")
    r.flush()
    n_after_first = len(stream.getvalue())
    assert n_after_first > 0
    r.flush()  # nothing changed in the back buffer
    assert len(stream.getvalue()) == n_after_first


def test_resize_between_frames_does_not_crash():
    from mangrove.states.navigation import NavigationState

    game = _headless_game(width=100, height=30)
    game.push(NavigationState(game))
    game.frame(DT_SIM, [])
    for w, h in [(120, 40), (100, 30), (140, 50), (100, 30)]:
        game.renderer.resize(w, h)
        game.frame(DT_SIM, ["right"])
        assert game.renderer.size == (w, h)


def test_monochrome_and_color_degrade_paths_render():
    from mangrove.states.navigation import NavigationState

    game = _headless_game()
    game.push(NavigationState(game))

    # Force the monochrome path: styles collapse to plain characters.
    game.renderer.mono = True
    game.frame(DT_SIM, [])
    game.renderer.flush()

    # Force the coloured path: escape codes are emitted for fg/bg cells.
    game.renderer.mono = False
    game.renderer.full_repaint()
    game.frame(DT_SIM, [])
    game.renderer.flush()


def test_unicode_glyphs_survive_the_buffer():
    """Multibyte glyphs used across the UI round-trip through the buffer."""
    term = blessed.Terminal(force_styling=True)
    r = Renderer(term, width=30, height=3, stream=io.StringIO())
    r.clear()
    r.put(0, 0, "▓≈♣●○▲☾☽")     # tiles + moon symbols used by the real UI
    assert r._back[0][0][0] == "▓"
    assert r._back[0][2][0] == "♣"
    r.flush()  # emitting them must not raise


# -- 10. startup / size-gate import smoke ------------------------------------

def test_module_imports_and_startup_helpers():
    import mangrove.__main__ as m

    config = load_config()
    # Seed resolution and the size check never raise headlessly.
    seed = m._resolve_seed(config)
    assert isinstance(seed, int)

    class _FakeTerm:
        width = 40
        height = 12

    assert m._size_ok(_FakeTerm(), 100, 30) is False
    assert m._size_ok(type("T", (), {"width": 120, "height": 40})(), 100, 30) is True
