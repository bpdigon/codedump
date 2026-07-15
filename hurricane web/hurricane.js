/* ============================================================
   HURRICANE LAB — canvas cyclone simulator
   Pure JS. A layered particle system (cirrus outflow, spiral
   rainbands, eyewall, inner mist) rotates differentially around
   the eye. Five render themes restyle the same physical storm.
   ============================================================ */

(() => {
  "use strict";

  // ----------------------------------------------------------
  // Canvas setup
  // ----------------------------------------------------------
  const canvas = document.getElementById("storm");
  const ctx = canvas.getContext("2d");
  let W = 0, H = 0, DPR = 1;

  // Pre-rendered static background per theme, rebuilt on resize
  const bgCanvas = document.createElement("canvas");
  const bgCtx = bgCanvas.getContext("2d");

  // ----------------------------------------------------------
  // Simulation state
  // ----------------------------------------------------------
  const state = {
    theme: "realistic",
    sizePct: 90,        // 30 – 150 (% of base radius)
    speedPct: 100,      // 10 – 300 (% of base angular speed)
    intensity: 3,       // Saffir–Simpson category 1 – 5
    paused: false,
    rotation: 0,        // accumulated rotation (radians of reference ring)
    time: 0,
    sweepAngle: 0,      // radar beam
    lastFrame: performance.now(),
  };

  const stormCenter = { x: 0, y: 0 };

  function baseRadius() {
    return Math.min(W, H) * 0.42 * (state.sizePct / 100);
  }

  // Eye shrinks as the storm intensifies
  function eyeRadiusNorm() {
    return 0.17 - 0.022 * (state.intensity - 1); // fraction of storm radius
  }

  // Extra punch per category: opacity, wind, colour ramp shift
  function intensityFactor() {
    return 0.55 + 0.1125 * state.intensity; // 0.66 .. 1.11
  }

  // ----------------------------------------------------------
  // Utilities
  // ----------------------------------------------------------
  const TAU = Math.PI * 2;
  const rand = (a, b) => a + Math.random() * (b - a);
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
  // Approximate gaussian, cheap
  const gauss = () => (Math.random() + Math.random() + Math.random() - 1.5) * 0.8;

  function lerpColor(c1, c2, t) {
    return [
      c1[0] + (c2[0] - c1[0]) * t,
      c1[1] + (c2[1] - c1[1]) * t,
      c1[2] + (c2[2] - c1[2]) * t,
    ];
  }

  function hexToRgb(hex) {
    const n = parseInt(hex.slice(1), 16);
    return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
  }

  // Build a colour lookup table (256 entries) from gradient stops
  function makeLUT(stops) {
    const lut = [];
    for (let i = 0; i < 256; i++) {
      const t = i / 255;
      let a = stops[0], b = stops[stops.length - 1];
      for (let s = 0; s < stops.length - 1; s++) {
        if (t >= stops[s].t && t <= stops[s + 1].t) { a = stops[s]; b = stops[s + 1]; break; }
      }
      const span = Math.max(1e-6, b.t - a.t);
      const f = clamp((t - a.t) / span, 0, 1);
      lut.push(lerpColor(hexToRgb(a.c), hexToRgb(b.c), f));
    }
    return lut;
  }

  // Soft radial sprite used for cloud puffs
  function makeBlobSprite(r, g, b, hardness = 0.12) {
    const s = 64;
    const c = document.createElement("canvas");
    c.width = c.height = s;
    const g2 = c.getContext("2d");
    const grad = g2.createRadialGradient(s / 2, s / 2, 0, s / 2, s / 2, s / 2);
    grad.addColorStop(0, `rgba(${r},${g},${b},1)`);
    grad.addColorStop(hardness, `rgba(${r},${g},${b},0.85)`);
    grad.addColorStop(0.55, `rgba(${r},${g},${b},0.28)`);
    grad.addColorStop(1, `rgba(${r},${g},${b},0)`);
    g2.fillStyle = grad;
    g2.fillRect(0, 0, s, s);
    return c;
  }

  // ----------------------------------------------------------
  // Colour LUTs
  // ----------------------------------------------------------
  // NEXRAD-style reflectivity ramp (light rain -> extreme core)
  const RADAR_LUT = makeLUT([
    { t: 0.00, c: "#0b2818" },
    { t: 0.10, c: "#04597a" },
    { t: 0.22, c: "#02fd9b" },
    { t: 0.34, c: "#02fd02" },
    { t: 0.46, c: "#018e00" },
    { t: 0.56, c: "#fdf802" },
    { t: 0.66, c: "#e5bc00" },
    { t: 0.76, c: "#fd9500" },
    { t: 0.86, c: "#fd0000" },
    { t: 0.93, c: "#bc0000" },
    { t: 1.00, c: "#f800fd" },
  ]);

  // Enhanced infrared satellite ramp (warm tops -> overshooting cold)
  const IR_LUT = makeLUT([
    { t: 0.00, c: "#241640" },
    { t: 0.18, c: "#274bd8" },
    { t: 0.36, c: "#19c8b4" },
    { t: 0.52, c: "#b8e84a" },
    { t: 0.66, c: "#ffe94a" },
    { t: 0.80, c: "#ff5f1f" },
    { t: 0.91, c: "#c40418" },
    { t: 1.00, c: "#26060b" },
  ]);

  // ----------------------------------------------------------
  // Particle system
  // ----------------------------------------------------------
  // Layers
  const L_CIRRUS = 0;   // huge faint outflow shield
  const L_BAND   = 1;   // spiral rainbands
  const L_WALL   = 2;   // eyewall ring
  const L_MIST   = 3;   // faint moat / inner swirl

  const ARMS = 5;                 // rainband arm count
  const SPIRAL_TWIST = 3.1;       // how tightly the arms wind
  const particles = [];

  // Differential rotation: inner air spins much faster
  function omega(r) {
    return 0.16 + 0.62 / (r + 0.24);
  }

  function targetCounts() {
    // scale particle budget with viewport area
    const area = (W * H) / (1440 * 900);
    const k = clamp(Math.sqrt(area), 0.55, 1.35);
    return {
      [L_CIRRUS]: Math.round(260 * k),
      [L_BAND]:   Math.round(1500 * k),
      [L_WALL]:   Math.round(480 * k),
      [L_MIST]:   Math.round(160 * k),
    };
  }

  function spawnParticle(layer, seedScatter) {
    const p = {
      layer,
      r: 0,          // radius as fraction of storm radius
      theta0: 0,     // angle offset, anchored against global rotation
      size: 1,
      alpha: 1,
      stretch: 1,    // tangential elongation
      refl: 0,       // 0..1 "reflectivity" / cloud-top depth
      shade: Math.random(),
      age: 0,
      life: rand(6, 14),
      drift: 0,      // inward drift speed
      wobble: rand(0, TAU),
    };
    resetParticle(p, seedScatter);
    return p;
  }

  function resetParticle(p, seedScatter) {
    const eyeR = eyeRadiusNorm();
    p.age = seedScatter ? rand(0, p.life) : 0;
    p.life = rand(6, 14);
    p.wobble = rand(0, TAU);

    let absTheta = 0;

    switch (p.layer) {
      case L_CIRRUS: {
        p.r = rand(0.5, 1.22);
        absTheta = rand(0, TAU);
        p.size = rand(0.16, 0.30);
        p.alpha = rand(0.025, 0.075);
        p.stretch = rand(1.4, 2.2);
        p.refl = rand(0, 0.18);
        p.drift = rand(0.002, 0.006);
        break;
      }
      case L_BAND: {
        // Anchor onto one of the log-spiral arms
        const arm = (Math.random() * ARMS) | 0;
        // bias density inward
        p.r = eyeR * 1.5 + (1 - Math.pow(Math.random(), 1.7)) * (1.05 - eyeR * 1.5);
        const armWidth = 0.10 + p.r * 0.30;
        absTheta =
          (arm / ARMS) * TAU +
          SPIRAL_TWIST * Math.log(p.r / 0.08) +
          gauss() * armWidth;
        p.size = rand(0.045, 0.13) * (0.7 + p.r * 0.8);
        p.alpha = rand(0.10, 0.30) * (1.25 - p.r * 0.55);
        p.stretch = rand(1.8, 3.4);
        p.refl = clamp(0.55 - p.r * 0.42 + Math.random() * 0.38, 0.02, 1);
        p.drift = rand(0.006, 0.016);
        break;
      }
      case L_WALL: {
        p.r = eyeR * rand(1.02, 1.75);
        absTheta = rand(0, TAU);
        p.size = rand(0.035, 0.085);
        p.alpha = rand(0.22, 0.5);
        p.stretch = rand(2.2, 4.2);
        p.refl = rand(0.72, 1);
        p.drift = rand(0.001, 0.004);
        break;
      }
      case L_MIST: {
        p.r = rand(eyeR * 0.25, eyeR * 0.95);
        absTheta = rand(0, TAU);
        p.size = rand(0.02, 0.05);
        p.alpha = rand(0.04, 0.11);
        p.stretch = rand(1.5, 2.5);
        p.refl = rand(0, 0.2);
        p.drift = 0;
        break;
      }
    }

    // Anchor against the current accumulated rotation so freshly
    // respawned particles land exactly on the (rotating) arm pattern.
    p.theta0 = absTheta - state.rotation * omega(p.r);
  }

  function rebuildParticles() {
    particles.length = 0;
    const counts = targetCounts();
    for (const layerKey of [L_CIRRUS, L_BAND, L_WALL, L_MIST]) {
      for (let i = 0; i < counts[layerKey]; i++) {
        particles.push(spawnParticle(layerKey, true));
      }
    }
    // draw back-to-front: cirrus first, eyewall last
    particles.sort((a, b) => a.layer - b.layer);
  }

  function stepParticles(dt) {
    const eyeR = eyeRadiusNorm();
    for (const p of particles) {
      p.age += dt;
      // slow inward spiral (inflow), eyewall keeps station
      if (p.layer === L_BAND || p.layer === L_CIRRUS) {
        p.r -= p.drift * dt * (state.speedPct / 100);
      }
      const tooDeep =
        (p.layer === L_BAND && p.r < eyeR * 1.15) ||
        (p.layer === L_CIRRUS && p.r < 0.4);
      if (p.age > p.life || tooDeep) resetParticle(p, false);
    }
  }

  // Fade envelope so respawns don't pop
  function envelope(p) {
    const inT = clamp(p.age / 0.9, 0, 1);
    const outT = clamp((p.life - p.age) / 1.2, 0, 1);
    return inT * outT;
  }

  // ----------------------------------------------------------
  // Lightning
  // ----------------------------------------------------------
  const flashes = [];

  function maybeLightning(dt) {
    if (state.intensity < 3) return;
    const rate = (state.intensity - 2) * 0.55; // flashes / sec
    if (Math.random() < rate * dt) {
      const eyeR = eyeRadiusNorm();
      const R = baseRadius();
      const a = rand(0, TAU);
      const rr = R * eyeR * rand(1.05, 2.1);
      flashes.push({
        x: stormCenter.x + Math.cos(a) * rr,
        y: stormCenter.y + Math.sin(a) * rr,
        age: 0,
        life: rand(0.12, 0.3),
        size: R * rand(0.05, 0.13),
      });
    }
    for (let i = flashes.length - 1; i >= 0; i--) {
      flashes[i].age += dt;
      if (flashes[i].age > flashes[i].life) flashes.splice(i, 1);
    }
  }

  function drawLightning(themeGlow) {
    if (!flashes.length) return;
    ctx.save();
    ctx.globalCompositeOperation = "lighter";
    for (const f of flashes) {
      const k = 1 - f.age / f.life;
      const grad = ctx.createRadialGradient(f.x, f.y, 0, f.x, f.y, f.size);
      grad.addColorStop(0, `rgba(${themeGlow},${0.7 * k})`);
      grad.addColorStop(0.4, `rgba(${themeGlow},${0.25 * k})`);
      grad.addColorStop(1, `rgba(${themeGlow},0)`);
      ctx.fillStyle = grad;
      ctx.beginPath();
      ctx.arc(f.x, f.y, f.size, 0, TAU);
      ctx.fill();
    }
    ctx.restore();
  }

  // ----------------------------------------------------------
  // THEMES
  // ----------------------------------------------------------

  // ---- sprites shared by themes -----------------------------
  const SPRITES = {
    // realistic: sunlit white -> shadowed grey
    real: [
      makeBlobSprite(255, 255, 255),
      makeBlobSprite(226, 233, 240),
      makeBlobSprite(178, 192, 206),
      makeBlobSprite(120, 138, 156),
    ],
    neonCore: makeBlobSprite(210, 250, 255, 0.2),
    neonMid: makeBlobSprite(0, 190, 255, 0.16),
    neonOuter: makeBlobSprite(20, 80, 200, 0.1),
    inkDark: makeBlobSprite(52, 40, 22, 0.3),
    inkMid: makeBlobSprite(92, 76, 48, 0.2),
  };

  // ---- background painters ----------------------------------
  function paintOceanBackground(g, w, h) {
    const grad = g.createRadialGradient(w * 0.5, h * 0.48, 0, w * 0.5, h * 0.5, Math.max(w, h) * 0.75);
    grad.addColorStop(0, "#134a72");
    grad.addColorStop(0.45, "#0c3050");
    grad.addColorStop(1, "#04101d");
    g.fillStyle = grad;
    g.fillRect(0, 0, w, h);

    // sun glint upper-left
    const sun = g.createRadialGradient(w * 0.18, h * 0.12, 0, w * 0.18, h * 0.12, Math.max(w, h) * 0.5);
    sun.addColorStop(0, "rgba(190,220,245,0.16)");
    sun.addColorStop(1, "rgba(190,220,245,0)");
    g.fillStyle = sun;
    g.fillRect(0, 0, w, h);

    // faint wave streaks
    g.strokeStyle = "rgba(255,255,255,0.028)";
    g.lineWidth = 1;
    for (let i = 0; i < 260; i++) {
      const x = Math.random() * w, y = Math.random() * h;
      const len = rand(8, 42);
      g.beginPath();
      g.moveTo(x, y);
      g.quadraticCurveTo(x + len * 0.5, y + rand(-3, 3), x + len, y);
      g.stroke();
    }
  }

  function paintNeonBackground(g, w, h) {
    g.fillStyle = "#000208";
    g.fillRect(0, 0, w, h);
    const grad = g.createRadialGradient(w / 2, h / 2, 0, w / 2, h / 2, Math.max(w, h) * 0.7);
    grad.addColorStop(0, "rgba(8,26,70,0.55)");
    grad.addColorStop(1, "rgba(0,0,8,0)");
    g.fillStyle = grad;
    g.fillRect(0, 0, w, h);
    // sparse stars
    for (let i = 0; i < 130; i++) {
      const a = Math.random() * 0.5 + 0.08;
      g.fillStyle = `rgba(140,200,255,${a})`;
      g.fillRect(Math.random() * w, Math.random() * h, 1.2, 1.2);
    }
  }

  function paintRadarBackground(g, w, h) {
    g.fillStyle = "#020a04";
    g.fillRect(0, 0, w, h);
    // scattered ground clutter freckles
    for (let i = 0; i < 500; i++) {
      g.fillStyle = `rgba(24,80,40,${Math.random() * 0.22})`;
      g.fillRect(Math.random() * w, Math.random() * h, 2, 2);
    }
  }

  function paintIRBackground(g, w, h) {
    const grad = g.createLinearGradient(0, 0, 0, h);
    grad.addColorStop(0, "#160b28");
    grad.addColorStop(1, "#0a0416");
    g.fillStyle = grad;
    g.fillRect(0, 0, w, h);
    // graticule
    g.strokeStyle = "rgba(150,120,220,0.09)";
    g.lineWidth = 1;
    const step = 90;
    for (let x = 0; x < w; x += step) { g.beginPath(); g.moveTo(x, 0); g.lineTo(x, h); g.stroke(); }
    for (let y = 0; y < h; y += step) { g.beginPath(); g.moveTo(0, y); g.lineTo(w, y); g.stroke(); }
  }

  function paintInkBackground(g, w, h) {
    g.fillStyle = "#e8dfc8";
    g.fillRect(0, 0, w, h);
    // aged blotches
    for (let i = 0; i < 40; i++) {
      const x = Math.random() * w, y = Math.random() * h, r = rand(30, 160);
      const grad = g.createRadialGradient(x, y, 0, x, y, r);
      grad.addColorStop(0, `rgba(160,130,80,${rand(0.02, 0.06)})`);
      grad.addColorStop(1, "rgba(160,130,80,0)");
      g.fillStyle = grad;
      g.fillRect(x - r, y - r, r * 2, r * 2);
    }
    // paper grain
    for (let i = 0; i < w * h / 900; i++) {
      g.fillStyle = `rgba(90,70,40,${Math.random() * 0.07})`;
      g.fillRect(Math.random() * w, Math.random() * h, 1, 1);
    }
    // chart graticule
    g.strokeStyle = "rgba(90,70,40,0.18)";
    g.lineWidth = 1;
    const step = 110;
    for (let x = step / 2; x < w; x += step) { g.beginPath(); g.moveTo(x, 0); g.lineTo(x, h); g.stroke(); }
    for (let y = step / 2; y < h; y += step) { g.beginPath(); g.moveTo(0, y); g.lineTo(w, y); g.stroke(); }
    // double border frame
    g.strokeStyle = "rgba(74,58,34,0.7)";
    g.lineWidth = 2;
    g.strokeRect(14, 14, w - 28, h - 28);
    g.lineWidth = 1;
    g.strokeRect(22, 22, w - 44, h - 44);
    // compass rose, lower right
    const cx = w - 130, cy = h - 130, R = 62;
    g.save();
    g.translate(cx, cy);
    g.strokeStyle = "rgba(74,58,34,0.75)";
    g.fillStyle = "rgba(74,58,34,0.75)";
    g.lineWidth = 1.4;
    g.beginPath(); g.arc(0, 0, R, 0, TAU); g.stroke();
    g.beginPath(); g.arc(0, 0, R * 0.72, 0, TAU); g.stroke();
    for (let i = 0; i < 16; i++) {
      const a = (i / 16) * TAU;
      const len = i % 4 === 0 ? R : R * 0.85;
      g.beginPath();
      g.moveTo(Math.cos(a) * R * 0.25, Math.sin(a) * R * 0.25);
      g.lineTo(Math.cos(a) * len, Math.sin(a) * len);
      g.stroke();
    }
    g.font = "700 15px Georgia, serif";
    g.textAlign = "center";
    g.fillText("N", 0, -R - 8);
    g.restore();
  }

  // ---- particle painters ------------------------------------

  // shared streak-sprite blitter
  function blitStreak(sprite, x, y, tangent, size, stretch, alpha) {
    ctx.save();
    ctx.translate(x, y);
    ctx.rotate(tangent);
    ctx.globalAlpha = alpha;
    const s = size;
    ctx.drawImage(sprite, -s * stretch / 2, -s / 2, s * stretch, s);
    ctx.restore();
  }

  const LIGHT_DIR = -Math.PI * 0.75; // sun from upper-left

  function drawParticlesRealistic(R) {
    ctx.globalCompositeOperation = "source-over";
    const IF = intensityFactor();
    for (const p of particles) {
      const th = p.theta0 + state.rotation * omega(p.r);
      const rr = p.r * R;
      const x = stormCenter.x + Math.cos(th) * rr;
      const y = stormCenter.y + Math.sin(th) * rr;
      // sun-facing side is brighter
      const lightness = 0.6 + 0.4 * Math.cos(th - LIGHT_DIR);
      let idx;
      if (p.layer === L_WALL) idx = lightness > 0.8 ? 0 : 1;
      else if (p.layer === L_CIRRUS) idx = 2;
      else idx = lightness > 0.9 ? 0 : lightness > 0.55 ? 1 : 2;
      if (p.shade > 0.82 && p.layer === L_BAND) idx = 3; // embedded shadow puffs
      const a = p.alpha * envelope(p) * IF * (0.75 + 0.25 * lightness);
      blitStreak(SPRITES.real[idx], x, y, th + Math.PI / 2, p.size * R, p.stretch, a);
    }
  }

  function drawParticlesNeon(R) {
    ctx.globalCompositeOperation = "lighter";
    const IF = intensityFactor();
    for (const p of particles) {
      const th = p.theta0 + state.rotation * omega(p.r);
      const rr = p.r * R;
      const x = stormCenter.x + Math.cos(th) * rr;
      const y = stormCenter.y + Math.sin(th) * rr;
      let sprite;
      if (p.refl > 0.7) sprite = SPRITES.neonCore;
      else if (p.refl > 0.3) sprite = SPRITES.neonMid;
      else sprite = SPRITES.neonOuter;
      const a = p.alpha * envelope(p) * IF * 0.9;
      blitStreak(sprite, x, y, th + Math.PI / 2, p.size * R, p.stretch * 1.15, a);
    }
  }

  function drawParticlesRadar(R) {
    ctx.globalCompositeOperation = "source-over";
    const IF = intensityFactor();
    // radar gates render as small hard-edged bins
    for (const p of particles) {
      if (p.layer === L_MIST) continue;
      const th = p.theta0 + state.rotation * omega(p.r);
      const rr = p.r * R;
      const x = stormCenter.x + Math.cos(th) * rr;
      const y = stormCenter.y + Math.sin(th) * rr;
      // reflectivity boosted by category
      const refl = clamp(p.refl * (0.55 + state.intensity * 0.14), 0, 1);
      const [r, g, b] = RADAR_LUT[(refl * 255) | 0];
      // beam highlight: bins recently swept glow brighter
      let sweepBoost = 0;
      let d = (state.sweepAngle - th) % TAU;
      if (d < 0) d += TAU;
      if (d < 1.1) sweepBoost = (1 - d / 1.1) * 0.5;
      const a = clamp((0.28 + p.alpha * 1.5) * envelope(p) * IF + sweepBoost * 0.35, 0, 1);
      const s = clamp(p.size * R * 0.5, 2.5, 16);
      ctx.globalAlpha = a;
      ctx.fillStyle = `rgb(${r | 0},${g | 0},${b | 0})`;
      ctx.fillRect(x - s / 2, y - s / 2, s, s);
    }
    ctx.globalAlpha = 1;
  }

  function drawParticlesIR(R) {
    ctx.globalCompositeOperation = "source-over";
    const IF = intensityFactor();
    for (const p of particles) {
      const th = p.theta0 + state.rotation * omega(p.r);
      const rr = p.r * R;
      const x = stormCenter.x + Math.cos(th) * rr;
      const y = stormCenter.y + Math.sin(th) * rr;
      // colder (deeper) tops toward the core and along arms
      const cold = clamp(p.refl * (0.6 + state.intensity * 0.12), 0, 1);
      const [r, g, b] = IR_LUT[(cold * 255) | 0];
      const a = clamp(p.alpha * 2.1 * envelope(p) * IF, 0, 0.85);
      ctx.save();
      ctx.translate(x, y);
      ctx.rotate(th + Math.PI / 2);
      ctx.globalAlpha = a;
      const s = p.size * R;
      const grad = ctx.createRadialGradient(0, 0, 0, 0, 0, s / 2);
      grad.addColorStop(0, `rgba(${r | 0},${g | 0},${b | 0},1)`);
      grad.addColorStop(1, `rgba(${r | 0},${g | 0},${b | 0},0)`);
      ctx.fillStyle = grad;
      ctx.scale(p.stretch, 1);
      ctx.beginPath();
      ctx.arc(0, 0, s / 2, 0, TAU);
      ctx.fill();
      ctx.restore();
    }
  }

  function drawParticlesInk(R) {
    ctx.globalCompositeOperation = "multiply";
    const IF = intensityFactor();
    for (const p of particles) {
      if (p.layer === L_MIST || p.layer === L_CIRRUS) continue;
      const th = p.theta0 + state.rotation * omega(p.r);
      const rr = p.r * R;
      const x = stormCenter.x + Math.cos(th) * rr;
      const y = stormCenter.y + Math.sin(th) * rr;
      const sprite = p.refl > 0.55 ? SPRITES.inkDark : SPRITES.inkMid;
      let a = p.alpha * envelope(p) * IF * 0.85;
      if (p.layer === L_WALL) a *= 0.4; // keep the eyewall sketchy, not solid black
      // thin pen strokes: heavy stretch, low height
      blitStreak(sprite, x, y, th + Math.PI / 2, p.size * R * 0.55, p.stretch * 2.4, a);
    }
    ctx.globalCompositeOperation = "source-over";
  }

  // ---- overlays ---------------------------------------------

  function overlayRealistic(R) {
    // ocean visible through the eye + subtle eye shadow ring
    const eyeR = eyeRadiusNorm() * R;
    const g = ctx.createRadialGradient(stormCenter.x, stormCenter.y, eyeR * 0.1, stormCenter.x, stormCenter.y, eyeR * 1.4);
    g.addColorStop(0, "rgba(10,32,54,0.5)");
    g.addColorStop(0.55, "rgba(10,32,54,0.12)");
    g.addColorStop(1, "rgba(10,32,54,0)");
    ctx.fillStyle = g;
    ctx.beginPath();
    ctx.arc(stormCenter.x, stormCenter.y, eyeR * 1.4, 0, TAU);
    ctx.fill();
  }

  function overlayNeon(R) {
    const eyeR = eyeRadiusNorm() * R;
    ctx.save();
    ctx.globalCompositeOperation = "lighter";
    // glowing eye ring
    ctx.strokeStyle = "rgba(0,229,255,0.55)";
    ctx.lineWidth = 2;
    ctx.shadowColor = "rgba(0,229,255,0.9)";
    ctx.shadowBlur = 18;
    ctx.beginPath();
    ctx.arc(stormCenter.x, stormCenter.y, eyeR, 0, TAU);
    ctx.stroke();
    // pulsing core spark
    const pulse = 0.35 + 0.2 * Math.sin(state.time * 2.2);
    const g = ctx.createRadialGradient(stormCenter.x, stormCenter.y, 0, stormCenter.x, stormCenter.y, eyeR * 0.7);
    g.addColorStop(0, `rgba(180,245,255,${pulse})`);
    g.addColorStop(1, "rgba(180,245,255,0)");
    ctx.fillStyle = g;
    ctx.beginPath();
    ctx.arc(stormCenter.x, stormCenter.y, eyeR * 0.7, 0, TAU);
    ctx.fill();
    ctx.restore();
  }

  function overlayRadar(R) {
    ctx.save();
    // range rings centred on the storm
    ctx.strokeStyle = "rgba(60,255,120,0.22)";
    ctx.fillStyle = "rgba(60,255,120,0.55)";
    ctx.lineWidth = 1;
    ctx.font = "10px monospace";
    for (let i = 1; i <= 4; i++) {
      const rr = R * 0.38 * i;
      ctx.beginPath();
      ctx.arc(stormCenter.x, stormCenter.y, rr, 0, TAU);
      ctx.stroke();
      ctx.fillText(`${i * 40} nm`, stormCenter.x + rr * 0.7071 + 4, stormCenter.y - rr * 0.7071 - 4);
    }
    // azimuth spokes
    ctx.strokeStyle = "rgba(60,255,120,0.10)";
    for (let i = 0; i < 12; i++) {
      const a = (i / 12) * TAU;
      ctx.beginPath();
      ctx.moveTo(stormCenter.x, stormCenter.y);
      ctx.lineTo(stormCenter.x + Math.cos(a) * R * 1.6, stormCenter.y + Math.sin(a) * R * 1.6);
      ctx.stroke();
    }
    // rotating beam with fading wake
    ctx.globalCompositeOperation = "lighter";
    const beamR = R * 1.55;
    const wake = 0.9;
    for (let i = 0; i < 14; i++) {
      const a = state.sweepAngle - (i / 14) * wake;
      const alpha = 0.10 * (1 - i / 14);
      ctx.strokeStyle = `rgba(90,255,140,${alpha})`;
      ctx.lineWidth = 3;
      ctx.beginPath();
      ctx.moveTo(stormCenter.x, stormCenter.y);
      ctx.lineTo(stormCenter.x + Math.cos(a) * beamR, stormCenter.y + Math.sin(a) * beamR);
      ctx.stroke();
    }
    // leading edge
    ctx.strokeStyle = "rgba(190,255,210,0.85)";
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(stormCenter.x, stormCenter.y);
    ctx.lineTo(stormCenter.x + Math.cos(state.sweepAngle) * beamR, stormCenter.y + Math.sin(state.sweepAngle) * beamR);
    ctx.stroke();
    ctx.restore();
  }

  function overlayIR(R) {
    // temperature scale bar, bottom centre
    const w = Math.min(320, W * 0.4), h = 10;
    const x = (W - w) / 2, y = H - 34;
    for (let i = 0; i < w; i++) {
      const [r, g, b] = IR_LUT[((i / w) * 255) | 0];
      ctx.fillStyle = `rgb(${r | 0},${g | 0},${b | 0})`;
      ctx.fillRect(x + i, y, 1.5, h);
    }
    ctx.strokeStyle = "rgba(255,255,255,0.35)";
    ctx.strokeRect(x - 0.5, y - 0.5, w + 1, h + 1);
    ctx.fillStyle = "rgba(255,224,196,0.8)";
    ctx.font = "10px monospace";
    ctx.textAlign = "left";
    ctx.fillText("-20°C", x, y - 5);
    ctx.textAlign = "right";
    ctx.fillText("-90°C", x + w, y - 5);
    ctx.textAlign = "left";
  }

  function overlayInk(R) {
    ctx.save();
    ctx.strokeStyle = "rgba(74,58,34,0.55)";
    ctx.fillStyle = "rgba(74,58,34,0.85)";
    // wobbling dashed isobars
    ctx.setLineDash([7, 5]);
    ctx.lineWidth = 1.2;
    const isobars = 4;
    for (let i = 1; i <= isobars; i++) {
      const rBase = R * (0.55 + i * 0.32);
      ctx.beginPath();
      for (let a = 0; a <= 64; a++) {
        const th = (a / 64) * TAU;
        const wob = Math.sin(th * 5 + state.time * 0.4 + i * 1.7) * R * 0.015;
        const rr = rBase + wob;
        const px = stormCenter.x + Math.cos(th) * rr;
        const py = stormCenter.y + Math.sin(th) * rr;
        if (a === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
      }
      ctx.closePath();
      ctx.stroke();
      // pressure labels
      ctx.setLineDash([]);
      ctx.font = "italic 11px Georgia, serif";
      const pv = 960 + i * 12 - state.intensity * 6;
      ctx.fillText(`${pv} mb`, stormCenter.x + rBase * 0.7071 + 6, stormCenter.y - rBase * 0.7071);
      ctx.setLineDash([7, 5]);
    }
    ctx.setLineDash([]);
    // classic hurricane glyph over the eye
    const eyeR = eyeRadiusNorm() * R;
    ctx.strokeStyle = "rgba(138,47,31,0.9)";
    ctx.lineWidth = Math.max(2, eyeR * 0.14);
    ctx.beginPath();
    ctx.arc(stormCenter.x, stormCenter.y, eyeR * 0.5, 0, TAU);
    ctx.stroke();
    for (const s of [-1, 1]) {
      ctx.beginPath();
      const a0 = state.rotation * 0.35 + (s > 0 ? 0 : Math.PI);
      ctx.arc(
        stormCenter.x + Math.cos(a0 + Math.PI / 2) * eyeR * 0.5,
        stormCenter.y + Math.sin(a0 + Math.PI / 2) * eyeR * 0.5,
        eyeR * 0.5, a0, a0 + Math.PI * 0.8
      );
      ctx.stroke();
    }
    ctx.restore();
  }

  const THEMES = {
    realistic: {
      paintBg: paintOceanBackground,
      drawParticles: drawParticlesRealistic,
      overlay: overlayRealistic,
      lightningRGB: "220,235,255",
    },
    neon: {
      paintBg: paintNeonBackground,
      drawParticles: drawParticlesNeon,
      overlay: overlayNeon,
      lightningRGB: "120,230,255",
    },
    radar: {
      paintBg: paintRadarBackground,
      drawParticles: drawParticlesRadar,
      overlay: overlayRadar,
      lightningRGB: "255,255,255",
    },
    infrared: {
      paintBg: paintIRBackground,
      drawParticles: drawParticlesIR,
      overlay: overlayIR,
      lightningRGB: "255,200,120",
    },
    ink: {
      paintBg: paintInkBackground,
      drawParticles: drawParticlesInk,
      overlay: overlayInk,
      lightningRGB: "138,47,31",
    },
  };

  // ----------------------------------------------------------
  // Resize / background rebuild
  // ----------------------------------------------------------
  function rebuildBackground() {
    bgCanvas.width = canvas.width;
    bgCanvas.height = canvas.height;
    bgCtx.setTransform(DPR, 0, 0, DPR, 0, 0);
    THEMES[state.theme].paintBg(bgCtx, W, H);
  }

  function resize() {
    DPR = Math.min(window.devicePixelRatio || 1, 1.75);
    W = window.innerWidth;
    H = window.innerHeight;
    canvas.width = Math.round(W * DPR);
    canvas.height = Math.round(H * DPR);
    ctx.setTransform(DPR, 0, 0, DPR, 0, 0);
    rebuildBackground();
    rebuildParticles();
  }

  window.addEventListener("resize", resize);

  // ----------------------------------------------------------
  // Main loop
  // ----------------------------------------------------------
  function frame(now) {
    requestAnimationFrame(frame);
    let dt = (now - state.lastFrame) / 1000;
    state.lastFrame = now;
    if (dt > 0.1) dt = 0.1; // tab-switch guard

    if (!state.paused) {
      const speed = state.speedPct / 100;
      // negative = counter-clockwise, like a Northern Hemisphere storm
      state.rotation -= dt * speed * (0.85 + state.intensity * 0.16);
      state.sweepAngle = (state.sweepAngle + dt * 1.5) % TAU;
      state.time += dt;
      stepParticles(dt);
      maybeLightning(dt);
    }

    // gentle eye wobble
    stormCenter.x = W / 2 + Math.sin(state.time * 0.31) * W * 0.008;
    stormCenter.y = H / 2 + Math.cos(state.time * 0.23) * H * 0.008;

    const theme = THEMES[state.theme];
    const R = baseRadius();

    ctx.globalCompositeOperation = "source-over";
    ctx.globalAlpha = 1;
    ctx.drawImage(bgCanvas, 0, 0, W, H);

    theme.drawParticles(R);
    ctx.globalCompositeOperation = "source-over";
    ctx.globalAlpha = 1;
    theme.overlay(R);
    drawLightning(theme.lightningRGB);
    ctx.globalCompositeOperation = "source-over";
    ctx.globalAlpha = 1;
  }

  // ----------------------------------------------------------
  // Telemetry
  // ----------------------------------------------------------
  const CAT_WIND = { 1: [74, 95], 2: [96, 110], 3: [111, 129], 4: [130, 156], 5: [157, 190] };
  const CAT_CAPTION = {
    1: "Cat 1 — Very dangerous winds will produce some damage",
    2: "Cat 2 — Extremely dangerous winds, extensive damage",
    3: "Cat 3 — Devastating damage will occur",
    4: "Cat 4 — Catastrophic damage will occur",
    5: "Cat 5 — Catastrophic; most of the area uninhabitable",
  };

  const $ = (id) => document.getElementById(id);

  function updateTelemetry() {
    const cat = state.intensity;
    const [lo, hi] = CAT_WIND[cat];
    const wind = Math.round(lo + (hi - lo) * (0.4 + 0.4 * Math.sin(state.time * 0.7)) + rand(-2, 2));
    const pressure = Math.round(1010 - cat * 13 - wind * 0.12 + rand(-2, 2));
    const eyeMiles = Math.round(eyeRadiusNorm() * 2 * 120 * (state.sizePct / 100));
    $("tele-cat").textContent = cat;
    $("tele-wind").textContent = wind;
    $("tele-pressure").textContent = pressure;
    $("tele-eye").textContent = Math.max(5, eyeMiles);
    $("tele-move").textContent = `WNW ${Math.round(10 + Math.sin(state.time * 0.2) * 3)} mph`;
  }
  setInterval(updateTelemetry, 1800);

  // ----------------------------------------------------------
  // UI wiring
  // ----------------------------------------------------------

  // Theme buttons
  document.querySelectorAll(".theme-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".theme-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      state.theme = btn.dataset.theme;
      document.body.dataset.theme = state.theme;
      rebuildBackground();
    });
  });

  // Sliders
  const sizeCtl = $("ctl-size");
  const speedCtl = $("ctl-speed");
  const intensityCtl = $("ctl-intensity");

  sizeCtl.addEventListener("input", () => {
    state.sizePct = +sizeCtl.value;
    $("val-size").textContent = `${state.sizePct}%`;
  });

  speedCtl.addEventListener("input", () => {
    state.speedPct = +speedCtl.value;
    $("val-speed").textContent = `${(state.speedPct / 100).toFixed(1)}×`;
  });

  function applyIntensity(cat) {
    state.intensity = cat;
    intensityCtl.value = cat;
    $("val-intensity").textContent = `Cat ${cat}`;
    $("cat-caption").textContent = CAT_CAPTION[cat];
    document.querySelectorAll("#cat-scale span").forEach((s) => {
      s.classList.toggle("lit", +s.dataset.cat <= cat);
    });
    // eye size changed: re-anchor wall & mist particles
    for (const p of particles) {
      if (p.layer === L_WALL || p.layer === L_MIST) resetParticle(p, true);
    }
    updateTelemetry();
  }

  intensityCtl.addEventListener("input", () => applyIntensity(+intensityCtl.value));

  document.querySelectorAll("#cat-scale span").forEach((s) => {
    s.addEventListener("click", () => applyIntensity(+s.dataset.cat));
  });

  // Pause / reset
  $("ctl-pause").addEventListener("click", () => {
    state.paused = !state.paused;
    $("ctl-pause").textContent = state.paused ? "Resume" : "Pause";
  });

  $("ctl-reset").addEventListener("click", () => {
    state.sizePct = 90; sizeCtl.value = 90; $("val-size").textContent = "90%";
    state.speedPct = 100; speedCtl.value = 100; $("val-speed").textContent = "1.0×";
    applyIntensity(3);
    state.paused = false;
    $("ctl-pause").textContent = "Pause";
    state.rotation = 0;
    rebuildParticles();
  });

  // Collapsible panel
  $("panel-toggle").addEventListener("click", () => {
    $("controls").classList.toggle("open");
  });

  // Keyboard shortcuts: space = pause, 1-5 = intensity
  window.addEventListener("keydown", (e) => {
    if (e.target.tagName === "INPUT") return;
    if (e.code === "Space") { e.preventDefault(); $("ctl-pause").click(); }
    if (e.key >= "1" && e.key <= "5") applyIntensity(+e.key);
  });

  // ----------------------------------------------------------
  // Boot
  // ----------------------------------------------------------
  resize();
  applyIntensity(3);
  updateTelemetry();
  requestAnimationFrame(frame);
})();
