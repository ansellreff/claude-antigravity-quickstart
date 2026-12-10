/* Colour palette maths for the UI/UX style database (Database 1.3 / Palettes 1.0).
 * Plain browser JavaScript (no modules, no external libraries, works offline on 127.0.0.1).
 * Exposes window.UIPalette:
 *   build(core), harmony(hex, rule, liveliness), fromPixels(rgbaArray),
 *   parseCode(text, palettes), toCode(coreOrParsed), setPalettes(palettes),
 *   contrast(a, b), oklch(hex), distance(a, b, vision)
 */
(function () {
  "use strict";

  const SCALE_STEPS = [50, 100, 200, 300, 400, 500, 600, 700, 800, 900, 950];
  const SCALE_TARGET_L = [0.975, 0.945, 0.89, 0.82, 0.74, 0.655, 0.565, 0.48, 0.40, 0.33, 0.26];
  const SCALE_CHROMA_MULT = [0.22, 0.38, 0.6, 0.8, 0.95, 1, 1, 0.95, 0.85, 0.75, 0.65];

  const HEX_RE = /^#[0-9A-Fa-f]{6}$/;
  const SLUG_RE = /^[a-z0-9-]+$/;
  const CUSTOM_CODE_RE = /^custom(-[0-9A-Fa-f]{6}){5}$/;

  let registeredPalettes = null;

  // Machado, Oliveira & Fernandes (2009) linear sRGB CVD simulation matrices (severity = 1.0)
  const CVD_MATRICES = {
    protanopia: [
      [0.152286, 1.052583, -0.204868],
      [0.114503, 0.786281, 0.099216],
      [-0.003882, -0.048116, 1.051998],
    ],
    deuteranopia: [
      [0.367322, 0.860646, -0.227968],
      [0.280085, 0.672501, 0.047413],
      [-0.011820, 0.042940, 0.968881],
    ],
    tritanopia: [
      [1.255528, -0.076749, -0.178779],
      [-0.078411, 0.930809, 0.147602],
      [0.004733, 0.691367, 0.303900],
    ],
  };

  function normalizeHex(hex) {
    if (typeof hex !== "string") {
      throw new Error("Expected a #RRGGBB colour string");
    }
    const trimmed = hex.trim();
    if (!HEX_RE.test(trimmed)) {
      throw new Error("Invalid colour code: " + hex);
    }
    return trimmed.toUpperCase();
  }

  function avoidPure(hex) {
    const u = normalizeHex(hex);
    if (u === "#FFFFFF") return "#FCFCFC";
    if (u === "#000000") return "#0A0A0A";
    return u;
  }

  function hexToRgb(hex) {
    const u = normalizeHex(hex);
    return [
      parseInt(u.slice(1, 3), 16),
      parseInt(u.slice(3, 5), 16),
      parseInt(u.slice(5, 7), 16),
    ];
  }

  function rgbToHex(r, g, b, allowPure) {
    const toByte = (v) => {
      const clamped = Math.max(0, Math.min(255, Math.round(v)));
      return clamped.toString(16).padStart(2, "0").toUpperCase();
    };
    const hex = "#" + toByte(r) + toByte(g) + toByte(b);
    return allowPure ? hex : avoidPure(hex);
  }

  function srgbToLin(c) {
    return c <= 0.04045 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4);
  }

  function linToSrgb(c) {
    const clamped = Math.max(0, Math.min(1, c));
    return clamped <= 0.0031308
      ? 12.92 * clamped
      : 1.055 * Math.pow(clamped, 1 / 2.4) - 0.055;
  }

  function hexToLinSrgb(hex) {
    const [r, g, b] = hexToRgb(hex);
    return [srgbToLin(r / 255), srgbToLin(g / 255), srgbToLin(b / 255)];
  }

  function linSrgbToHex(lr, lg, lb, allowPure) {
    return rgbToHex(
      linToSrgb(lr) * 255,
      linToSrgb(lg) * 255,
      linToSrgb(lb) * 255,
      allowPure
    );
  }

  // Björn Ottosson OKLab conversion
  function linSrgbToOklab(r, g, b) {
    const l = 0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b;
    const m = 0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b;
    const s = 0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b;
    const l_ = Math.cbrt(l);
    const m_ = Math.cbrt(m);
    const s_ = Math.cbrt(s);
    return {
      L: 0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_,
      a: 1.9779984951 * l_ - 2.4285922050 * m_ + 0.4505937099 * s_,
      b: 0.0259040371 * l_ + 0.7827717662 * m_ - 0.8086757660 * s_,
    };
  }

  function oklabToLinSrgb(L, a, b) {
    const l_ = L + 0.3963377774 * a + 0.2158037573 * b;
    const m_ = L - 0.1055613458 * a - 0.0638541728 * b;
    const s_ = L - 0.0894841775 * a - 1.2914855480 * b;
    const l = l_ * l_ * l_;
    const m = m_ * m_ * m_;
    const s = s_ * s_ * s_;
    return [
      +4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
      -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
      -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s,
    ];
  }

  function hexToOklab(hex) {
    const [r, g, b] = hexToLinSrgb(hex);
    return linSrgbToOklab(r, g, b);
  }

  function oklabToOklch(lab) {
    const C = Math.hypot(lab.a, lab.b);
    let H = C < 1e-7 ? 0 : (Math.atan2(lab.b, lab.a) * 180) / Math.PI;
    if (H < 0) H += 360;
    return { L: lab.L, C, H };
  }

  function oklchToOklab(L, C, H) {
    const rad = (H * Math.PI) / 180;
    return { L, a: C * Math.cos(rad), b: C * Math.sin(rad) };
  }

  function oklch(hex) {
    return oklabToOklch(hexToOklab(hex));
  }

  function inSrgbGamut(lin) {
    const eps = 1e-6;
    return (
      lin[0] >= -eps && lin[0] <= 1 + eps &&
      lin[1] >= -eps && lin[1] <= 1 + eps &&
      lin[2] >= -eps && lin[2] <= 1 + eps
    );
  }

  function oklchToHex(L, C, H) {
    const lClamped = Math.max(0, Math.min(1, L));
    let c = Math.max(0, C);
    let lin = null;
    for (let i = 0; i < 120; i++) {
      const lab = oklchToOklab(lClamped, c, H);
      lin = oklabToLinSrgb(lab.L, lab.a, lab.b);
      if (inSrgbGamut(lin)) {
        return linSrgbToHex(lin[0], lin[1], lin[2], false);
      }
      c *= 0.93;
      if (c < 1e-5) {
        c = 0;
        break;
      }
    }
    const fallback = oklabToLinSrgb(lClamped, 0, 0);
    return linSrgbToHex(fallback[0], fallback[1], fallback[2], false);
  }

  function oklabToHex(L, a, b) {
    const lch = oklabToOklch({ L, a, b });
    return oklchToHex(lch.L, lch.C, lch.H);
  }

  function mixOklab(hexA, hexB, weightA) {
    const labA = hexToOklab(hexA);
    const labB = hexToOklab(hexB);
    const wB = 1 - weightA;
    return oklabToHex(
      labA.L * weightA + labB.L * wB,
      labA.a * weightA + labB.a * wB,
      labA.b * weightA + labB.b * wB
    );
  }

  function luminance(hex) {
    const [r, g, b] = hexToLinSrgb(hex);
    return 0.2126 * r + 0.7152 * g + 0.0722 * b;
  }

  function contrast(hexA, hexB) {
    const y1 = luminance(hexA);
    const y2 = luminance(hexB);
    const lighter = Math.max(y1, y2);
    const darker = Math.min(y1, y2);
    return (lighter + 0.05) / (darker + 0.05);
  }

  function applyCvd(lin, vision) {
    const mat = CVD_MATRICES[vision];
    if (!mat) return lin;
    const clamp = (v) => Math.max(0, Math.min(1, v));
    return [
      clamp(mat[0][0] * lin[0] + mat[0][1] * lin[1] + mat[0][2] * lin[2]),
      clamp(mat[1][0] * lin[0] + mat[1][1] * lin[1] + mat[1][2] * lin[2]),
      clamp(mat[2][0] * lin[0] + mat[2][1] * lin[1] + mat[2][2] * lin[2]),
    ];
  }

  function distance(hexA, hexB, vision) {
    const mode = vision || "normal";
    const linA = applyCvd(hexToLinSrgb(hexA), mode);
    const linB = applyCvd(hexToLinSrgb(hexB), mode);
    const labA = linSrgbToOklab(linA[0], linA[1], linA[2]);
    const labB = linSrgbToOklab(linB[0], linB[1], linB[2]);
    return Math.hypot(labA.L - labB.L, labA.a - labB.a, labA.b - labB.b);
  }

  function makeScale(baseHex) {
    const exactBase = avoidPure(baseHex);
    const baseLch = oklch(exactBase);
    let baseIdx = 0;
    let bestDiff = Infinity;
    for (let i = 0; i < SCALE_STEPS.length; i++) {
      const diff = Math.abs(SCALE_TARGET_L[i] - baseLch.L);
      if (diff < bestDiff) {
        bestDiff = diff;
        baseIdx = i;
      }
    }
    const scale = {};
    for (let i = 0; i < SCALE_STEPS.length; i++) {
      const step = SCALE_STEPS[i];
      if (i === baseIdx) {
        scale[step] = exactBase;
      } else {
        scale[step] = oklchToHex(
          SCALE_TARGET_L[i],
          baseLch.C * SCALE_CHROMA_MULT[i],
          baseLch.H
        );
      }
    }
    return { scale, baseIdx };
  }

  function nearestScaleStep(scale, baseIdx, predicate, preferDarker) {
    const candidates = [];
    for (let i = 0; i < SCALE_STEPS.length; i++) {
      const step = SCALE_STEPS[i];
      const hex = scale[step];
      if (predicate(hex, i)) {
        candidates.push({ i, step, hex, dist: Math.abs(i - baseIdx) });
      }
    }
    if (candidates.length === 0) return null;
    candidates.sort((a, b) => {
      if (a.dist !== b.dist) return a.dist - b.dist;
      return preferDarker ? b.i - a.i : a.i - b.i;
    });
    return candidates[0];
  }

  function adjustLightnessForContrast(hex, bgs, minRatio, direction) {
    let cur = avoidPure(hex);
    if (bgs.every((bg) => contrast(cur, bg) >= minRatio)) {
      return { hex: cur, changed: false };
    }
    const base = oklch(cur);
    let L = base.L;
    for (let i = 0; i < 60; i++) {
      L = Math.max(0.04, Math.min(0.99, L + direction * 0.02));
      cur = oklchToHex(L, base.C, base.H);
      if (bgs.every((bg) => contrast(cur, bg) >= minRatio)) {
        return { hex: cur, changed: true };
      }
      if ((direction < 0 && L <= 0.04) || (direction > 0 && L >= 0.99)) {
        break;
      }
    }
    return { hex: cur, changed: true };
  }

  function pickMuted(textHex, bgHex, surfaceHex) {
    let chosen = null;
    for (let pct = 70; pct >= 5; pct -= 5) {
      const cand = mixOklab(textHex, bgHex, pct / 100);
      if (contrast(cand, bgHex) >= 4.5 && contrast(cand, surfaceHex) >= 4.5) {
        chosen = cand;
      } else {
        break;
      }
    }
    if (chosen) return chosen;
    for (let pct = 75; pct <= 100; pct += 5) {
      const cand = mixOklab(textHex, bgHex, pct / 100);
      if (contrast(cand, bgHex) >= 4.5 && contrast(cand, surfaceHex) >= 4.5) {
        return cand;
      }
    }
    return textHex;
  }

  function pickBorder(textHex, bgHex, surfaceHex) {
    for (let pct = 45; pct <= 100; pct += 5) {
      const cand = mixOklab(textHex, bgHex, pct / 100);
      if (contrast(cand, bgHex) >= 3.0 && contrast(cand, surfaceHex) >= 3.0) {
        return cand;
      }
    }
    return textHex;
  }

  function buildStatusColors(bgHex, surfaceHex, accent1Hex, isDark) {
    const defs = [
      ["--danger", 27],
      ["--warning", 70],
      ["--success", 150],
    ];
    const chroma = isDark ? 0.14 : 0.17;
    const startL = isDark ? 0.78 : 0.52;
    const dir = isDark ? 1 : -1;
    const out = {};

    for (const [token, hue] of defs) {
      let L = startL;
      let hex = oklchToHex(L, chroma, hue);
      while (
        (contrast(hex, bgHex) < 4.5 || contrast(hex, surfaceHex) < 4.5) &&
        ((dir < 0 && L > 0.10) || (dir > 0 && L < 0.97))
      ) {
        L = Math.max(0.10, Math.min(0.97, L + dir * 0.02));
        hex = oklchToHex(L, chroma, hue);
      }

      if (distance(hex, accent1Hex, "normal") < 0.08) {
        let movedL = Math.max(0.10, Math.min(0.97, L + dir * 0.08));
        let movedHex = oklchToHex(movedL, chroma, hue);
        let found = false;
        for (let step = 0; step < 30; step++) {
          if (
            contrast(movedHex, bgHex) >= 4.5 &&
            contrast(movedHex, surfaceHex) >= 4.5 &&
            distance(movedHex, accent1Hex, "normal") >= 0.08
          ) {
            hex = movedHex;
            found = true;
            break;
          }
          const nextL = Math.max(0.08, Math.min(0.98, movedL + dir * 0.02));
          if (nextL === movedL) break;
          movedL = nextL;
          movedHex = oklchToHex(movedL, chroma, hue);
        }
        if (!found) {
          const altSteps = [
            [L - dir * 0.12, chroma, hue],
            [movedL, chroma * 0.55, hue],
            [movedL, chroma, (hue + 20) % 360],
            [movedL, chroma, (hue - 20 + 360) % 360],
          ];
          for (const [aL, aC, aH] of altSteps) {
            const cHex = oklchToHex(Math.max(0.08, Math.min(0.98, aL)), aC, aH);
            if (
              contrast(cHex, bgHex) >= 4.5 &&
              contrast(cHex, surfaceHex) >= 4.5 &&
              distance(cHex, accent1Hex, "normal") >= 0.08
            ) {
              hex = cHex;
              break;
            }
          }
        }
      }
      out[token] = hex;
    }
    return out;
  }

  function chartFarEnough(cand, existing) {
    for (const prev of existing) {
      if (distance(cand, prev, "normal") < 0.08) return false;
      if (distance(cand, prev, "protanopia") < 0.05) return false;
      if (distance(cand, prev, "deuteranopia") < 0.05) return false;
      if (distance(cand, prev, "tritanopia") < 0.05) return false;
    }
    return true;
  }

  function moveColorToContrast3(L, C, H, bgHex, isDark) {
    const dir = isDark ? 1 : -1;
    let curL = Math.max(0.12, Math.min(0.92, L));
    let hex = oklchToHex(curL, C, H);
    if (contrast(hex, bgHex) >= 3.0) return hex;
    for (let i = 0; i < 45; i++) {
      curL = Math.max(0.06, Math.min(0.97, curL + dir * 0.02));
      hex = oklchToHex(curL, C, H);
      if (contrast(hex, bgHex) >= 3.0) return hex;
      if ((dir < 0 && curL <= 0.06) || (dir > 0 && curL >= 0.97)) break;
    }
    // Try opposite direction if needed
    curL = Math.max(0.12, Math.min(0.92, L));
    for (let i = 0; i < 45; i++) {
      curL = Math.max(0.06, Math.min(0.97, curL - dir * 0.02));
      hex = oklchToHex(curL, C, H);
      if (contrast(hex, bgHex) >= 3.0) return hex;
      if ((-dir < 0 && curL <= 0.06) || (-dir > 0 && curL >= 0.97)) break;
    }
    return hex;
  }

  function buildChartColors(core, scaleEntries, bgHex, isDark) {
    const primaryLch = oklch(core.primary);
    const roles = ["primary", "secondary", "accent"];
    const basePicks = [];

    for (const role of roles) {
      const hex = core[role];
      const lch = oklch(hex);
      if (lch.C < 0.04) continue;
      const entry = scaleEntries[role];
      const hit = nearestScaleStep(
        entry.scale,
        entry.baseIdx,
        (c) => contrast(c, bgHex) >= 3.0,
        !isDark
      );
      const picked = hit
        ? hit.hex
        : moveColorToContrast3(lch.L, lch.C, lch.H, bgHex, isDark);
      basePicks.push(picked);
    }

    const tones = [];
    for (const picked of basePicks) {
      const lch = oklch(picked);
      const targetL = isDark ? lch.L + 0.17 : lch.L - 0.17;
      tones.push(moveColorToContrast3(targetL, lch.C * 0.9, lch.H, bgHex, isDark));
    }

    const rawCandidates = basePicks.concat(tones).slice(0, 6);
    const result = [];

    const primaryRefL = basePicks.length > 0
      ? oklch(basePicks[0]).L
      : (isDark ? 0.72 : 0.54);
    const searchChroma = Math.max(primaryLch.C, 0.12);
    const replaceAngles = [150, 210, 90, 270, 45, 315, 120, 240];
    const fillAngles = [150, 210, 90, 270, 45, 315, 120, 240, 30, 330, 180, 60, 300];
    const lDeltas = [0, -0.08, 0.08];

    function findTurnedReplacement(angles, extraDeltas) {
      const deltas = extraDeltas ? lDeltas.concat(extraDeltas) : lDeltas;
      for (const deg of angles) {
        const h = (primaryLch.H + deg) % 360;
        for (const dL of deltas) {
          const cand = moveColorToContrast3(primaryRefL + dL, searchChroma, h, bgHex, isDark);
          if (contrast(cand, bgHex) >= 3.0 && chartFarEnough(cand, result)) {
            return cand;
          }
        }
      }
      return null;
    }

    for (const cand of rawCandidates) {
      if (contrast(cand, bgHex) >= 3.0 && chartFarEnough(cand, result)) {
        result.push(cand);
      } else {
        const rep =
          findTurnedReplacement(replaceAngles) ||
          findTurnedReplacement(fillAngles, [-0.16, 0.16, -0.24, 0.24]);
        if (rep) result.push(rep);
      }
    }

    while (result.length < 6) {
      const extra =
        findTurnedReplacement(fillAngles) ||
        findTurnedReplacement(fillAngles, [-0.16, 0.16, -0.24, 0.24]);
      if (extra) {
        result.push(extra);
      } else {
        // Broad fallback sweep so 6 distinct colours are always guaranteed
        let found = null;
        for (let deg = 0; deg < 360 && !found; deg += 15) {
          for (const dL of [0, -0.12, 0.12, -0.22, 0.22]) {
            const c = moveColorToContrast3(
              (isDark ? 0.72 : 0.50) + dL,
              Math.max(searchChroma, 0.14),
              (primaryLch.H + deg) % 360,
              bgHex,
              isDark
            );
            if (contrast(c, bgHex) >= 3.0 && chartFarEnough(c, result)) {
              found = c;
              break;
            }
          }
        }
        if (!found) break;
        result.push(found);
      }
    }

    let distinctCount = result.length;
    let filled = 0;

    if (result.length < 6) {
      // Build a fallback pool in the same mode direction and fill remaining slots with best available valid colours
      const pool = rawCandidates.slice();
      const poolLightnesses = isDark ? [0.36, 0.50, 0.64, 0.78] : [0.28, 0.42, 0.54, 0.66];
      for (let deg = 0; deg < 360; deg += 30) {
        const h = (primaryLch.H + deg) % 360;
        for (const tL of poolLightnesses) {
          pool.push(moveColorToContrast3(tL, Math.max(searchChroma, 0.14), h, bgHex, isDark));
        }
      }
      const uniquePool = Array.from(new Set(pool));

      while (result.length < 6) {
        let bestHex = null;
        let bestScore = -Infinity;

        for (const cand of uniquePool) {
          const cr = contrast(cand, bgHex);
          const meetsBg = cr >= 3.0 ? 1 : 0;
          let minNormal = 1.0;
          let minCvd = 1.0;
          let isDup = false;
          for (const prev of result) {
            if (prev === cand) isDup = true;
            minNormal = Math.min(minNormal, distance(cand, prev, "normal"));
            for (const vis of ["protanopia", "deuteranopia", "tritanopia"]) {
              minCvd = Math.min(minCvd, distance(cand, prev, vis));
            }
          }
          const score =
            meetsBg * 1000 +
            (isDup ? -500 : 0) +
            Math.min(minNormal, minCvd * 1.6) * 100 +
            Math.min(cr, 10) * 2;
          if (score > bestScore) {
            bestScore = score;
            bestHex = cand;
          }
        }

        result.push(bestHex || oklchToHex(isDark ? 0.80 : 0.35, 0.14, (primaryLch.H + result.length * 60) % 360));
        filled += 1;
      }

      // If the fallback pool unexpectedly yielded 6 fully passing distinct colours, report 0 filled
      let allPass = true;
      for (let i = 0; i < result.length && allPass; i++) {
        if (contrast(result[i], bgHex) < 3.0) allPass = false;
        for (let j = i + 1; j < result.length && allPass; j++) {
          if (distance(result[i], result[j], "normal") < 0.08) allPass = false;
          for (const vis of ["protanopia", "deuteranopia", "tritanopia"]) {
            if (distance(result[i], result[j], vis) < 0.05) allPass = false;
          }
        }
      }
      if (allPass) {
        distinctCount = 6;
        filled = 0;
      }
    } else {
      distinctCount = 6;
    }

    return { colors: result, distinctCount, filled };
  }

  function round1(val) {
    return Math.round(val * 10) / 10;
  }

  function buildModeChecks(modeKey, tokens, modeLabel) {
    const suffix = modeKey === "dark" ? "-dark" : "";
    const prefix = modeLabel;
    const bg = tokens["--bg"];
    const surface = tokens["--surface"];

    const textRatio = Math.min(contrast(tokens["--text"], bg), contrast(tokens["--text"], surface));
    const mutedRatio = Math.min(contrast(tokens["--muted"], bg), contrast(tokens["--muted"], surface));
    const btnRatio = Math.min(
      contrast(tokens["--on-accent"], tokens["--accent-1"]),
      contrast(tokens["--on-accent"], tokens["--accent-2"])
    );
    const linkRatio = Math.min(contrast(tokens["--accent"], bg), contrast(tokens["--accent"], surface));
    const borderRatio = Math.min(contrast(tokens["--border"], bg), contrast(tokens["--border"], surface));

    const statusColors = [tokens["--danger"], tokens["--warning"], tokens["--success"]];
    let minStatusRatio = Infinity;
    let minStatusDist = Infinity;
    for (const sc of statusColors) {
      minStatusRatio = Math.min(minStatusRatio, contrast(sc, bg), contrast(sc, surface));
      minStatusDist = Math.min(minStatusDist, distance(sc, tokens["--accent-1"], "normal"));
    }
    const statusOk = minStatusRatio >= 4.5 && minStatusDist >= 0.08;

    const chartColors = [1, 2, 3, 4, 5, 6].map((i) => tokens["--chart-" + i]);
    let minChartBg = Infinity;
    let minNormal = Infinity;
    let minCvd = Infinity;
    const distinctGood = [];
    for (let i = 0; i < chartColors.length; i++) {
      const c = chartColors[i];
      const crBg = contrast(c, bg);
      minChartBg = Math.min(minChartBg, crBg);
      if (crBg >= 3.0 && chartFarEnough(c, distinctGood)) {
        distinctGood.push(c);
      }
      for (let j = i + 1; j < chartColors.length; j++) {
        minNormal = Math.min(minNormal, distance(c, chartColors[j], "normal"));
        for (const vis of ["protanopia", "deuteranopia", "tritanopia"]) {
          minCvd = Math.min(minCvd, distance(c, chartColors[j], vis));
        }
      }
    }
    const chartOk =
      chartColors.length === 6 &&
      minChartBg >= 3.0 &&
      minNormal >= 0.08 &&
      minCvd >= 0.05;

    return [
      {
        id: "text" + suffix,
        ok: textRatio >= 4.5,
        ratio: round1(textRatio),
        text: textRatio >= 4.5
          ? `${prefix} text is easy to read on the background (${round1(textRatio)} : 1).`
          : `${prefix} text contrast is too low (${round1(textRatio)} : 1; needs at least 4.5 : 1).`,
      },
      {
        id: "muted" + suffix,
        ok: mutedRatio >= 4.5,
        ratio: round1(mutedRatio),
        text: mutedRatio >= 4.5
          ? `${prefix} quiet text is easy to read (${round1(mutedRatio)} : 1).`
          : `${prefix} quiet text contrast is too low (${round1(mutedRatio)} : 1; needs at least 4.5 : 1).`,
      },
      {
        id: "button" + suffix,
        ok: btnRatio >= 4.5,
        ratio: round1(btnRatio),
        text: btnRatio >= 4.5
          ? `${prefix} main button label is easy to read (${round1(btnRatio)} : 1).`
          : `${prefix} main button label contrast is too low (${round1(btnRatio)} : 1; needs at least 4.5 : 1).`,
      },
      {
        id: "link" + suffix,
        ok: linkRatio >= 4.5,
        ratio: round1(linkRatio),
        text: linkRatio >= 4.5
          ? `${prefix} links are easy to read on the page (${round1(linkRatio)} : 1).`
          : `${prefix} link contrast is too low (${round1(linkRatio)} : 1; needs at least 4.5 : 1).`,
      },
      {
        id: "border" + suffix,
        ok: borderRatio >= 3.0,
        ratio: round1(borderRatio),
        text: borderRatio >= 3.0
          ? `${prefix} input and button edges are clear (${round1(borderRatio)} : 1).`
          : `${prefix} control edge contrast is too low (${round1(borderRatio)} : 1; needs at least 3.0 : 1).`,
      },
      {
        id: "status" + suffix,
        ok: statusOk,
        ratio: round1(minStatusRatio),
        text: statusOk
          ? `${prefix} status colours (success, warning, danger) read clearly (${round1(minStatusRatio)} : 1) and stand apart from the button.`
          : `${prefix} status colours need better contrast (${round1(minStatusRatio)} : 1) or separation from the button.`,
      },
      {
        id: "chart" + suffix,
        ok: chartOk,
        ratio: round1(minChartBg),
        text: chartOk
          ? `${prefix} chart colours (6) stand out on the page (${round1(minChartBg)} : 1) and stay distinct for colour-blind readers.`
          : (distinctGood.length === 1
            ? `Only 1 ${prefix.toLowerCase()} chart colour that is easy to tell apart fits these colours. A lighter light colour or a darker dark colour gives more room.`
            : `Only ${distinctGood.length} ${prefix.toLowerCase()} chart colours that are easy to tell apart fit these colours. A lighter light colour or a darker dark colour gives more room.`),
      },
    ];
  }

  function addScaleAndPaletteTokens(tokens, core, scales, chartList, seqList, divList) {
    tokens["--pal-primary"] = core.primary;
    tokens["--pal-secondary"] = core.secondary;
    tokens["--pal-accent"] = core.accent;
    tokens["--pal-dark"] = core.dark;
    tokens["--pal-light"] = core.light;

    for (const role of ["primary", "secondary", "accent"]) {
      for (const step of SCALE_STEPS) {
        tokens[`--pal-${role}-${step}`] = scales[role][step];
      }
    }
    for (let i = 0; i < 6; i++) {
      tokens[`--chart-${i + 1}`] = chartList[i];
    }
    for (let i = 0; i < 4; i++) {
      tokens[`--series-${i + 1}`] = chartList[i];
    }
    for (let i = 0; i < 5; i++) {
      tokens[`--seq-${i + 1}`] = seqList[i];
      tokens[`--div-${i + 1}`] = divList[i];
    }
  }

  function build(rawCore) {
    if (!rawCore || typeof rawCore !== "object") {
      throw new Error("build(core) expects {primary, secondary, accent, dark, light}");
    }
    const fixes = [];
    const roles = ["primary", "secondary", "accent", "dark", "light"];
    const core = {};
    for (const r of roles) {
      const norm = normalizeHex(rawCore[r]);
      const safe = avoidPure(norm);
      if (safe !== norm) {
        fixes.push(`Pure ${norm === "#FFFFFF" ? "white" : "black"} in ${r} was softened to ${safe}.`);
      }
      core[r] = safe;
    }

    const scaleEntries = {
      primary: makeScale(core.primary),
      secondary: makeScale(core.secondary),
      accent: makeScale(core.accent),
    };
    const scales = {
      primary: scaleEntries.primary.scale,
      secondary: scaleEntries.secondary.scale,
      accent: scaleEntries.accent.scale,
    };

    // ---- Light mode ----
    let lightBg = core.light;
    const lLight = oklch(lightBg);
    const lightSurface = oklchToHex(Math.min(0.995, lLight.L + 0.015), lLight.C * 0.5, lLight.H);
    if (Math.abs(oklch(lightSurface).L - oklch(lightBg).L) < 0.01) {
      lightBg = oklchToHex(Math.max(0.05, lLight.L - 0.02), lLight.C, lLight.H);
    }

    const lightTextRes = adjustLightnessForContrast(core.dark, [lightBg, lightSurface], 4.5, -1);
    const lightText = lightTextRes.hex;
    if (lightTextRes.changed) {
      fixes.push("Dark text was darkened slightly so it stays easy to read in light mode.");
    }

    const lightMuted = pickMuted(lightText, lightBg, lightSurface);
    const lightBorder = pickBorder(lightText, lightBg, lightSurface);

    const lightLinkHit = nearestScaleStep(
      scales.primary,
      scaleEntries.primary.baseIdx,
      (c) => contrast(c, lightBg) >= 4.5 && contrast(c, lightSurface) >= 4.5,
      true
    );
    const lightAccent = lightLinkHit
      ? lightLinkHit.hex
      : adjustLightnessForContrast(scales.primary[950], [lightBg, lightSurface], 4.5, -1).hex;
    if (lightAccent !== core.primary) {
      fixes.push("Light-mode links use a darker primary step so text stays readable.");
    }

    // Light mode main button (--accent-1 / --accent-2 / --on-accent)
    const darkLabel = lightText;
    const lightLabel = core.light;
    const primaryCrDark = contrast(core.primary, darkLabel);
    const primaryCrLight = contrast(core.primary, lightLabel);
    let lightBtnIdx = scaleEntries.primary.baseIdx;
    let lightAccent1 = core.primary;
    if (primaryCrDark < 4.5 && primaryCrLight < 4.5) {
      const btnHit = nearestScaleStep(
        scales.primary,
        scaleEntries.primary.baseIdx,
        (c) => contrast(c, lightLabel) >= 4.5,
        true
      );
      if (btnHit) {
        lightBtnIdx = btnHit.i;
        lightAccent1 = btnHit.hex;
      } else {
        lightBtnIdx = SCALE_STEPS.length - 1;
        lightAccent1 = adjustLightnessForContrast(scales.primary[950], [lightLabel], 4.5, -1).hex;
      }
      fixes.push("The light-mode button uses a darker primary step so its label stays readable.");
    }

    const lightOnAccent =
      contrast(lightAccent1, darkLabel) >= contrast(lightAccent1, lightLabel)
        ? darkLabel
        : lightLabel;
    let lightAccent2 = scales.primary[SCALE_STEPS[Math.min(SCALE_STEPS.length - 1, lightBtnIdx + 1)]];
    if (contrast(lightOnAccent, lightAccent2) < 4.5) {
      lightAccent2 = lightAccent1;
    }

    const lightStatus = buildStatusColors(lightBg, lightSurface, lightAccent1, false);
    const lightChartRes = buildChartColors(core, scaleEntries, lightBg, false);
    const lightChart = lightChartRes.colors;
    if (lightChartRes.filled > 0) {
      const n = lightChartRes.distinctCount;
      const m = lightChartRes.filled;
      fixes.push(
        `Light-mode chart colours: only ${n} easy-to-separate ${n === 1 ? "colour fits" : "colours fit"} on this background, so ${m} more ${m === 1 ? "was" : "were"} filled in with the best available ${m === 1 ? "colour" : "colours"}.`
      );
    }

    // ---- Dark mode ----
    let darkBg = core.dark;
    const dLch = oklch(darkBg);
    if (dLch.L > 0.30) {
      darkBg = oklchToHex(0.22, dLch.C, dLch.H);
      fixes.push("The dark-mode background was darkened so dark mode stays truly dark.");
    }
    const darkBgLch = oklch(darkBg);
    const darkSurface = oklchToHex(Math.min(0.95, darkBgLch.L + 0.05), darkBgLch.C, darkBgLch.H);

    const darkTextRes = adjustLightnessForContrast(core.light, [darkBg, darkSurface], 4.5, 1);
    const darkText = darkTextRes.hex;
    if (darkTextRes.changed) {
      fixes.push("Light text was brightened slightly so it stays easy to read in dark mode.");
    }

    const darkMuted = pickMuted(darkText, darkBg, darkSurface);
    const darkBorder = pickBorder(darkText, darkBg, darkSurface);

    const darkLinkHit = nearestScaleStep(
      scales.primary,
      scaleEntries.primary.baseIdx,
      (c) => contrast(c, darkBg) >= 4.5 && contrast(c, darkSurface) >= 4.5,
      false
    );
    const darkAccent = darkLinkHit
      ? darkLinkHit.hex
      : adjustLightnessForContrast(scales.primary[50], [darkBg, darkSurface], 4.5, 1).hex;
    if (darkAccent !== core.primary) {
      fixes.push("Dark-mode links use a lighter primary step so text stays readable.");
    }

    const darkBtnHit = nearestScaleStep(
      scales.primary,
      scaleEntries.primary.baseIdx,
      (c) =>
        contrast(c, darkBg) >= 3.0 &&
        (contrast(c, darkBg) >= 4.5 || contrast(c, darkText) >= 4.5),
      false
    );
    let darkBtnIdx;
    let darkAccent1;
    if (darkBtnHit) {
      darkBtnIdx = darkBtnHit.i;
      darkAccent1 = darkBtnHit.hex;
    } else {
      darkBtnIdx = 0;
      darkAccent1 = adjustLightnessForContrast(scales.primary[50], [darkBg], 4.5, 1).hex;
    }
    const darkOnAccent =
      contrast(darkAccent1, darkBg) >= contrast(darkAccent1, darkText)
        ? darkBg
        : darkText;
    let darkAccent2 = scales.primary[SCALE_STEPS[Math.max(0, darkBtnIdx - 1)]];
    if (contrast(darkOnAccent, darkAccent2) < 4.5) {
      darkAccent2 = darkAccent1;
    }

    const darkStatus = buildStatusColors(darkBg, darkSurface, darkAccent1, true);
    const darkChartRes = buildChartColors(core, scaleEntries, darkBg, true);
    const darkChart = darkChartRes.colors;
    if (darkChartRes.filled > 0) {
      const n = darkChartRes.distinctCount;
      const m = darkChartRes.filled;
      fixes.push(
        `Dark-mode chart colours: only ${n} easy-to-separate ${n === 1 ? "colour fits" : "colours fit"} on this background, so ${m} more ${m === 1 ? "was" : "were"} filled in with the best available ${m === 1 ? "colour" : "colours"}.`
      );
    }

    // ---- Ordered (sequential) and profit/loss (diverging) scales ----
    const seqLight = [
      scales.primary[100],
      scales.primary[300],
      scales.primary[500],
      scales.primary[700],
      scales.primary[900],
    ];
    const seqDark = [
      scales.primary[900],
      scales.primary[700],
      scales.primary[500],
      scales.primary[300],
      scales.primary[100],
    ];

    const secLch = oklch(core.secondary);
    const otherRole =
      secLch.C >= 0.04 && distance(core.secondary, core.primary, "normal") >= 0.15
        ? "secondary"
        : "accent";
    const divLight = [
      scales.primary[700],
      scales.primary[300],
      lightSurface,
      scales[otherRole][300],
      scales[otherRole][700],
    ];
    const divDark = [
      scales.primary[300],
      scales.primary[700],
      darkSurface,
      scales[otherRole][700],
      scales[otherRole][300],
    ];

    // Assemble token maps
    const light = {
      "--bg": lightBg,
      "--backdrop-1": lightBg,
      "--backdrop-2": scales.primary[100],
      "--backdrop-3": scales.secondary[100],
      "--backdrop-4": scales.accent[100],
      "--surface": lightSurface,
      "--surface-solid": lightSurface,
      "--text": lightText,
      "--muted": lightMuted,
      "--accent": lightAccent,
      "--accent-1": lightAccent1,
      "--accent-2": lightAccent2,
      "--on-accent": lightOnAccent,
      "--danger": lightStatus["--danger"],
      "--success": lightStatus["--success"],
      "--warning": lightStatus["--warning"],
      "--border": lightBorder,
    };
    addScaleAndPaletteTokens(light, core, scales, lightChart, seqLight, divLight);

    const dark = {
      "--bg": darkBg,
      "--backdrop-1": darkBg,
      "--backdrop-2": scales.primary[900],
      "--backdrop-3": scales.secondary[900],
      "--backdrop-4": scales.accent[900],
      "--surface": darkSurface,
      "--surface-solid": darkSurface,
      "--text": darkText,
      "--muted": darkMuted,
      "--accent": darkAccent,
      "--accent-1": darkAccent1,
      "--accent-2": darkAccent2,
      "--on-accent": darkOnAccent,
      "--danger": darkStatus["--danger"],
      "--success": darkStatus["--success"],
      "--warning": darkStatus["--warning"],
      "--border": darkBorder,
    };
    addScaleAndPaletteTokens(dark, core, scales, darkChart, seqDark, divDark);

    const checks = buildModeChecks("light", light, "Light-mode").concat(
      buildModeChecks("dark", dark, "Dark-mode")
    );

    return {
      core,
      scales,
      light,
      dark,
      chart: {
        light: lightChart,
        dark: darkChart,
        sequential: { light: seqLight, dark: seqDark },
        diverging: { light: divLight, dark: divDark },
      },
      checks,
      fixes,
    };
  }

  function oklchToHexSmooth(L, C, H) {
    const lClamped = Math.max(0, Math.min(1, L));
    const targetC = Math.max(0, C);
    const labFull = oklchToOklab(lClamped, targetC, H);
    const linFull = oklabToLinSrgb(labFull.L, labFull.a, labFull.b);
    if (inSrgbGamut(linFull)) {
      return linSrgbToHex(linFull[0], linFull[1], linFull[2], false);
    }
    let lo = 0;
    let hi = targetC;
    for (let i = 0; i < 24; i++) {
      const mid = (lo + hi) * 0.5;
      const lab = oklchToOklab(lClamped, mid, H);
      const lin = oklabToLinSrgb(lab.L, lab.a, lab.b);
      if (inSrgbGamut(lin)) {
        lo = mid;
      } else {
        hi = mid;
      }
    }
    const labFit = oklchToOklab(lClamped, lo, H);
    const linFit = oklabToLinSrgb(labFit.L, labFit.a, labFit.b);
    return linSrgbToHex(linFit[0], linFit[1], linFit[2], false);
  }

  function harmony(hex, rule, liveliness) {
    const primary = avoidPure(hex);
    const { L, C, H } = oklch(primary);
    const mood = liveliness || "normal";
    const cMult = mood === "calmer" ? 0.75 : mood === "livelier" ? 1.25 : 1.0;

    let secL = L;
    let secBaseC = C;
    let secH = H;
    let accL = L;
    let accBaseC = C;
    let accH = H;

    if (rule === "monochromatic") {
      secL = Math.max(0.25, L - 0.22);
      secBaseC = C * 0.8;
      secH = H;
      accL = Math.min(0.88, L + 0.2);
      accBaseC = C * 0.7;
      accH = H;
    } else if (rule === "analogous") {
      secH = (H - 30 + 360) % 360;
      accH = (H + 30) % 360;
    } else if (rule === "complementary") {
      secL = Math.max(0.3, L - 0.15);
      secBaseC = C * 0.6;
      secH = (H + 180) % 360;
      accH = (H + 180) % 360;
    } else if (rule === "split-complementary") {
      secH = (H + 150) % 360;
      accH = (H + 210) % 360;
    } else if (rule === "triadic") {
      secH = (H + 120) % 360;
      accH = (H + 240) % 360;
    } else {
      throw new Error("Unknown harmony rule: " + rule);
    }

    function fitHarmonyColor(tL, baseC, tH) {
      const normalHex = oklchToHexSmooth(tL, baseC, tH);
      if (mood === "normal") return normalHex;
      if (mood === "calmer") {
        const normalInGamutC = oklch(normalHex).C;
        return oklchToHexSmooth(tL, Math.min(baseC, normalInGamutC) * cMult, tH);
      }
      return oklchToHexSmooth(tL, baseC * cMult, tH);
    }

    return {
      primary,
      secondary: fitHarmonyColor(secL, secBaseC, secH),
      accent: fitHarmonyColor(accL, accBaseC, accH),
      dark: oklchToHex(0.24, 0.02, H),
      light: oklchToHex(0.975, 0.008, H),
    };
  }

  function fromPixels(rgbaArray) {
    const fixes = [];
    const points = [];
    const len = rgbaArray ? rgbaArray.length : 0;

    for (let i = 0; i + 3 < len; i += 4) {
      const a = rgbaArray[i + 3];
      if (a <= 200) continue;
      const lr = srgbToLin(rgbaArray[i] / 255);
      const lg = srgbToLin(rgbaArray[i + 1] / 255);
      const lb = srgbToLin(rgbaArray[i + 2] / 255);
      const lab = linSrgbToOklab(lr, lg, lb);
      points.push([lab.L, lab.a, lab.b]);
    }

    if (points.length === 0) {
      const fallback = harmony("#2563EB", "split-complementary", "normal");
      fixes.push("No visible pixels were found, so a default palette was used.");
      return { core: fallback, fixes };
    }

    const K = Math.min(14, points.length);
    const centers = [];
    for (let k = 0; k < K; k++) {
      const idx = Math.floor(((k + 0.5) * points.length) / K);
      const p = points[Math.min(points.length - 1, idx)];
      centers.push([p[0], p[1], p[2]]);
    }

    const assignments = new Int32Array(points.length);
    const sumL = new Float64Array(K);
    const sumA = new Float64Array(K);
    const sumB = new Float64Array(K);
    const counts = new Int32Array(K);

    for (let round = 0; round < 12; round++) {
      sumL.fill(0);
      sumA.fill(0);
      sumB.fill(0);
      counts.fill(0);

      for (let i = 0; i < points.length; i++) {
        const p = points[i];
        let bestK = 0;
        let bestD = Infinity;
        for (let k = 0; k < K; k++) {
          const c = centers[k];
          const dL = p[0] - c[0];
          const dA = p[1] - c[1];
          const dB = p[2] - c[2];
          const d = dL * dL + dA * dA + dB * dB;
          if (d < bestD) {
            bestD = d;
            bestK = k;
          }
        }
        assignments[i] = bestK;
        sumL[bestK] += p[0];
        sumA[bestK] += p[1];
        sumB[bestK] += p[2];
        counts[bestK] += 1;
      }

      for (let k = 0; k < K; k++) {
        if (counts[k] > 0) {
          centers[k][0] = sumL[k] / counts[k];
          centers[k][1] = sumA[k] / counts[k];
          centers[k][2] = sumB[k] / counts[k];
        }
      }
    }

    const groups = [];
    for (let k = 0; k < K; k++) {
      if (counts[k] === 0) continue;
      const L = centers[k][0];
      const a = centers[k][1];
      const b = centers[k][2];
      const C = Math.hypot(a, b);
      const share = counts[k] / points.length;
      const lin = oklabToLinSrgb(L, a, b);
      const rawHex = linSrgbToHex(lin[0], lin[1], lin[2], true);
      groups.push({ L, a, b, C, share, rawHex });
    }

    const neutrals = groups.filter((g) => g.C < 0.05);
    const lightSource = (neutrals.length > 0 ? neutrals : groups).reduce(
      (best, g) => (g.L > best.L ? g : best),
      (neutrals.length > 0 ? neutrals : groups)[0]
    );
    const darkSource = (neutrals.length > 0 ? neutrals : groups).reduce(
      (best, g) => (g.L < best.L ? g : best),
      (neutrals.length > 0 ? neutrals : groups)[0]
    );

    let lightRaw = lightSource.rawHex;
    let darkRaw = darkSource.rawHex;

    const colourful = groups
      .filter((g) => g.C >= 0.09 && g.share >= 0.004)
      .sort((a, b) => b.share * b.C - a.share * a.C);

    const picked = [];
    for (const g of colourful) {
      let tooClose = false;
      for (const prev of picked) {
        if (Math.hypot(g.L - prev.L, g.a - prev.a, g.b - prev.b) < 0.08) {
          tooClose = true;
          break;
        }
      }
      if (!tooClose) {
        picked.push(g);
        if (picked.length === 3) break;
      }
    }

    let primaryHex;
    if (picked.length >= 1) {
      primaryHex = picked[0].rawHex;
    } else {
      const mostVivid = groups.slice().sort((a, b) => b.share * b.C - a.share * a.C)[0];
      primaryHex = mostVivid ? mostVivid.rawHex : "#2563EB";
      fixes.push("No strong colour was found in the picture, so the closest available colour was used as primary.");
    }

    const primarySafe = avoidPure(primaryHex);
    if (primarySafe !== primaryHex) {
      fixes.push(`Pure ${primaryHex === "#FFFFFF" ? "white" : "black"} in primary was softened to ${primarySafe}.`);
    }

    const fillHarmony = harmony(primarySafe, "split-complementary", "normal");

    let secondaryHex;
    if (picked.length >= 2) {
      secondaryHex = avoidPure(picked[1].rawHex);
      if (secondaryHex !== picked[1].rawHex) {
        fixes.push(`Pure ${picked[1].rawHex === "#FFFFFF" ? "white" : "black"} in secondary was softened to ${secondaryHex}.`);
      }
    } else {
      secondaryHex = fillHarmony.secondary;
      fixes.push("A matching secondary colour was created with split-complementary harmony.");
    }

    let accentHex;
    if (picked.length >= 3) {
      accentHex = avoidPure(picked[2].rawHex);
      if (accentHex !== picked[2].rawHex) {
        fixes.push(`Pure ${picked[2].rawHex === "#FFFFFF" ? "white" : "black"} in accent was softened to ${accentHex}.`);
      }
    } else {
      accentHex = fillHarmony.accent;
      fixes.push("A matching accent colour was created with split-complementary harmony.");
    }

    let lightHex = avoidPure(lightRaw);
    if (lightHex !== lightRaw) {
      fixes.push(`Pure ${lightRaw === "#FFFFFF" ? "white" : "black"} in light neutral was softened to ${lightHex}.`);
    }
    let darkHex = avoidPure(darkRaw);
    if (darkHex !== darkRaw) {
      fixes.push(`Pure ${darkRaw === "#FFFFFF" ? "white" : "black"} in dark neutral was softened to ${darkHex}.`);
    }

    const darkAdj = adjustLightnessForContrast(darkHex, [lightHex], 4.5, -1);
    if (darkAdj.changed) {
      darkHex = darkAdj.hex;
      fixes.push("The dark neutral was darkened so text reaches at least 4.5 : 1 contrast.");
    }

    return {
      core: {
        primary: primarySafe,
        secondary: secondaryHex,
        accent: accentHex,
        dark: darkHex,
        light: lightHex,
      },
      fixes,
    };
  }

  function setPalettes(palettes) {
    if (Array.isArray(palettes)) {
      registeredPalettes = palettes.slice();
    } else {
      registeredPalettes = null;
    }
  }

  function parseCode(text, palettesOpt) {
    if (typeof text !== "string") return null;
    const raw = text.trim();
    if (!raw) return null;

    if (CUSTOM_CODE_RE.test(raw)) {
      const parts = raw.split("-").slice(1).map((p) => "#" + p.toUpperCase());
      const core = {
        primary: parts[0],
        secondary: parts[1],
        accent: parts[2],
        dark: parts[3],
        light: parts[4],
      };
      return {
        type: "custom",
        code: "custom-" + parts.map((p) => p.slice(1)).join("-"),
        core,
      };
    }

    if (!SLUG_RE.test(raw)) return null;

    const list = Array.isArray(palettesOpt) ? palettesOpt : registeredPalettes;
    if (!Array.isArray(list)) return null;

    const match = list.find((p) => p && p.slug === raw);
    if (!match) return null;
    return {
      type: "preset",
      slug: match.slug,
      code: match.slug,
      palette: match,
      core: {
        primary: normalizeHex(match.primary),
        secondary: normalizeHex(match.secondary),
        accent: normalizeHex(match.accent),
        dark: normalizeHex(match.dark),
        light: normalizeHex(match.light),
      },
    };
  }

  function toCode(input) {
    if (typeof input === "string") {
      const parsed = parseCode(input);
      return parsed ? parsed.code : null;
    }
    if (!input || typeof input !== "object") return null;
    if (input.type === "preset" && typeof input.slug === "string") {
      return SLUG_RE.test(input.slug) ? input.slug : null;
    }
    if (typeof input.slug === "string" && !input.primary) {
      return SLUG_RE.test(input.slug) ? input.slug : null;
    }
    const core = input.core && typeof input.core === "object" ? input.core : input;
    const roles = ["primary", "secondary", "accent", "dark", "light"];
    const parts = [];
    for (const r of roles) {
      if (typeof core[r] !== "string" || !HEX_RE.test(core[r].trim())) {
        return null;
      }
      parts.push(core[r].trim().slice(1).toUpperCase());
    }
    return "custom-" + parts.join("-");
  }

  window.UIPalette = {
    SCALE_STEPS: SCALE_STEPS.slice(),
    build,
    harmony,
    fromPixels,
    parseCode,
    toCode,
    setPalettes,
    contrast,
    oklch,
    distance,
  };
})();
