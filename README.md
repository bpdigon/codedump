# 🎣 Mangrove Madness

*A terminal / ASCII-art inshore fishing game set in the New Smyrna Beach region of Florida.*

Pole a Gheenoe-style skiff around the flats and creeks north of Ponce Inlet, read the
**tide, weather, time of day, and bottom structure** to pick a spot, drop anchor, and
fight **snook, redfish, and tarpon** on a bite-and-reel minigame. The water is a puzzle,
not wallpaper — a knowledgeable angler consistently out-fishes a lucky one.

```
                     MANGROVE MADNESS — anchored at Mangrove (Oak Hill Creeks)
           Temp 79°F   ▲ INCOMING (weak)   Baro 30.05 →steady   Dawn   Bite outlook ●●●●●

                        \
                         \____          rod tip: (TAP TAP!)
                              \____
                                   \____ o
                                     |
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~|~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
 ~     ~     ~     ~     ~     ~     |     ~     ~     ~     ~     ~     ~     ~     ~     ~     ~
                                   a sharp THUMP — SET THE HOOK!
  [1]Live Shrimp* [2]Finger Mullet [3]Soft Plastic [4]Topwater [5]Gold Spoon
```

---

## Quick start

Requires **Python 3.11+** and a terminal at least **100×30** characters.

```bash
# from the repo root
pip install -r requirements.txt      # blessed + PyYAML
python -m mangrove
```

Or install as a package (adds a `mangrove` command):

```bash
pip install -e .
mangrove
```

The session **seed** and **season** print at launch and show in the title's corner — share
a seed to fish someone else's exact conditions.

---

## How to play

You start on the **title screen** (an animated ASCII aquarium). Press **Enter** to launch
the boat.

### 1. Navigate the lagoon
The world is a **scrolling 240×140 map** of the north Mosquito Lagoon / Ponce Inlet — grass
flats, sandy potholes, oyster bars, mangrove shorelines, deep channels, spoil islands, a
dock, and the inlet on the east edge. The boat stays near center; the world scrolls under
it. The bottom **HUD** shows time/phase/moon, tide state & strength, water temp, barometric
pressure + trend, wind/cloud, the habitat under your boat, the nearest landmark, and a
coarse **bite-outlook** meter (`●●●○○`) for the current tile and conditions.

Watch your depth: driving onto an **oyster bar** or a tile too shallow for the current tide
**runs you aground** and spooks the flat, suppressing bites nearby for a while.

### 2. Anchor & fish
Press **Space** on an anchorable tile (deep enough for the tide) to drop anchor and drop
into **fishing mode**. Pick your **bait** (`1`–`5`) — each nudges the odds per species and
per condition. Wait for a bite; the rod tip telegraphs it (`(nibble…)` → `(TAP TAP!)`, plus
a terminal bell). When it fires, **set the hook with Space inside a short window** —
too early misses, too late and the fish drops it.

### 3. Fight the fish
A tension-and-stamina tug-of-war:

- **Reel** (hold **Space**): pulls the fish closer and drains its stamina, but **raises line
  tension**.
- **Give line** (**↓ / S**): lowers tension; stamina recovers a little.
- Keep tension **out of the red** or the line **snaps**. **Land** the fish when its stamina
  hits zero at the boat.

Each species fights differently: **redfish** bulldog with dogged bottom runs; **snook**
explode toward cover — anchored near mangroves or a dock, you'll get a **cut-off timer** and
have to reel her out; **tarpon** *jump*, and you must **bow (give line)** in a short window
or they throw the hook. Bigger fish (rare trophies) hit harder and last longer.

### 4. Keep a logbook
Every landed fish is logged with the conditions it was caught in. Personal bests per
species, an **inshore slam** badge (snook + redfish + trout in one in-game day), and a rare
**tarpon-landed** badge persist to `logbook.json`.

### The Field Guide
Press **G** anywhere to open the in-game codex: per-species factor readouts (temperature
band, time-of-day, tide, habitat affinities, pressure/moon notes), a plain-English "reading
the water" page, an honest explanation of how catch chance is computed, and the full
keymap. **The Guide reads the same config the simulation uses, so it can never lie to you.**

---

## Controls

| Key | Navigation | Fishing | Fight |
|---|---|---|---|
| `W`/`A`/`S`/`D` or arrows | Move / turn the boat | — | `↓`/`S` give line |
| `Space` | Drop / raise anchor | Set the hook | Reel (hold) |
| `1`–`5` | — | Change bait | — |
| `R` | — | Reel up / leave | — |
| `M` | Toggle full minimap | — | — |
| `G` | Field Guide | Field Guide | — |
| `L` | Logbook | — | — |
| `Esc` | Pause menu | Pause | Pause |

---

## Why the fish behave the way they do

Bite odds come from a legible, multiplicative model (each condition multiplies a base rate
up or down), grounded in how these fish actually behave inshore:

- **Snook** — temperature-sensitive (feed ~68–82°F, shut off below ~60°F); structure/ambush
  feeders that want moving water and low light; best on strong new/full-moon tides.
- **Redfish** — more cold-tolerant; slide to channels/holes when cold or at midday, feed on
  flats, oyster bars, and potholes on tide changes (especially the first of the outgoing).
- **Tarpon** — warm-water (~75°F+), crepuscular, feed hard on strong moving tides in
  channels and along mangrove lines; cloud cover keeps them up.
- **Barometric pressure (all)** — a **falling** barometer ahead of a front is the golden
  window; a post-front bluebird high gives lockjaw for a day or two.

Stacking good conditions both **shortens the wait** and **biases the bite toward the fish
those conditions favor**.

---

## Configuration & tuning

Everything tunable is **data**, not code, under `mangrove/config/`:

| File | Contents |
|---|---|
| `game.yaml` | time scale, sim step, base time-to-bite, min terminal size, seed, season |
| `species.yaml` | every factor table (temp curves, time/tide/habitat, fight params, sizes, bait) |
| `weather.yaml` | seasonal baselines, front frequency/curves, pressure band, wind/cloud |
| `bait.yaml` | the bait list and Field-Guide notes |
| `map/newsmyrna.tiles` | the hand-painted 240×140 tile grid |
| `map/newsmyrna.meta` | tile legend, landmarks, depth & tide-influence |

ASCII art lives in `mangrove/assets/ascii/*.txt` — edit it without touching code.

---

## Architecture

A classic **fixed-timestep simulation (20 Hz) with decoupled rendering**, driven by a state
stack (title → navigation → fishing → fight → catch, with guide/pause overlays). The
deterministic, unit-tested heart — `clock.py`, `environment.py`, `bite_engine.py` — is kept
free of any rendering or input code. A hand-rolled **double-buffered renderer** diffs frames
and writes only changed cells (no flicker), degrading to monochrome on limited terminals.

```
mangrove/
  __main__.py  game.py  clock.py  environment.py  bite_engine.py
  world.py  fight.py  renderer.py  input.py  logbook.py  ui.py  art.py
  states/  title  navigation  fishing  fight  catch  guide  pause
  config/  game.yaml  species.yaml  weather.yaml  bait.yaml  map/
  assets/ascii/
tests/   test_environment  test_bite_engine  test_world  test_fight_logbook  test_integration
```

## Testing

```bash
pip install pytest
python -m pytest -q      # 83 tests: engine curves, bite math, world/camera, fight, logbook, and a full headless vertical slice
```

## Cross-platform notes

- Built on **`blessed`**, strongest on macOS/Linux.
- On **Windows**, run under **Windows Terminal** or WSL (not legacy conhost) for correct
  colors and Unicode. The game detects terminal size and color support at launch, shows a
  "please resize" screen below 100×30, and degrades to monochrome without 256-color support.

## License

MIT.
