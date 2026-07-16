"""Fight model, size rolls, logbook achievements, and the catch->nav transition."""

from __future__ import annotations

import io
import random
from pathlib import Path

import blessed

from mangrove.config import load_config
from mangrove.fight import Fight, roll_size, weight_lbs
from mangrove.game import Game, DT_SIM
from mangrove.logbook import Logbook
from mangrove.renderer import Renderer


def _cfg():
    return load_config()


def test_roll_size_within_bounds():
    cfg = _cfg().species["snook"]
    rng = random.Random(1)
    lo = cfg["size_inches"]["min"]
    hi = cfg["size_inches"]["max"]
    for _ in range(500):
        s = roll_size(cfg, rng)
        assert lo <= s <= hi


def test_redfish_can_be_landed_with_good_technique():
    cfg = _cfg().species["redfish"]
    rng = random.Random(7)
    fight = Fight("redfish", cfg, size_inches=24.0, rng=rng)
    reeling = True
    for _ in range(6000):
        # Hysteresis: back off well before the red zone, then reel again.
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
    assert fight.done and fight.result.landed, fight.result


def test_weight_positive():
    assert weight_lbs("tarpon", 60) > weight_lbs("seatrout", 18)


def test_logbook_inshore_slam_and_tarpon_badge(tmp_path: Path):
    lb = Logbook(path=tmp_path / "logbook.json")
    lb.add({"species": "snook", "length": 24, "day": 1})
    lb.add({"species": "redfish", "length": 27, "day": 1})
    new = lb.add({"species": "seatrout", "length": 18, "day": 1})
    assert any("Inshore Slam" in a for a in new)
    tarpon_new = lb.add({"species": "tarpon", "length": 55, "day": 2})
    assert any("Tarpon" in a for a in tarpon_new)
    # Persistence round-trip.
    lb2 = Logbook(path=tmp_path / "logbook.json")
    assert lb2.count() == 4
    assert lb2.personal_best("redfish")["length"] == 27


def test_catch_state_logs_and_returns_to_navigation(tmp_path: Path):
    from mangrove.states.navigation import NavigationState
    from mangrove.states.fishing import FishingState
    from mangrove.states.catch import CatchState

    term = blessed.Terminal(force_styling=True)
    renderer = Renderer(term, width=100, height=30, stream=io.StringIO())
    game = Game(_cfg(), term=term, seed=3, renderer=renderer)
    game.logbook = Logbook(path=tmp_path / "logbook.json")

    game.push(NavigationState(game))
    game.push(FishingState(game, habitat="mangrove", tile=(game.boat.x, game.boat.y)))
    game.boat.anchored = True
    entry = {
        "species": "snook", "length": 30.0, "weight": 6.5, "day": 0,
        "time": "06:30", "phase": "dawn", "tide": "outgoing", "temp": 80,
        "pressure": 29.9, "spot": "mangrove", "landmark": "the Clinkers",
        "bait": "Finger Mullet", "moon": "Full",
    }
    game.push(CatchState(game, entry))
    game.frame(DT_SIM, [])          # render the card once
    game.frame(DT_SIM, ["space"])   # continue

    assert isinstance(game.top, NavigationState)
    assert game.logbook.count("snook") == 1
    assert game.boat.anchored is False
