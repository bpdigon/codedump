# Mangrove Madness — Game Design & Technical Plan

*A terminal / ASCII-art inshore fishing game set in the New Smyrna Beach region of Florida.*
*Version 1.0 — planning document. Do not implement from this file directly in isolation; hand it to Claude Code and decompose into the per-system work packages listed in §14.*

---

## 0. How to use this document

This is a **design + technical spec**, not code. It is written so it can be split into independent work packages (each section marked with a 🧩 can become one Claude Code sub-task / subagent). Numbers given (multipliers, timings, sizes) are **starting values chosen to feel good**, not physics — they are meant to be dropped into a config file and tuned. Every tunable lives in one `config/` location (§12) so balancing never requires touching game logic.

**One-line pitch:** You pole a Gheenoe around the flats and creeks north of Ponce Inlet, read the tide, weather, time of day, and bottom structure to pick a spot, drop anchor, and fight snook, redfish, and tarpon on a bite-and-reel minigame.

---

## 1. Design pillars

1. **The water is a puzzle, not wallpaper.** Where and *when* you anchor should matter as much as any twitch skill. Bite odds come from a real, legible system (tide × time × weather × temperature × pressure × structure), so a knowledgeable player consistently out-fishes a random one.
2. **Authentic but readable.** Grounded in how these fish actually behave (see §6 research basis), but surfaced through a clear in-game **Field Guide** so the player can learn the rules.
3. **Terminal-native feel.** Monospace ASCII, keyboard-only, low-fi charm. Runs in any decent terminal.
4. **Short, repeatable sessions.** A rapid day/night cycle means conditions turn over fast; "one more anchor" loop.

---

## 2. Technology stack 🧩

**Primary recommendation: Python 3.11+ with the `blessed` terminal library.**

| Concern | Choice | Why |
|---|---|---|
| Language | Python 3.11+ | Fast to build, easy for Claude Code to iterate on, great for config-driven design. |
| Terminal I/O | `blessed` | Cursor positioning, 256-color, and **non-blocking key input** (`term.inkey(timeout=…)`) — exactly what a real-time game loop needs. |
| Rendering | Hand-rolled double buffer (see §11) | Avoids flicker; only redraws changed cells. |
| Data / config | `PyYAML` (or plain `json`) | Species, map, and tuning live as data, not code. |
| Randomness | `random` seeded per-session | Reproducible bite tests. |
| Packaging | `pyproject.toml`, run as `python -m mangrove` | Simple. |

**Alternatives** (note in README, don't build all):
- `curses` (stdlib) — Unix-native, zero dependency, but Windows needs `windows-curses` and the API is lower-level.
- `Textual`/`Rich` — beautiful, but widget/event-driven; it fights a tight fixed-timestep game loop. Fine for the **menus and Field Guide**, awkward for the live map/fight.
- Rust + `ratatui`/`crossterm` — best performance and the "right" long-term tool, higher barrier. Consider only if the team wants it.

**Cross-platform note:** `blessed` is strongest on macOS/Linux. On Windows, target **Windows Terminal** (not legacy conhost) or run under WSL. Flag this in the README and detect terminal size / color support at startup, degrading gracefully to monochrome + ASCII-only if needed.

**Minimum terminal:** 100×30 characters. Detect at launch; if smaller, show a "please resize" screen rather than rendering garbage.

---

## 3. Architecture overview 🧩

A classic **fixed-timestep simulation with decoupled rendering**, driven by a **state machine**.

```
main()
 └─ Game (owns Clock, Environment, World, Player, InputHandler, Renderer, StateStack)
     loop:
       now = time.monotonic()
       handle_input()                 # non-blocking, drains key queue
       while accumulator >= DT_SIM:    # DT_SIM = 1/20 s (20 Hz sim)
           current_state.update(DT_SIM)
           accumulator -= DT_SIM
       current_state.render(renderer)  # render as fast as frame budget allows
       renderer.flush()                # diff + write changed cells only
```

**States (a stack, so pause/guide overlay the game):**

| State | Purpose |
|---|---|
| `TitleState` | Landing page with swimming-fish animation (§7). |
| `NavigationState` | Overhead map, boat driving, anchor (§8). |
| `FishingState` | Bite indicator + hookset (§10.1–10.2). |
| `FightState` | Reel-in tug-of-war (§10.3). |
| `CatchState` | "You landed a 34" redfish!" summary card, add to logbook. |
| `GuideState` | Field Guide / codex overlay, pausable from anywhere (§9). |
| `PauseState` | Pause menu. |

**Core systems (updated by states, not by each other directly):**
- `Clock` — real→game time scaling, day/night, drives everything temporal.
- `Environment` — tide, weather, wind, cloud, water temp, barometric pressure, moon phase.
- `World` — the tile map, camera/viewport, landmarks, the boat entity.
- `BiteEngine` — pure function: `(species, tile, environment, clock, bait) → activity score` and bite resolution (§10.4). **Deterministic given inputs + seed** so it can be unit-tested.
- `Logbook` — caught fish history, personal bests, stats.

Keep `BiteEngine` and `Environment` **free of any rendering or input code** — they're the testable heart of the game.

---

## 4. The world map 🧩

### 4.1 Setting
The **north end of Mosquito Lagoon / Ponce de Leon (New Smyrna) Inlet**. This area is real, tidal at the north end (fed by the inlet on a ~6-hour cycle), and packed with the exact structure that drives the fishing: oyster bars, grass and sandy flats, sandy "potholes," mangrove shorelines, spoil islands, deeper channels/holes, and backwater creeks. Named landmarks to scatter on the map for flavor: **Ponce Inlet**, **Tiger Shoals**, **Georges Bar**, **the Clinkers** (spoil islands), **Haulover Canal**, **Oak Hill creeks**, **the ICW channel**.

### 4.2 Structure
- **World grid** larger than the screen — e.g. **240 × 140 tiles** — with a **scrolling camera viewport** (roughly 90×24 visible, leaving room for the HUD). The boat stays near center; the world scrolls under it.
- **Borders**: the world is ringed by land / marsh / "out of bounds" tiles the boat can't enter, plus a hard clamp on the camera. The inlet (east edge) and a couple of creek mouths are visually "open" but blocked by an invisible boundary so the play area stays bounded but feels like it continues. Give the player a generous but finite area — big enough that exploration matters, small enough to learn.
- A **minimap** (small, corner of the nav HUD) shows the whole world with the boat's position and discovered landmarks.

### 4.3 Tile types
Each tile has: a glyph, a color, `navigable` (can the boat occupy it), `anchorable` (can you fish it), and a **habitat tag** consumed by the BiteEngine (§10.4 habitat table).

| Tile | Glyph (example) | Navigable | Anchorable | Habitat tag | Notes |
|---|---|---|---|---|---|
| Open water | `~` | ✓ | ✓ | `open_water` | Baseline, low structure. |
| Grass flat | `"` / `,` | ✓ | ✓ | `grass_flat` | Skinny water; great early/late. |
| Sandy pothole | `°` | ✓ | ✓ | `pothole` | White holes in the grass; reds/trout sit here. |
| Oyster bar | `▒` / `#` | ✗ (hazard) | ✓ (edge only) | `oyster_bar` | Productive at all tides; **grounding hazard** if driven over at low tide. |
| Mangrove shoreline | `♣` / `&` | ✗ | ✓ (adjacent) | `mangrove` | Snook ambush cover; break-off risk in fight. |
| Channel / deep hole | `≈` (dark) | ✓ | ✓ | `channel` | Holds fish on falling tide & midday heat. |
| Dock / bridge | `=` `‖` | ✗ | ✓ (adjacent) | `structure` | Shade lines; night snook/tarpon. |
| Spoil island | `▲` | ✗ | ✓ (adjacent) | `island_point` | Points break current. |
| Inlet mouth | `≋` | ✓ | ✓ | `inlet` | Strongest current; tarpon/snook/breeder reds on outgoing. |
| No-motor zone | shaded `~` | ✓ (slow) | ✓ | inherits underlying | Idle-speed only (design flavor / optional rule). |
| Land / marsh / border | `█` `▓` | ✗ | ✗ | — | Boundary. |

### 4.4 Map authoring
Author the map as a **layered text file** (one char grid for tiles + a companion file for landmark labels and depth), loaded at startup. This lets a designer hand-paint New Smyrna's layout in a text editor. Provide **one shipped map** plus the loader so more can be added. Store a per-tile **depth** value (feet) used by the grounding/hazard check and by tide (shallow tiles "dry out" near low tide → not anchorable at that moment).

---

## 5. Time, tide & weather — the environment engine 🧩

This is the second testable heart of the game. All of it is **simulated**, seeded, and independent of rendering.

### 5.1 Rapid day cycle
- **`TIME_SCALE`** config: default **1 in-game day = 12 real minutes** → 1 in-game hour = 30 s, 1 in-game minute = 0.5 s.
- `Clock` tracks continuous `game_minutes` since start. Derive `hour`, `day`, and a **light phase**:

| Phase | Game hours | Effect hook |
|---|---|---|
| Night | 20:00–05:00 | Low light bonus for snook/tarpon (esp. near structure/lights). |
| Dawn | 05:00–08:00 | **Prime** crepuscular window (all three). |
| Day | 08:00–17:00 | Midday lull on shallow flats; fish slide deep/shade. |
| Dusk | 17:00–20:00 | **Prime** crepuscular window (all three). |

Render a sky/sun indicator and tint the water palette by phase (dawn/dusk warmer, night dark blue, day bright).

### 5.2 Tide
- **Semidiurnal-style** cycle: model tide height as a sine (optionally sum of two sines for realism) with **period ≈ 6 in-game hours** → roughly two highs / two lows per in-game day, plus a slow lunar modulation of amplitude.
- **Tide state** exposed to BiteEngine: `height` (0–1), and **`flow`** = derivative → `slack` (near peak/trough), `incoming`, `outgoing`, plus a `strength` (how fast water is moving; peaks mid-cycle).
- **Location scaling:** amplitude/strength highest near the **inlet (north/east)**, tapering toward the south/creek ends (mirrors reality: the inlet drives the pulse). Store a per-tile `tide_influence` 0–1.
- Design payoff: **moving water beats slack**; the first hours of incoming/outgoing are the best; the inlet fishes hardest on a strong outgoing.

### 5.3 Moon phase
- A `moon_phase` (0=new … 0.5=full … 1=new) advancing slowly across in-game days. **New and full → spring tides → stronger flow → better bite** (feeds tide amplitude and a small direct bite bonus, especially tarpon/snook).

### 5.4 Weather & barometric pressure
- **Season** (config, default **Summer** — best for all three species): sets the **baseline water temperature** and which species are present/likely.
- **Water temperature** `water_temp` = seasonal baseline + diurnal swing (cooler pre-dawn, warmer late afternoon) + weather offset. Drives the temperature curves in §10.4. This is the single biggest lever for snook and tarpon.
- **Barometric pressure** `pressure_inHg` drifts slowly (normal band ≈ 29.8–30.2). Periodically a **front event** schedules: pressure **falls** over several in-game hours (→ *feeding frenzy window*), the front passes (wind/rain/clouds), then pressure **rises** sharply into a post-front "bluebird" high (→ *lockjaw* for 12–48 in-game hours). Expose both the **value** and the **trend** (`falling`/`steady`/`rising`) — trend matters more than the number.
- **Wind** `wind_speed`+`dir` and **cloud cover** `cloud` (0–1): high wind muddies flats and hurts sight-conditions (small penalty on flats, less on channels/structure); cloud cover **helps** (keeps fish up, extends low-light feeding). Optional **rain**.
- Surface all of this in the HUD (§8.2) and, in plain language, in the Field Guide.

---

## 6. Research basis (why the numbers look the way they do)

The bite model is grounded in how these species actually behave inshore. Key tendencies baked into the curves:

- **Snook** — highly **temperature-sensitive**: feed well ~68–82°F, shut off below ~60°F. **Structure/ambush** feeders (mangroves, docks, bridges, inlets) that want **moving water** and low light (dawn/dusk/night). Stronger tides on **new/full moons** fish best.
- **Redfish** — more cold-tolerant; active ~70–85°F, sliding to **channels/holes** when cold or at midday and back onto **flats, oyster bars, potholes, mangroves** to feed. Most active on **tide changes, especially the first hours of outgoing**; famous for **tailing** on shallow flats early. In this region they're a year-round resident target (and catch-and-release in the lagoon).
- **Tarpon** — warm-water: essentially need **~75°F+**, peak spring–summer. **Crepuscular** (dawn/dusk) and night around lights; feed hard on **strong moving tides** (esp. outgoing) in channels, passes, along mangrove lines and drop-offs; **roll** at the surface, and **cloud cover** keeps them up.
- **Barometric pressure (all species)** — a **falling barometer ahead of a front is the golden window**; stable high pressure is decent; a **post-front bluebird high gives lockjaw** for a day or two.

These are encoded as multiplier curves, not hard rules, so conditions blend rather than gate.

---

## 7. Landing page 🧩

**Goal:** set the tone immediately with saltwater inshore fish swimming through an ASCII lagoon scene.

- Title art: **`MANGROVE MADNESS`** in a chunky ASCII/figlet banner, with a tagline ("New Smyrna Inshore").
- **Animated aquarium background:** a handful of fish sprites (snook, redfish, tarpon — small multi-cell ASCII shapes) drift left/right at different speeds/depths, wrapping around the screen; a few bubbles rise; a mangrove/waterline silhouette frames the bottom. Reuse the same render loop as the game (this is a cheap way to validate the renderer early).
- Example sprite sketches (final art in an `assets/ascii/` folder, one file per creature, each with left- and right-facing variants):

```
snook:    ><((((°>          redfish:  >=(((o>          tarpon (rolling): ~^~<))))))><~^~
```

- **Menu:** `[Enter] Launch the boat   [G] Field Guide   [L] Logbook   [Q] Quit`. Keep menu selectable with arrows too.
- Show the current build's **session seed** and **starting season** in a corner (nice for sharing/testing).

---

## 8. Navigation mode (boat driving) 🧩

### 8.1 The boat
- The player pilots a **Gheenoe-style skiff** — a small ASCII boat sprite (2–3 cells) with a **heading** (N/E/S/W or 8-way). Movement is grid-based but smooth-feeling (short cooldown per step, or free-scroll at a fixed speed).

```
boat (heading E):  [—▸]        anchored:  [⚓]
```

- **Controls:**

| Key | Action |
|---|---|
| `W`/`A`/`S`/`D` or arrows | Move / turn the boat |
| `Space` | Drop / raise **anchor** (only on an `anchorable` tile that isn't currently too shallow for the tide) |
| `E` | Enter fishing mode when anchored (or auto-enter on anchor drop — pick one; recommend **anchor → auto-enter**) |
| `M` | Toggle full minimap |
| `G` | Field Guide overlay |
| `L` | Logbook |
| `Esc` | Pause menu |

- **Hazards / rules:** driving onto an `oyster_bar` or a tile whose depth < current tide height = **run aground** (brief stall + "you spooked the flat" penalty that suppresses bites nearby for a short time). Keeps the map's structure meaningful and rewards reading depth/tide.
- **Camera:** viewport scrolls to keep the boat roughly centered, clamped at world borders.

### 8.2 HUD (bottom of screen)
A persistent status bar across the bottom shows, at a glance:

```
┌──────────────────────────────────────────────────────────────────────────┐
│ 06:14 DAWN ☾)   Tide: ▲ INCOMING (strong)   Temp 79°F   Baro 29.94 ↓falling │
│ Wind 6kt SE  ☁30%   Spot: Grass Flat nr Tiger Shoals   Bite outlook: ●●●○○  │
│ [WASD] move  [Space] anchor  [G] guide  [L] log  [Esc] menu                 │
└──────────────────────────────────────────────────────────────────────────┘
```

- Line 1: **time + phase + moon**, **tide state/strength**, **water temp**, **barometric pressure + trend arrow**.
- Line 2: **wind/cloud**, the **habitat under the boat** + nearest landmark, and a **"bite outlook" meter** — a coarse 0–5 dot readout of the *combined* activity for the current tile+conditions (this is the player-facing summary of the BiteEngine; it updates as they move and as time/tide/weather change). Consider hiding exact species odds here to preserve discovery, but the Field Guide explains the factors.
- Line 3: **context controls**.

---

## 9. The Field Guide (in-game codex) 🧩

Openable anywhere with `G`. Tabs:

1. **Species** — one page per fish (snook, redfish, tarpon, plus bycatch: spotted seatrout, black drum, ladyfish, jack crevalle). Each page shows: ASCII portrait, size range, a short blurb, and a **factor readout** — a compact table/bars showing how each variable affects *this* species:
   - Preferred **temperature band** (with "too cold / good / too warm" bar).
   - **Time-of-day** preference (dawn/day/dusk/night bars).
   - **Tide** preference (incoming/outgoing/slack, and whether it likes strong flow).
   - **Habitat** affinities (which tile types boost it).
   - **Pressure/moon/weather** notes.
2. **Reading the water** — plain-English explanation of tide, the day cycle, temperature, barometric pressure trend, moon, wind/cloud, and how "bite outlook" is computed.
3. **How catch chance works** — an honest, player-facing description of the multiplier model (§10.4) without the raw code: "Each fish starts from a base bite rate, then every condition multiplies it up or down. Line them all up and the water lights up."
4. **Controls** — full keymap for every screen.

Populate the guide **from the same config data** the BiteEngine uses (§12), so it can never drift out of sync with actual behavior. This is the feature that turns the sim from opaque RNG into a learnable game — build it early alongside the BiteEngine.

---

## 10. The fishing system

Anchoring transitions **NavigationState → FishingState** with the **anchored tile's habitat** and a snapshot of the live environment.

### 10.1 Fishing screen 🧩
Switch to a side-on / first-person-ish framing: the rod, line into the water, and a **bite indicator**.

```
                 MANGROVE MADNESS — anchored at Oyster Bar (Georges Bar)
   Temp 79°F   Outgoing (strong)   Baro 29.94 ↓   Dusk   Bite outlook ●●●●○

        \
         \____                                    rod tip: (steady)
              \____
                   \____ o
   ~~~~~~~~~~~~~~~~~~~~~|~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
        ~    ~     ~    |    ~       ~     ~      ~      ~       ~
                        |  ← line
   [1] change bait: Live Shrimp    [R] reel up / leave    [Space] set hook
```

- Player waits at anchor; the **BiteEngine** (§10.4) rolls per fishing-tick to decide *if* and *which species* bites.
- **Bait selection** (`1`/`2`/…): a few options (Live Shrimp, Finger Mullet, Soft Plastic, Topwater, Gold Spoon). Bait applies a per-species multiplier (e.g., topwater shines dawn/dusk & low light; shrimp is a broad producer; mullet skews bigger fish/tarpon-snook). Bait is a **strategic knob**, kept small.
- **Optional cast/retrieve micro-action** for engagement between bites (a gentle rhythm to keep the player active) — nice-to-have, not required for v1.

### 10.2 The bite & hookset 🧩
- When a bite fires, telegraph it: rod tip **twitches** (`(nibble…)` → `(TAP TAP!)`), an audible bell (`\a`), the line jerks. Different species telegraph differently (tarpon: a big surface **roll/boil**; redfish: a heavy steady load; snook: a sharp thump then a run toward cover).
- **Hookset window:** the player must press `Space` within a short window (e.g., 400–900 ms, species-dependent). Too early = miss; too late = fish drops it. A clean set → **FightState**. A miss returns to waiting (small chance the fish is spooked off that spot for a bit).

### 10.3 The fight (reel-in tug-of-war) 🧩
A tension-management minigame. Two coupled meters:

```
  FIGHTING: TARPON  ~ big one ~
  Line tension  [■■■■■■■□□□]  ← keep out of the RED, or the line SNAPS
  Fish stamina  [■■■■■■■■■□]  ← drain to 0 to land it
  Distance      45 ft  ──────●───────────  boat

  [Space/hold] REEL (gain line, +tension)     [↓/release] give line (−tension)
  ! TARPON JUMPS — release now or lose it !
```

Core loop:
- **Reel** (hold `Space`): pulls the fish closer (distance ↓) and drains stamina, **but raises line tension**.
- **Give line** (release / `↓`): lowers tension, distance may increase, stamina recovers slightly.
- **Tension band:** keep tension in the safe zone. Into the **red** too long → **line snaps**, fish lost. At **zero** tension during a run, the hook can pull → fish throws it.
- **Fish runs:** periodically the fish surges (tension spikes) — you must **let off**. Between runs, reel steadily.
- **Land** when **stamina hits 0** and distance ≈ boat.

**Species personality (drives the fight params in config):**

| Species | Fight character | Mechanic |
|---|---|---|
| **Redfish** | Bulldog | Heavy, steady pull; long dogged runs near bottom; forgiving tension, high stamina. |
| **Snook** | Structure-diver | Explosive first run **toward cover**; if anchored near `mangrove`/`structure`, a **cut-off timer** — reel it away from cover fast or it breaks you off on the roots. |
| **Tarpon** | Acrobat | **Jumps**: on a jump you must **bow/give line** (`↓`) in a short window or it throws the hook; huge stamina, spectacular, low land-rate → the trophy. |
| Seatrout / others | Light | Short, easy fights; quick dopamine, teach the mechanic. |

**Size → difficulty:** each hooked fish rolls a **length** from the species distribution (skewed small, rare trophies), which scales stamina and strength. Bigger = harder = better logbook entry.

### 10.4 Bite-chance engine (the math) 🧩

**Pure, deterministic, unit-tested.** For a given anchored tile and environment snapshot, compute an **activity score** per species, then resolve a bite.

**Per-species activity (multiplicative, each factor centered on 1.0):**

```
Activity(s) = Base(s)
            × f_temp(s, water_temp)
            × f_time(s, phase)
            × f_tide(s, flow, strength)
            × f_pressure(s, pressure, trend)
            × f_moon(s, moon_phase)
            × f_habitat(s, tile.habitat)
            × f_season(s, season)
            × f_conditions(s, wind, cloud, tile)   # sight/clarity, low-light bonus
            × f_bait(s, selected_bait)
```

- Each `f_*` returns a multiplier, typically **0.1 … 2.0** (a factor near 0 effectively gates that species out — e.g. snook in 55°F water).
- Clamp the product to a sane ceiling.

**Resolving bites (per fishing-tick, tick = 1 in-game minute ≈ 0.5 s real):**

```
Total = Σ Activity(s) over present species
# Expected seconds-to-bite scales inversely with Total:
mean_ttb = BASE_TTB / max(Total, ε)          # BASE_TTB tuned, e.g. 25 in-game min at Total=1
p_bite_this_tick = 1 − exp(−dt_ticks / mean_ttb)   # exponential (Poisson) arrival
if random() < p_bite_this_tick:
    species = weighted_choice(species, weights=Activity(s))
    trigger_bite(species)
```

This gives the satisfying property that **stacking good conditions shortens the wait AND biases toward the fish those conditions favor** (dawn + strong outgoing at the inlet in 79°F water → fast tarpon/snook bites; midday slack on an open flat → long waits, maybe a small trout).

**Starting factor tables** (illustrative values to seed `config/species.yaml`; tune freely):

*Temperature `f_temp` — piecewise, per species (°F):*

| Species | <55 | 55–62 | 62–68 | 68–78 | 78–85 | 85–90 | >90 |
|---|---|---|---|---|---|---|---|
| Snook | 0.05 | 0.3 | 0.8 | **1.3** | 1.1 | 0.7 | 0.4 |
| Redfish | 0.4 | 0.7 | 1.0 | **1.2** | 1.1 | 0.8 | 0.6 |
| Tarpon | 0.02 | 0.05 | 0.3 | 0.8 | **1.3** | 1.1 | 0.7 |

*Time of day `f_time`:*

| Species | Dawn | Day | Dusk | Night |
|---|---|---|---|---|
| Snook | **1.5** | 0.7 | **1.5** | 1.2 (near lights/structure) |
| Redfish | **1.4** | 0.9 | 1.2 | 0.8 |
| Tarpon | **1.5** | 0.7 | **1.4** | 1.1 (summer, lights) |

*Tide `f_tide`* (multiply a flow term by a strength term):

| flow | Snook | Redfish | Tarpon |
|---|---|---|---|
| Incoming | 1.2 | 1.2 | 1.1 |
| Outgoing | 1.3 | **1.4** | **1.4** |
| Slack | 0.5 | 0.7 | 0.5 |

…times `strength` in ~[0.7 … 1.5] (stronger moving water → higher), scaled by the tile's `tide_influence` (inlet high, back-creeks low).

*Barometric pressure `f_pressure`* (trend dominates):

| Condition | Multiplier (all species, tune per-species) |
|---|---|
| Falling ahead of front ("golden window") | **1.6** |
| Steady, normal (29.8–30.2) | 1.0 |
| High & steady (>30.2) | 0.85 |
| Sharp rising, post-front bluebird | **0.4** (lockjaw, decays back to 1.0 over 12–48 in-game h) |

*Moon `f_moon`:* new/full → up to **1.25** (esp. tarpon/snook via stronger tides); quarters → ~1.0.

*Habitat `f_habitat`* (tile → species boost):

| Habitat | Snook | Redfish | Tarpon |
|---|---|---|---|
| mangrove | **1.6** | 1.2 | 1.2 |
| oyster_bar | 1.1 | **1.6** | 0.9 |
| grass_flat | 0.9 | **1.4** | 0.8 |
| pothole | 0.8 | **1.5** | 0.7 |
| channel | 1.2 | 1.1 | **1.4** |
| inlet | **1.5** | 1.2 | **1.6** |
| structure (dock/bridge) | **1.5** | 1.0 | 1.3 |
| island_point | 1.2 | 1.2 | 1.2 |
| open_water | 0.8 | 0.8 | 0.9 |

*Conditions `f_conditions`:* cloud cover +up to 1.2 (keeps fish up); high wind on exposed **flats** −up to 0.7 (muddy/hard sight), little effect in **channels/structure**; a light low-light bonus overlaps with time-of-day.

*Bait `f_bait`:* small per-species nudges (e.g., topwater ×1.3 at dawn/dusk, ×0.8 midday; live shrimp ×1.15 broadly; finger mullet ×1.2 snook/tarpon, ×0.9 tiny fish; gold spoon ×1.2 redfish on flats).

**Presence gating:** if a species' `f_temp`×`f_season` is effectively ~0 (e.g., tarpon in a cold snap), it simply won't bite — realistic seasonal absence, no special-casing needed.

---

## 11. Rendering approach 🧩

- **Screen buffer** = a 2D array of `(char, fg, bg)` cells at terminal size. States draw into a **back buffer**; on flush, **diff against the front buffer** and emit only changed cells (move-cursor + write). This kills flicker and keeps it fast in a plain terminal.
- Hide the cursor, disable echo, use `blessed`'s fullscreen/cbreak context managers; restore terminal cleanly on exit/crash (wrap in try/finally).
- **Palette** by day phase; **degrade** to 16-color or monochrome if the terminal lacks 256-color.
- **Layers** for nav mode: water/tiles → landmarks → boat → HUD → overlays (guide/pause).
- Keep all sprites/art in `assets/ascii/*.txt` so art is data, editable without touching code.

---

## 12. Data & config layout 🧩

Everything tunable is data. Suggested tree:

```
mangrove/
  __main__.py
  game.py                 # Game loop, state stack
  clock.py                # time scaling, day phases
  environment.py          # tide, weather, pressure, moon, temp
  bite_engine.py          # pure activity/bite math  (heavily unit-tested)
  world.py                # map, tiles, camera, boat, hazards
  fight.py                # fight/tension model
  renderer.py             # double-buffered terminal renderer
  input.py                # non-blocking key handling
  logbook.py
  states/
    title.py  navigation.py  fishing.py  fight.py  catch.py  guide.py  pause.py
  config/
    game.yaml             # TIME_SCALE, DT_SIM, BASE_TTB, terminal min size, seed
    species.yaml          # every factor table in §10.4, fight params, size dists, portraits ref
    map/newsmyrna.tiles   # painted tile grid
    map/newsmyrna.meta    # landmarks, depths, tide_influence
    weather.yaml          # season baselines, front frequency/curves
    bait.yaml
  assets/ascii/           # fish sprites, boat, title banner, rod
  tests/
    test_bite_engine.py   # golden-condition assertions
    test_environment.py   # tide/pressure/temp curves
```

`species.yaml` sketch (one entry):

```yaml
snook:
  base: 1.0
  portrait: assets/ascii/snook.txt
  size_inches: {min: 18, max: 42, mode: 26}   # skewed distribution
  temp_curve:  [[55,0.05],[62,0.3],[68,0.8],[74,1.3],[82,1.1],[88,0.6],[95,0.3]]
  time:   {dawn: 1.5, day: 0.7, dusk: 1.5, night: 1.2}
  tide:   {incoming: 1.2, outgoing: 1.3, slack: 0.5}
  habitat:{mangrove: 1.6, structure: 1.5, inlet: 1.5, channel: 1.2, open_water: 0.8}
  pressure_sensitivity: 1.0
  moon_bonus: 1.15
  fight:  {stamina: 70, strength: 1.3, run_freq: 0.5, structure_seek: true, jump: false}
  bait:   {topwater: 1.3, mullet: 1.2, shrimp: 1.1, soft_plastic: 1.0, spoon: 0.9}
```

Because the **Field Guide reads these same files**, the codex is always truthful about behavior.

---

## 13. Logbook & progression (light) 🧩

- Every landed fish → an entry: species, length, weight (derived from length), the **conditions it was caught in** (time/tide/temp/pressure/spot/bait), timestamp.
- **Personal bests** per species; a **"slam"** achievement for catching snook + redfish + trout (an inshore "slam") in one in-game day; a rare **tarpon-landed** badge.
- Persist to a local `logbook.json`. Keep progression cosmetic/bragging-rights for v1 — no grind, no currency required.

---

## 14. Build roadmap — work packages for Claude Code

Each is a self-contained task (good candidate for a subagent). Rough dependency order:

1. **Skeleton & renderer** 🧩 — project scaffold, config loader, double-buffered `renderer.py`, `input.py`, the `Game` loop + `StateStack`, a do-nothing `TitleState` that proves rendering + input + clean exit. *(Unblocks everything.)*
2. **Clock & Environment** 🧩 — time scaling/day phases, tide, moon, temperature, weather/pressure with front events. Ship with `tests/test_environment.py`. *(Depends on 1's config loader.)*
3. **BiteEngine** 🧩 — the pure `activity`/`resolve_bite` functions + `species.yaml`, with `tests/test_bite_engine.py` asserting "dawn+outgoing+79°F+mangrove ⇒ snook heavily favored," "cold snap ⇒ no tarpon," etc. *(Depends on 2.)*
4. **World & Navigation** 🧩 — tile map + loader, painted New Smyrna map, camera/viewport, boat movement, anchor, grounding hazard, HUD bar with the live outlook meter, minimap. *(Depends on 1, 2, 3.)*
5. **Fishing + hookset** 🧩 — FishingState screen, bait selection, bite telegraphs, hookset window. *(Depends on 3, 4.)*
6. **Fight** 🧩 — tension/stamina model + per-species personalities (redfish bulldog, snook cut-off, tarpon jump), size rolls, CatchState. *(Depends on 5.)*
7. **Field Guide** 🧩 — codex reading from config; species/factor readouts, "reading the water," controls. *(Depends on 3; build in parallel once config exists.)*
8. **Title/landing polish** 🧩 — swimming-fish animation, menu, banner art. *(Depends on 1.)*
9. **Logbook & achievements** 🧩 — persistence, PBs, slam/tarpon badges. *(Depends on 6.)*
10. **Balancing & juice pass** 🧩 — tune every table for feel, palettes per phase, sound bells, graceful terminal degradation, README with controls + cross-platform notes.

**Vertical-slice milestone (do this first end-to-end):** boot → title → drive the boat → anchor on a mangrove edge at dawn → get a snook bite → set the hook → win/lose a fight → catch card. Everything else thickens around that spine.

---

## 15. Open questions to settle before/early in implementation

- **Season model:** single selectable season, or does season advance over many in-game days (changing which species are present)? *Recommend: selectable at start (default Summer) for v1; seasonal drift as a stretch goal.*
- **Anchor → fish:** auto-enter fishing on anchor drop, or require a second key? *Recommend auto-enter, `R` to pull up.*
- **Map size / whether the viewport scrolls** vs. a few fixed screens. *Recommend one scrolling world.*
- **Exact `TIME_SCALE`** — 12 real min/day is a starting point; playtest for the right "rapid."
- **Cast/retrieve micro-action** between bites — include in v1 or defer? *Recommend defer; ship the wait+telegraph loop first.*
- **How much of the odds to reveal** in the HUD (coarse dots) vs. keep for discovery via the Guide. *Recommend coarse dots + full explanation in Guide.*

---

## 16. Stretch goals (post-v1)

- Seasonal drift and migration (tarpon leave in winter, reds school in fall).
- More species and a bigger bait/lure economy; tackle upgrades affecting fight forgiveness.
- Live NOAA-style tide/weather flavor text; named "spots" the player can bookmark.
- Trolling-motor vs. pole vs. anchor; spooking mechanics for stealth on skinny water.
- A photo/ASCII "mount" wall for trophies; shareable seeds ("fish my conditions").
- Sound via terminal bell patterns or optional audio.

---

*End of plan. Recommended first action in Claude Code: scaffold work package #1 and the vertical-slice milestone, wiring `config/` and the double-buffered renderer before any gameplay.*
