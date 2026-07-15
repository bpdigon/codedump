# The Linesider — Inshore Snook of New Smyrna Beach

A research-driven, single-page site on inshore snook fishing around New Smyrna Beach, FL
(Indian River Lagoon, Mosquito Lagoon, Halifax River, Ponce Inlet, and the Intracoastal Waterway).

The page opens with a low-poly (CSS `clip-path` polygon) snook swimming through a swaying
seagrass bed, then presents a **cited field report** covering location, time of day, season,
weather/water conditions, bait, hook/tackle, and fish size.

## Files

| File | What it is |
|---|---|
| `index.html` | The complete self-contained website (inline CSS/JS, data embedded — no external requests, CSP-safe). |
| `data/snook-data.json` | The structured dataset that drives the report tables (source of truth). |
| `research/snook-nsb-report.md` | The full annotated research report with every claim sourced. |

## Method & honesty note

Data was gathered from public sources — FWC regulations & biology, Fishbrain, Salt Strong,
FishingBooker, local charter/guide reports, and technique references — via four parallel research
passes, then reviewed twice for accuracy and clarity.

Every claim is tagged:

- **Measured** — regulations, biology, records, numeric specs, or dated catch reports.
- **Advice** — expert/guide consensus.

There is **no** snook-specific, city-level structured dataset (Kaggle/data.gov/NOAA resolve only to
the Atlantic-coast region; Fishbrain counts are crowd-logged and all-species), so the report is an
evidence-tagged synthesis rather than a claim of measured precision. Where sources conflicted
(e.g. the winter closure end date, the circle-hook "requirement"), FWC was treated as authoritative
and the conflict is flagged in the text.

## Viewing

Open `index.html` in any modern browser. Use the **Evidence** filter in the top bar to show only
measured facts or only expert advice across every table; table headers sort. The page adapts to
light/dark theme and honors `prefers-reduced-motion`.

> Regulations change — always confirm current slot, bag, and season limits with the
> [FWC](https://myfwc.com/fishing/saltwater/recreational/snook/) before keeping a fish.
