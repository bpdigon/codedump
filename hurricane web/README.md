# Hurricane Lab

A pure HTML / CSS / JavaScript hurricane animation — no libraries, no build step.
Open `index.html` in any modern browser.

A layered particle system (outflow cirrus, log-spiral rainbands, eyewall, inner
mist) rotates differentially around the eye — inner air spins faster than outer
air, exactly like a real cyclone. Five themes restyle the same physical storm.

## Themes

| Theme | Look |
|---|---|
| **Realistic** | Satellite view: sunlit white clouds over a deep ocean, sun-angle shading, visible eye |
| **Neon Void** | Electric cyan/blue glow on black, additive blending, pulsing eye ring |
| **Doppler Radar** | NEXRAD reflectivity ramp (green → yellow → red → magenta), range rings, rotating sweep beam, scan-line CRT effect |
| **Infrared Sat** | Enhanced-IR cloud-top temperature ramp with an on-screen temperature scale bar |
| **Mariner's Chart** | Aged nautical chart: ink-stroke storm, wobbling dashed isobars, compass rose, hurricane glyph over the eye |

## Controls

- **Size** — 30–150 % storm diameter
- **Rotation** — 0.1×–3.0× spin speed
- **Intensity** — Saffir–Simpson Category 1–5: tightens the eye, deepens colors,
  speeds the rotation, adds eyewall lightning at Cat 3+, and updates the live
  telemetry (wind, pressure, eye diameter)
- **Pause / Reset**, collapsible panel
- Keyboard: `Space` pauses, `1`–`5` set the category
