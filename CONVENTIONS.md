# Mangrove Madness — Build Conventions (shared contract for all subagents)

This file is the authoritative interface contract. Every subagent MUST read it and
conform to the module boundaries, signatures, and data shapes below so the pieces
fit together without rework. The full design lives in `mangrove_madness_plan.md`
(uploaded separately / summarized inline in agent prompts).

## Environment
- Python 3.11+. Dependencies: `blessed`, `PyYAML`. Both are installed.
- Run as `python -m mangrove` from the repo root.
- Package root: `mangrove/`. Tests: `tests/` at repo root.
- Target terminal min size: 100x30. Degrade gracefully; never crash on small terminals.

## Golden rule: engine is pure
`clock.py`, `environment.py`, and `bite_engine.py` MUST NOT import `blessed`, do any
I/O, print, or read the keyboard. They are deterministic given inputs + seed and are
unit-tested headlessly. Rendering/input live only in `renderer.py`, `input.py`, and
`states/`.

## Module interfaces (stable contract)

### config.py
- `load_config(root: Path | None = None) -> Config` returns a `Config` dataclass/namespace
  with parsed YAML: `.game`, `.species`, `.weather`, `.bait`, plus a `.get(path, default)`.
- Loads every file under `mangrove/config/`. Fails loudly with a clear message if a file is missing.

### clock.py
- `class Clock`:
  - `__init__(self, time_scale_real_min_per_day: float, start_game_minutes: float = 5*60)`
  - `update(self, dt_real_seconds: float)` advances `game_minutes`.
  - Properties: `game_minutes: float`, `day: int` (0-based), `hour: int` (0-23),
    `minute: int`, `time_of_day_frac: float` (0..1), `phase: str` in
    {"night","dawn","day","dusk"}.
  - `hhmm() -> str` e.g. "06:14".
  - Phase boundaries: night 20:00-05:00, dawn 05:00-08:00, day 08:00-17:00, dusk 17:00-20:00.

### environment.py
- `class Environment`:
  - `__init__(self, clock: Clock, weather_cfg, seed: int, season: str = "summer")`
  - `update(self, dt_real_seconds: float)` steps tide/pressure/wind/cloud/temp/moon,
    schedules front events.
  - `snapshot(self, tide_influence: float = 1.0) -> EnvSnapshot` — an immutable dataclass
    the BiteEngine and HUD consume. Fields:
    - `water_temp: float` (°F)
    - `tide_height: float` (0..1), `tide_flow: str` in {"incoming","outgoing","slack"},
      `tide_strength: float` (~0.7..1.5, already scaled by tide_influence for `strength`),
      `tide_influence: float`
    - `pressure_inhg: float`, `pressure_trend: str` in {"falling","steady","rising"}
    - `wind_speed: float` (kt), `wind_dir: str` (compass), `cloud: float` (0..1),
      `rain: bool`
    - `moon_phase: float` (0..1, 0/1=new, 0.5=full), `moon_label: str`
    - `season: str`, `phase: str` (copied from clock), `hhmm: str`, `day: int`
  - Tide is a sine, period ~6 in-game hours. `flow` is the sign of the derivative;
    `slack` near peaks/troughs. Front events: pressure falls over hours (golden window),
    passes, then rises sharply (bluebird lockjaw decaying over 12-48 in-game hours).

### bite_engine.py — PURE, heavily unit-tested
- `activity(species_key: str, species_cfg: dict, habitat: str, env: EnvSnapshot, bait: str, bait_cfg: dict) -> float`
  multiplicative model from plan §10.4. Each `f_*` returns ~0.1..2.0; product clamped
  to a sane ceiling (e.g. 12.0).
- `activity_all(species_cfg_map, habitat, env, bait, bait_cfg) -> dict[str, float]`
- `bite_outlook(species_cfg_map, habitat, env, bait, bait_cfg) -> int` 0..5 dots
  (coarse readout of summed activity) for the HUD.
- `resolve_bite(total_activity: float, dt_ticks: float, base_ttb: float, rng: random.Random) -> bool`
  Poisson arrival: `mean_ttb = base_ttb / max(total, eps)`, `p = 1 - exp(-dt_ticks/mean_ttb)`.
- `choose_species(activity_map, rng) -> str` weighted by activity.
- Helper factor functions `f_temp, f_time, f_tide, f_pressure, f_moon, f_habitat, f_season, f_conditions, f_bait`
  each accept the species cfg + relevant env fields and return a float. Keep them
  individually testable. Use piecewise-linear interpolation for temp curves.
  `f_conditions(species_cfg, env, habitat="")` is habitat-aware: the high-wind
  penalty hits the exposed flats (grass_flat/pothole/open_water) and barely
  touches sheltered channels/structure/mangrove/inlet (plan §10.4). `activity`
  threads its `habitat` argument through to it.

### world.py — the SCROLLING world (a core deliverable)
- `class Tile`: `glyph, fg, bg, navigable, anchorable, habitat, depth`.
- `class World`:
  - `load(tiles_path, meta_path, tile_defs) -> World` classmethod. Map is a char grid
    (>= 240x140) painted in `config/map/newsmyrna.tiles`; `.meta` (YAML) carries landmarks,
    per-region depth and `tide_influence`, and the char->tile-type legend if not inline.
  - `width, height` (in tiles), `tile_at(x, y) -> Tile`.
  - `landmarks: list[(name, x, y)]`, `nearest_landmark(x, y) -> str`.
  - `tide_influence_at(x, y) -> float` (0..1; high near inlet/east, low in back creeks).
- `class Camera`: viewport that keeps the boat near center and CLAMPS at world borders.
  `world_to_screen`, `visible_rect`. Viewport ~90x24 (leave rows for HUD).
- `class Boat`: `x, y` (tile coords), `heading` (8-way), `anchored: bool`.
  Movement has a short per-step cooldown. Grounding: driving onto a non-navigable tile,
  or a tile whose `depth < current tide-adjusted min`, causes a stall + "spooked" penalty.

### renderer.py — double-buffered, flicker-free
- `class Renderer`:
  - Wraps a `blessed.Terminal`. Back buffer + front buffer of `(char, fg, bg)` cells.
  - `clear()`, `put(x, y, text, fg=None, bg=None)`, `put_cell(x,y,char,fg,bg)`,
    `flush()` (diff front vs back, emit only changed cells), `size -> (w, h)`.
  - Provides `term` for color lookups; degrade to monochrome if `number_of_colors < 256`.
  - Must be drivable headlessly in tests via a fake/`force_styling` terminal (no crash
    when not a real tty).

### input.py — non-blocking
- `class InputHandler`: wraps `term.inkey(timeout=...)`. `poll(timeout) -> list[Key]`
  draining available keys. Normalizes arrows/WASD/space/enter/esc into stable names
  ("up","left","space","enter","esc","w","a","s","d","g","l","m","e","r","1".."5", ...).

### game.py — fixed-timestep loop + state stack
- `DT_SIM = 1/20`. Accumulator loop from plan §3. `class StateStack` (push/pop/replace,
  top receives update/render/handle_input). `class Game` owns Clock, Environment, World,
  renderer, input, stack, `rng`, `config`. Clean terminal restore via try/finally.
- States implement: `handle_input(keys)`, `update(dt)`, `render(renderer)`, optional
  `on_enter/on_exit`. States are in `mangrove/states/`.

### States (mangrove/states/)
- `title.py TitleState`: animated ASCII aquarium (drifting fish sprites, bubbles,
  mangrove waterline), banner, menu `[Enter] launch [G] guide [L] logbook [Q] quit`,
  shows seed + season.
- `navigation.py NavigationState`: scrolling map render, boat, anchor (Space) only on
  anchorable+deep-enough tile, HUD bar (§8.2: time/phase/moon, tide, temp, baro+trend,
  wind/cloud, habitat+landmark, bite-outlook dots), minimap (M), grounding hazard.
  Anchor -> auto-enter FishingState.
- `fishing.py FishingState`: side-on rod scene, bait select (1..5), per-tick bite roll
  via BiteEngine, telegraph (rod twitch, `\a` bell), hookset window (Space, species-dependent
  400-900ms) -> FightState or miss.
- `fight.py FightState`: tension + stamina meters, distance; Reel (hold Space) raises
  tension + drains stamina + closes distance; give line (down) lowers tension. Red zone
  too long -> snap. Species personalities: redfish bulldog, snook structure cut-off timer
  near mangrove/structure, tarpon jump (bow/give-line window). Size roll skewed small.
  -> CatchState on land.
- `catch.py CatchState`: summary card, writes to logbook.
- `guide.py GuideState`: Field Guide reading the SAME config (species/factor readouts,
  reading-the-water, how-catch-works, controls). Overlay, pausable from anywhere.
- `pause.py PauseState`: pause menu overlay.

### logbook.py
- `class Logbook`: `add(entry: dict)`, personal bests per species, "inshore slam" +
  "tarpon landed" achievements, persists to `logbook.json` in repo root (gitignored).

### fight.py (model, separate from state)
- Pure-ish tension/stamina model class the FightState drives, params from species cfg.

## Config files (mangrove/config/)
- `game.yaml`: `time_scale_real_min_per_day` (default 12), `dt_sim`, `base_ttb`
  (in-game minutes at total=1, e.g. 25), `min_cols`, `min_rows`, `seed` (or null=random),
  `season` (default summer), viewport dims.
- `species.yaml`: per §10.4 — base, portrait ref, size_inches {min,max,mode}, temp_curve
  (list of [tempF, mult]), time, tide, habitat, pressure_sensitivity, moon_bonus,
  fight params, bait multipliers. Include snook, redfish, tarpon + bycatch
  (seatrout, black_drum, ladyfish, jack_crevalle).
- `weather.yaml`: season baselines (water temp), front frequency/curves, pressure band,
  wind/cloud ranges.
- `bait.yaml`: bait list + notes.
- `map/newsmyrna.tiles`: painted char grid, >= 240x140. Include open water, grass flats,
  potholes, oyster bars, mangrove shorelines, channels, docks, spoil islands, the inlet
  (east edge), land/border ring.
- `map/newsmyrna.meta`: YAML — tile legend (char->{glyph,fg,bg,navigable,anchorable,habitat,depth}),
  landmarks (Ponce Inlet, Tiger Shoals, Georges Bar, the Clinkers, Haulover Canal,
  Oak Hill creeks, ICW channel), depth/tide_influence regions or per-char defaults.

## assets/ascii/
- One file per creature with left/right variants: snook, redfish, tarpon (+ bycatch),
  boat, title banner, rod. Art is data.

## Testing
- `tests/test_environment.py`: tide is periodic & bounded 0..1; flow transitions;
  front event drives pressure down-then-up; temp within sane band; determinism by seed.
- `tests/test_bite_engine.py`: golden conditions — "dawn + strong outgoing + 79F + mangrove
  => snook heavily favored"; "cold snap (55F) => tarpon ~0"; outlook in 0..5; determinism.
- `tests/test_world.py` (added later): map loads, borders non-navigable, camera clamps,
  grounding detection.
- All tests run headlessly with `python -m pytest -q` (install pytest if needed) OR a
  plain `python -m tests.runner`. Prefer pytest.

## Style
- Type hints, dataclasses for value objects, docstrings on public APIs. Match surrounding
  style. No global mutable singletons. Keep functions small and testable.
