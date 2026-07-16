"""Entry point: ``python -m mangrove``.

Loads config, resolves the session seed (random when the config seed is null,
printed so it can be shared/reproduced), checks the terminal is big enough
(showing a resize screen if not), then launches the game on the title screen.
"""

from __future__ import annotations

import random
import sys

from .config import load_config
from .game import Game
from .states.title import TitleState


def _resolve_seed(config) -> int:
    seed = config.get("game.seed", None)
    if seed is None:
        seed = config.game.get("seed") if isinstance(config.game, dict) else None
    if seed is None:
        seed = random.randrange(2**31)
    return int(seed)


def _size_ok(term, min_cols: int, min_rows: int) -> bool:
    return (term.width or 0) >= min_cols and (term.height or 0) >= min_rows


def _wait_for_resize(term, game, min_cols: int, min_rows: int) -> bool:
    """Show a resize prompt until the terminal is big enough. Returns False on quit."""
    with term.cbreak(), term.hidden_cursor():
        while not _size_ok(term, min_cols, min_rows):
            msg = f"Please resize your terminal to at least {min_cols}x{min_rows}."
            cur = f"(currently {term.width}x{term.height})   press Q to quit"
            sys.stdout.write(term.home + term.clear)
            sys.stdout.write(term.move_xy(0, max(0, term.height // 2)) + msg + "\n")
            sys.stdout.write(cur + "\n")
            sys.stdout.flush()
            key = term.inkey(timeout=0.3)
            if key and key.lower() == "q":
                return False
    return True


def main(argv: list[str] | None = None) -> int:
    config = load_config()
    seed = _resolve_seed(config)
    min_cols = int(config.get("game.min_cols", 100))
    min_rows = int(config.get("game.min_rows", 30))

    print(f"Mangrove Madness — session seed {seed} (season: "
          f"{config.get('game.season', 'summer')})")

    try:
        import blessed
    except ImportError:  # pragma: no cover
        print("This game needs the 'blessed' package: pip install blessed", file=sys.stderr)
        return 1

    term = blessed.Terminal()
    game = Game(config, term=term, seed=seed)

    if not _size_ok(term, min_cols, min_rows):
        if not _wait_for_resize(term, game, min_cols, min_rows):
            print(term.normal)
            return 0
        game.renderer.resize(term.width, term.height)

    game.run(TitleState(game))
    print("Tight lines! Seed was", seed)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
