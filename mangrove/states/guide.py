"""Field Guide overlay: species/factor readouts, reading-the-water, controls,
and the logbook — all driven from the SAME config the BiteEngine uses so the
codex can never drift from actual behaviour (plan section 9)."""

from __future__ import annotations

from ..game import State
from .. import art, ui

_TABS = ["Species", "Reading the Water", "How Catch Works", "Controls", "Logbook"]

_BLURB = {
    "snook": "Temperature-obsessed ambush predator. Hugs mangroves, docks and "
             "inlets, wants moving water and low light. Shuts off in the cold.",
    "redfish": "Cold-tolerant flats bruiser. Tails on shallow grass and oyster "
               "at first light; slides to holes when hot. Loves the outgoing.",
    "tarpon": "The Silver King. Needs warm water (~75F+), rolls on strong tides "
              "in channels and passes. Crepuscular; cloud cover keeps it up.",
    "seatrout": "Grass-flat staple. Soft mouth, easy fight — the tutorial fish.",
    "black_drum": "Shellfish crusher around docks and oyster; loves live shrimp.",
    "ladyfish": "Acrobatic nuisance-in-a-good-way; fast, jumpy, everywhere.",
    "jack_crevalle": "Blunt-headed brawler that runs bait to the surface.",
}

_HAB_NAME = {
    "flat": "grass flat", "oyster": "oyster bar", "mangrove": "mangrove",
    "channel": "channel", "inlet": "inlet", "pothole": "pothole",
    "open": "open water", "dock": "dock",
}


class GuideState(State):
    transparent = False

    def __init__(self, game, tab: int = 0) -> None:
        super().__init__(game)
        self.tab = tab
        self._species_keys = list(game.species_cfg.keys())
        self._sp_idx = 0

    def handle_input(self, keys: list[str]) -> None:
        for key in keys:
            if key in ("esc", "g", "q"):
                self.game.pop()
            elif key in ("right", "d", "tab"):
                self.tab = (self.tab + 1) % len(_TABS)
            elif key in ("left", "a"):
                self.tab = (self.tab - 1) % len(_TABS)
            elif key in "12345":
                self.tab = min(int(key) - 1, len(_TABS) - 1)
            elif key in ("up", "w") and self.tab == 0:
                self._sp_idx = (self._sp_idx - 1) % len(self._species_keys)
            elif key in ("down", "s") and self.tab == 0:
                self._sp_idx = (self._sp_idx + 1) % len(self._species_keys)

    def render(self, r) -> None:
        w, h = r.size
        r.clear(ui.WHITE, ui.BLACK)
        ui.draw_box(r, 0, 0, w, h, ui.CYAN, bg=ui.BLACK)
        title = "  FIELD GUIDE  "
        r.put(ui.center(title, w), 0, title, ui.GOLD, ui.BLACK)

        # Tab bar.
        x = 3
        for i, name in enumerate(_TABS):
            sel = i == self.tab
            label = f" {name} "
            r.put(x, 1, label, ui.BLACK if sel else ui.WHITE,
                  ui.GOLD if sel else ui.DARK)
            x += len(label) + 1
        r.put(3, h - 1, " [←/→] tab  [↑/↓] species  [G]/[Esc] close ", ui.DIM, ui.BLACK)

        body_y = 3
        if self.tab == 0:
            self._render_species(r, body_y)
        elif self.tab == 1:
            self._render_text(r, body_y, _READING)
        elif self.tab == 2:
            self._render_text(r, body_y, _HOWTO)
        elif self.tab == 3:
            self._render_text(r, body_y, _CONTROLS)
        else:
            self._render_logbook(r, body_y)

    # -- species tab --------------------------------------------------------

    def _render_species(self, r, y0: int) -> None:
        w, _ = r.size
        key = self._species_keys[self._sp_idx]
        cfg = self.game.species_cfg.get(key, {})
        name = key.replace("_", " ").title()
        r.put(3, y0, f"◄ {name} ►   ({self._sp_idx + 1}/{len(self._species_keys)})",
              ui.YELLOW, ui.BLACK)

        portrait = art.load(key).get("portrait", [])
        for i, line in enumerate(portrait[:6]):
            r.put(w - 46, y0 + 1 + i, line[:44], ui.SILVER, ui.BLACK)

        blurb = _BLURB.get(key, "")
        for i, line in enumerate(_wrap(blurb, min(60, w - 8))):
            r.put(3, y0 + 2 + i, line, ui.WHITE, ui.BLACK)

        y = y0 + 5
        size = cfg.get("size_inches", {})
        r.put(3, y, f"Size: {size.get('min','?')}–{size.get('max','?')}\" "
                    f"(typical {size.get('mode','?')}\")", ui.SAND, ui.BLACK)
        y += 2

        # Temperature band.
        curve = cfg.get("temp_curve", [])
        best = _best_temp(curve)
        r.put(3, y, "Temperature:", ui.CYAN, ui.BLACK)
        r.put(17, y, _temp_bar(curve), ui.WHITE, ui.BLACK)
        r.put(17 + 26, y, f" best ~{best}", ui.GREEN, ui.BLACK)
        y += 1

        # Time-of-day.
        r.put(3, y, "Time of day:", ui.CYAN, ui.BLACK)
        r.put(17, y, _named_bars(cfg.get("time", {}),
                                 ["dawn", "day", "dusk", "night"]), ui.WHITE, ui.BLACK)
        y += 1

        # Tide.
        r.put(3, y, "Tide:", ui.CYAN, ui.BLACK)
        r.put(17, y, _named_bars(cfg.get("tide", {}),
                                 ["incoming", "outgoing", "slack"]), ui.WHITE, ui.BLACK)
        y += 1

        # Habitats (top affinities).
        hab = cfg.get("habitat", {})
        top = sorted(hab.items(), key=lambda kv: kv[1], reverse=True)[:4]
        hs = "  ".join(f"{_HAB_NAME.get(k,k)} x{v:.1f}" for k, v in top)
        r.put(3, y, "Best habitat:", ui.CYAN, ui.BLACK)
        r.put(17, y, hs[: w - 20], ui.WHITE, ui.BLACK)
        y += 1

        # Pressure / moon / season.
        r.put(3, y, "Weather:", ui.CYAN, ui.BLACK)
        r.put(17, y, f"pressure sensitivity {cfg.get('pressure_sensitivity',1.0):.1f}"
                     f"   moon bonus {cfg.get('moon_bonus',0.0):.2f}", ui.WHITE, ui.BLACK)
        y += 1
        seas = cfg.get("season", {})
        ss = "  ".join(f"{k[:3]} x{v:.1f}" for k, v in seas.items())
        r.put(3, y, "Season:", ui.CYAN, ui.BLACK)
        r.put(17, y, ss, ui.WHITE, ui.BLACK)
        y += 2

        # Bait.
        r.put(3, y, "Bait:", ui.CYAN, ui.BLACK)
        bait = cfg.get("bait", {})
        bs = "  ".join(f"{k} x{v:.1f}" for k, v in bait.items())
        for i, line in enumerate(_wrap(bs, w - 20)):
            r.put(17, y + i, line, ui.WHITE, ui.BLACK)

    # -- logbook tab --------------------------------------------------------

    def _render_logbook(self, r, y0: int) -> None:
        w, _ = r.size
        lb = self.game.logbook
        r.put(3, y0, f"Total catches: {lb.count()}", ui.YELLOW, ui.BLACK)
        y = y0 + 2
        r.put(3, y, "Personal bests:", ui.CYAN, ui.BLACK)
        y += 1
        pbs = lb.personal_bests()
        if not pbs:
            r.put(5, y, "(nothing logged yet — go catch something!)", ui.DIM, ui.BLACK)
            y += 1
        for sp, e in pbs.items():
            r.put(5, y, f"{sp.replace('_',' ').title():16} "
                        f"{e.get('length',0):.1f}\"  ~{e.get('weight',0):.1f}lb  "
                        f"(Day {e.get('day','?')})", ui.WHITE, ui.BLACK)
            y += 1
        y += 1
        r.put(3, y, "Recent:", ui.CYAN, ui.BLACK)
        y += 1
        for e in lb.recent(6):
            r.put(5, y, f"Day {e.get('day','?')} {e.get('time','')}  "
                        f"{e.get('length',0):.0f}\" {e.get('species','?').replace('_',' ')}"
                        f"  on {e.get('bait','')}", ui.WHITE, ui.BLACK)
            y += 1
        y += 1
        r.put(3, y, "Achievements:", ui.GOLD, ui.BLACK)
        y += 1
        if not lb.achievements:
            r.put(5, y, "(none yet)", ui.DIM, ui.BLACK)
        for ach in lb.achievements:
            r.put(5, y, f"🏆 {ach}", ui.GOLD, ui.BLACK)
            y += 1

    # -- static text tabs ---------------------------------------------------

    def _render_text(self, r, y0: int, text: str) -> None:
        w, _ = r.size
        y = y0
        for para in text.strip("\n").split("\n"):
            for line in _wrap(para, w - 8) or [""]:
                r.put(3, y, line, ui.WHITE, ui.BLACK)
                y += 1


def _wrap(text: str, width: int) -> list[str]:
    words = text.split()
    lines: list[str] = []
    cur = ""
    for word in words:
        if len(cur) + len(word) + 1 > width:
            if cur:
                lines.append(cur)
            cur = word
        else:
            cur = f"{cur} {word}".strip()
    if cur:
        lines.append(cur)
    return lines


def _best_temp(curve: list) -> str:
    if not curve:
        return "?"
    best = max(curve, key=lambda p: p[1])
    return f"{best[0]:.0f}°F"


def _temp_bar(curve: list, width: int = 24) -> str:
    """A mini sparkline of the temp multiplier across the curve range."""
    if not curve:
        return "n/a"
    lo, hi = curve[0][0], curve[-1][0]
    spark = " ▁▂▃▄▅▆▇█"
    out = []
    for i in range(width):
        t = lo + (hi - lo) * i / (width - 1)
        m = _interp(curve, t)
        idx = min(len(spark) - 1, int(m / 1.5 * (len(spark) - 1)))
        out.append(spark[idx])
    return "".join(out)


def _named_bars(table: dict, order: list[str]) -> str:
    parts = []
    for k in order:
        v = table.get(k, 1.0)
        n = max(0, min(5, int(round(v / 1.6 * 5))))
        parts.append(f"{k[:4]} " + "▮" * n + "▯" * (5 - n))
    return "   ".join(parts)


def _interp(curve: list, t: float) -> float:
    if t <= curve[0][0]:
        return curve[0][1]
    if t >= curve[-1][0]:
        return curve[-1][1]
    for (t0, m0), (t1, m1) in zip(curve, curve[1:]):
        if t0 <= t <= t1 and t1 > t0:
            return m0 + (m1 - m0) * (t - t0) / (t1 - t0)
    return 1.0


_READING = """
READING THE WATER

Tide is the master switch. Water on the move — the first hours of an incoming
or outgoing tide — beats dead slack water every time. The pull is strongest near
Ponce Inlet on the east side and gentles out into the back creeks to the west.

The day turns over fast. Dawn and dusk are prime feeding windows; midday sun
pushes fish deep and into shade. Night favours snook and tarpon around light and
structure.

Water temperature is the biggest single lever. Snook and tarpon are warm-water
fish and shut down in the cold; redfish tolerate a far wider band.

Barometric pressure: a FALLING barometer ahead of a front is the golden window —
fish gorge. After the front passes the pressure spikes into a bluebird high and
the bite locks up for a day or two.

Moon: new and full moons mean spring tides — stronger flow, better feeding.

Wind and cloud: overcast keeps fish up and feeding; hard wind muddies open flats
(less so in channels and around structure).
"""

_HOWTO = """
HOW CATCH CHANCE WORKS

Every fish starts from a base bite rate. Then each condition — temperature, time
of day, tide, pressure, moon, habitat, season, sky, and your bait — multiplies
that rate up or down. Line all the factors up in a fish's favour and the water
lights up; stack them against it and it simply won't bite.

The "bite outlook" dots in the HUD are the coarse sum of that activity for the
tile you're on right now. More dots = a shorter wait and a better mix of fish.

When a bite finally comes, the fish is chosen at random but weighted by how
active each species is — so good conditions don't just shorten the wait, they
bias which fish shows up. Pick your spot and your moment, not just your lure.
"""

_CONTROLS = """
CONTROLS

TITLE
  ↑/↓ or W/S   move menu selection       Enter/E   launch the boat
  G  field guide    L  logbook           Q  quit

NAVIGATION (driving the boat)
  WASD / arrows   steer (8-way heading)  Space   drop anchor & fish
  M  toggle full minimap                 G  guide     L  logbook
  Esc  pause menu
  Running onto an oyster bar, land, or a tile too shallow for the tide runs you
  aground — a stall plus a "spooked" penalty that quiets the bite for a moment.

FISHING (at anchor)
  1-5  change bait      Space  set the hook (when it taps!)
  R  reel up / leave back to navigation  G  guide

FIGHT
  Space (hold)  reel — gains line but raises tension
  ↓ / S         give line — lowers tension, lets the fish tire the line less
  Keep tension out of the red or the line SNAPS. On a tarpon JUMP, give line!
"""
