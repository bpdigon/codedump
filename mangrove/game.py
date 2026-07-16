"""The fixed-timestep game loop, the state stack, and the owning ``Game``.

Architecture per plan section 3: a 20 Hz fixed-timestep simulation with
decoupled rendering, driven by a stack of states so pause/guide can overlay the
live game. The :class:`Game` owns the :class:`~mangrove.clock.Clock`,
:class:`~mangrove.environment.Environment`, :class:`~mangrove.world.World`, the
renderer, input handler, RNG and config, and restores the terminal cleanly via a
``try/finally`` even on a crash.
"""

from __future__ import annotations

import random
import time
from pathlib import Path
from typing import Optional

from .clock import Clock
from .config import Config, load_config
from .environment import Environment
from .input import InputHandler
from .logbook import Logbook
from .renderer import Renderer
from .world import Boat, Camera, World

# Real seconds per simulation tick (20 Hz). Matches game.yaml `dt_sim`.
DT_SIM = 1.0 / 20.0


class State:
    """Base class for stack states; subclasses override the hooks they need."""

    #: If True, the state below this one still renders first (overlay states).
    transparent: bool = False

    def __init__(self, game: "Game") -> None:
        self.game = game

    def on_enter(self) -> None:  # pragma: no cover - trivial
        pass

    def on_exit(self) -> None:  # pragma: no cover - trivial
        pass

    def handle_input(self, keys: list[str]) -> None:  # pragma: no cover
        pass

    def update(self, dt: float) -> None:  # pragma: no cover
        pass

    def render(self, renderer: Renderer) -> None:  # pragma: no cover
        pass


class StateStack:
    """A stack of :class:`State` objects; the top receives update/render/input."""

    def __init__(self) -> None:
        self._stack: list[State] = []

    def __len__(self) -> int:
        return len(self._stack)

    @property
    def top(self) -> Optional[State]:
        return self._stack[-1] if self._stack else None

    def push(self, state: State) -> None:
        self._stack.append(state)
        state.on_enter()

    def pop(self) -> Optional[State]:
        if not self._stack:
            return None
        state = self._stack.pop()
        state.on_exit()
        return state

    def replace(self, state: State) -> None:
        self.pop()
        self.push(state)

    def clear(self) -> None:
        while self._stack:
            self.pop()

    def visible_chain(self) -> list[State]:
        """States to render bottom-up, honouring transparent overlays."""
        if not self._stack:
            return []
        idx = len(self._stack) - 1
        while idx > 0 and self._stack[idx].transparent:
            idx -= 1
        return self._stack[idx:]


class Game:
    """Owns every subsystem and runs the main loop."""

    def __init__(
        self,
        config: Config | None = None,
        term=None,
        seed: int | None = None,
        renderer: Renderer | None = None,
        map_name: str = "newsmyrna",
    ) -> None:
        self.config = config or load_config()
        self.seed = seed if seed is not None else random.randrange(2**31)
        self.rng = random.Random(self.seed)

        # Terminal + renderer + input.
        if term is None:
            import blessed
            term = blessed.Terminal()
        self.term = term
        self.renderer = renderer or Renderer(term)
        self.input = InputHandler(term)

        # Core simulation.
        self.season = str(self.config.get("game.season", self.config.game.get("season", "summer")))
        time_scale = float(self.config.get("game.time_scale_real_min_per_day", 12))
        self.clock = Clock(time_scale_real_min_per_day=time_scale)
        self.environment = Environment(
            self.clock, self.config.weather, seed=self.seed, season=self.season
        )

        # World + boat + camera. The map lives beside this package's config.
        map_dir = Path(__file__).resolve().parent / "config" / "map"
        self.world = World.load(
            map_dir / f"{map_name}.tiles", map_dir / f"{map_name}.meta"
        )
        sx, sy = self.world.find_start()
        self.boat = Boat(x=sx, y=sy)
        vw = int(self.config.get("game.viewport_cols", 90))
        vh = int(self.config.get("game.viewport_rows", 24))
        self.camera = Camera(vw, vh, self.world.width, self.world.height)
        self.camera.center_on(sx, sy)

        # Species / bait config the states pass straight to the bite engine.
        self.species_cfg: dict = self.config.species
        self.bait_cfg: dict = self.config.bait
        self.bait_order = self._bait_order()
        self.current_bait = self.bait_order[0] if self.bait_order else "Live Shrimp"

        # Minimum playable terminal; below this the render path shows a resize
        # notice instead of letting states draw garbage or crash (plan §2/§11).
        self.min_cols = int(self.config.get("game.min_cols", 100))
        self.min_rows = int(self.config.get("game.min_rows", 30))

        self.logbook = Logbook()
        self.stack = StateStack()
        self.running = False

    # -- config helpers -----------------------------------------------------

    def _bait_order(self) -> list[str]:
        baits = (self.bait_cfg or {}).get("baits", {}) or {}
        items = sorted(baits.items(), key=lambda kv: kv[1].get("order", 99))
        return [name for name, _ in items] or ["Live Shrimp"]

    @property
    def base_ttb(self) -> float:
        return float(self.config.get("game.base_ttb", 25))

    # -- environment convenience -------------------------------------------

    def tide_influence_here(self) -> float:
        return self.world.tide_influence_at(self.boat.x, self.boat.y)

    def snapshot(self, tide_influence: float | None = None):
        ti = self.tide_influence_here() if tide_influence is None else tide_influence
        return self.environment.snapshot(tide_influence=ti)

    # -- stack helpers ------------------------------------------------------

    @property
    def top(self) -> Optional[State]:
        return self.stack.top

    def push(self, state: State) -> None:
        self.stack.push(state)

    def pop(self) -> None:
        self.stack.pop()
        if not len(self.stack):
            self.running = False

    def replace(self, state: State) -> None:
        self.stack.replace(state)

    def quit(self) -> None:
        self.running = False

    # -- frame primitives (also used by headless tests) ---------------------

    def dispatch_keys(self, keys: list[str]) -> None:
        # Always dispatch (even empty) so states can detect key-release for
        # continuous actions like reeling / holding a movement key.
        top = self.top
        if top is not None:
            top.handle_input(keys)

    def sim_step(self, dt: float) -> None:
        """Advance clock + environment + the top state's update by ``dt``."""
        self.clock.update(dt)
        self.environment.update(dt)
        top = self.top
        if top is not None:
            top.update(dt)

    def too_small(self) -> bool:
        """True when the renderer is below the minimum playable size."""
        w, h = self.renderer.size
        return w < self.min_cols or h < self.min_rows

    def _render_resize_notice(self) -> None:
        """Draw a 'please resize' screen in place of the current state."""
        from . import ui

        r = self.renderer
        w, h = r.size
        msg = f"Please resize your terminal to at least {self.min_cols}x{self.min_rows}."
        cur = f"(currently {w}x{h})"
        row = max(0, h // 2)
        r.put(max(0, ui.center(msg, w)), row, msg[:w], ui.WHITE, ui.BLACK)
        if h > 1:
            r.put(max(0, ui.center(cur, w)), min(h - 1, row + 1), cur[:w],
                  ui.DIM, ui.BLACK)

    def render(self) -> None:
        self.renderer.clear()
        if self.too_small():
            self._render_resize_notice()
            self.renderer.flush()
            return
        for state in self.stack.visible_chain():
            state.render(self.renderer)
        self.renderer.flush()

    def frame(self, dt: float, keys: list[str] | None = None) -> None:
        """One convenience frame: input -> fixed sim steps -> render."""
        self.dispatch_keys(keys or [])
        acc = dt
        while acc >= DT_SIM - 1e-9:
            self.sim_step(DT_SIM)
            acc -= DT_SIM
        if acc > 1e-6:
            self.sim_step(acc)
        self.render()

    # -- the real-time loop -------------------------------------------------

    def run(self, initial_state: State | None = None) -> None:
        """Run the blocking main loop until the stack empties or quit."""
        if initial_state is not None:
            self.push(initial_state)
        self.running = True
        term = self.term
        accumulator = 0.0
        last = time.monotonic()
        try:
            with term.fullscreen(), term.cbreak(), term.hidden_cursor():
                self.renderer.hard_clear()
                while self.running and len(self.stack):
                    now = time.monotonic()
                    frame = min(0.25, now - last)  # clamp huge stalls
                    last = now
                    accumulator += frame

                    keys = self.input.poll(timeout=0.001)
                    self.dispatch_keys(keys)

                    steps = 0
                    while accumulator >= DT_SIM and steps < 8:
                        self.sim_step(DT_SIM)
                        accumulator -= DT_SIM
                        steps += 1
                    if accumulator > DT_SIM * 8:
                        accumulator = 0.0

                    if self.renderer.maybe_resize():
                        self.renderer.hard_clear()
                    self.render()

                    # Cap the frame rate to be kind to the CPU.
                    time.sleep(0.004)
        finally:
            # Belt-and-braces terminal restore even if blessed contexts didn't.
            try:
                print(term.normal + term.clear + term.home, end="", flush=True)
            except Exception:  # pragma: no cover - closed stream
                pass
