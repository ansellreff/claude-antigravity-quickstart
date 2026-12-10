(() => {
  "use strict";

  const HEX_RE = /^#[0-9A-Fa-f]{6}$/;
  const ROLES = [
    { key: "primary", label: "Primary" },
    { key: "secondary", label: "Secondary" },
    { key: "accent", label: "Accent" },
    { key: "dark", label: "Dark neutral" },
    { key: "light", label: "Light neutral" },
  ];
  const BAR_HEIGHTS = ["46%", "74%", "58%", "92%", "52%", "80%"];

  function copyText(value, btn) {
    const original = btn.dataset.copyLabel || "Copy";
    const markCopied = () => {
      btn.textContent = "Copied";
      if (btn._copyTimer) {
        clearTimeout(btn._copyTimer);
      }
      btn._copyTimer = setTimeout(() => {
        btn.textContent = original;
      }, 2000);
    };

    if (navigator.clipboard && typeof navigator.clipboard.writeText === "function") {
      navigator.clipboard.writeText(value).then(markCopied, () => {
        fallbackCopy(value);
        markCopied();
      });
    } else {
      fallbackCopy(value);
      markCopied();
    }
  }

  function fallbackCopy(value) {
    const ta = document.createElement("textarea");
    ta.value = value;
    ta.setAttribute("readonly", "");
    ta.style.position = "fixed";
    ta.style.left = "-9999px";
    document.body.appendChild(ta);
    ta.select();
    try {
      document.execCommand("copy");
    } catch {
      // ignore if clipboard blocked
    }
    document.body.removeChild(ta);
  }

  function initThemeToggle() {
    const root = document.documentElement;
    const params = new URLSearchParams(window.location.search);
    const initialTheme = params.get("theme") === "dark" ? "dark" : "light";
    root.dataset.theme = initialTheme;

    const btn = document.getElementById("theme-toggle");
    if (!btn) return;

    const syncLabel = () => {
      const isDark = root.dataset.theme === "dark";
      btn.textContent = isDark ? "Light mode" : "Dark mode";
      btn.setAttribute("aria-pressed", String(isDark));
    };
    syncLabel();

    btn.addEventListener("click", () => {
      const next = root.dataset.theme === "dark" ? "light" : "dark";
      root.dataset.theme = next;
      syncLabel();
      const nextParams = new URLSearchParams(window.location.search);
      nextParams.set("theme", next);
      const qs = nextParams.toString();
      window.history.replaceState(null, "", qs ? `?${qs}` : window.location.pathname);
    });
  }

  async function fetchJson(path) {
    try {
      const resp = await fetch(path);
      if (!resp.ok) return null;
      return await resp.json();
    } catch {
      return null;
    }
  }

  function buildMiniScreen(modeKey, modeLabel, modeTokens) {
    const box = document.createElement("div");
    box.className = "pal-mini-screen";
    box.dataset.mode = modeKey;
    box.style.backgroundColor = modeTokens["--bg"];
    box.style.color = modeTokens["--text"];
    box.style.borderColor = modeTokens["--border"];

    const head = document.createElement("div");
    head.className = "pal-mini-head";

    const title = document.createElement("h4");
    title.className = "pal-mini-title";
    title.textContent = modeLabel;
    head.appendChild(title);

    const badge = document.createElement("span");
    badge.className = "pal-mini-badge";
    badge.style.backgroundColor = modeTokens["--surface"];
    badge.style.color = modeTokens["--text"];
    badge.style.border = `1px solid ${modeTokens["--border"]}`;
    const badgeDot = document.createElement("span");
    badgeDot.className = "pal-mini-badge-dot";
    badgeDot.setAttribute("aria-hidden", "true");
    badgeDot.style.backgroundColor = modeTokens["--pal-accent"];
    badge.appendChild(badgeDot);
    const badgeText = document.createElement("span");
    badgeText.textContent = "Accent";
    badge.appendChild(badgeText);
    head.appendChild(badge);
    box.appendChild(head);

    const copy = document.createElement("p");
    copy.className = "pal-mini-copy";
    copy.append("Clear text with ");
    const linkSpan = document.createElement("span");
    linkSpan.className = "pal-mini-link";
    linkSpan.style.color = modeTokens["--accent"];
    linkSpan.textContent = "a readable link";
    copy.appendChild(linkSpan);
    copy.append(".");
    box.appendChild(copy);

    const btnRow = document.createElement("div");
    btnRow.className = "pal-mini-btn-row";
    const fakeBtn = document.createElement("span");
    fakeBtn.className = "pal-mini-btn";
    fakeBtn.style.backgroundColor = modeTokens["--accent-1"];
    fakeBtn.style.color = modeTokens["--on-accent"];
    fakeBtn.textContent = "Main button";
    btnRow.appendChild(fakeBtn);
    box.appendChild(btnRow);

    // 6 chart bars directly on the screen's --bg background (guaranteed >= 3:1)
    const bars = document.createElement("div");
    bars.className = "pal-mini-bars";
    bars.setAttribute("role", "img");
    bars.setAttribute("aria-label", `${modeLabel} 6 chart colours`);
    for (let i = 0; i < 6; i++) {
      const bar = document.createElement("span");
      bar.className = "pal-mini-bar";
      bar.style.height = BAR_HEIGHTS[i];
      bar.style.backgroundColor = modeTokens[`--chart-${i + 1}`];
      bars.appendChild(bar);
    }
    box.appendChild(bars);

    // 5-step ordered strip
    const seq = document.createElement("div");
    seq.className = "pal-mini-seq";
    seq.setAttribute("role", "img");
    seq.setAttribute("aria-label", `${modeLabel} ordered scale`);
    for (let i = 0; i < 5; i++) {
      const step = document.createElement("span");
      step.className = "pal-mini-seq-step";
      step.style.backgroundColor = modeTokens[`--seq-${i + 1}`];
      seq.appendChild(step);
    }
    box.appendChild(seq);

    const codes = document.createElement("p");
    codes.className = "pal-mini-codes";
    codes.style.color = modeTokens["--muted"];
    codes.textContent = `Button ${modeTokens["--accent-1"]} \u00b7 Link ${modeTokens["--accent"]}`;
    box.appendChild(codes);

    return box;
  }

  function buildPaletteCard(options, stylesList) {
    const {
      number,
      name,
      seenIn,
      industry,
      slug,
      code,
      core,
      built,
      isCustom,
    } = options;

    const card = document.createElement("article");
    card.className = "pal-card";
    if (slug) card.dataset.slug = slug;
    if (industry) card.dataset.industry = industry;

    // Header
    const head = document.createElement("div");
    head.className = "pal-card-head";

    const titleWrap = document.createElement("div");
    titleWrap.className = "pal-card-title-wrap";

    if (typeof number === "number") {
      const numEl = document.createElement("span");
      numEl.className = "pal-card-num";
      numEl.textContent = `#${number}`;
      titleWrap.appendChild(numEl);
    }

    const nameEl = document.createElement("h3");
    nameEl.className = "pal-card-name";
    nameEl.textContent = name;
    titleWrap.appendChild(nameEl);

    if (seenIn) {
      const seenEl = document.createElement("p");
      seenEl.className = "pal-card-seen";
      seenEl.textContent = `seen in ${seenIn}`;
      titleWrap.appendChild(seenEl);
    }
    head.appendChild(titleWrap);

    if (industry) {
      const indEl = document.createElement("span");
      indEl.className = "pal-card-industry";
      indEl.textContent = industry;
      head.appendChild(indEl);
    }
    card.appendChild(head);

    // 5 core swatches with visible codes and Copy buttons
    const swatches = document.createElement("div");
    swatches.className = "pal-swatches";
    for (const role of ROLES) {
      const hex = String(core[role.key] || "").toUpperCase();
      const sw = document.createElement("div");
      sw.className = "pal-swatch";
      sw.dataset.role = role.key;

      const chip = document.createElement("div");
      chip.className = "pal-swatch-chip";
      chip.style.backgroundColor = hex;
      sw.appendChild(chip);

      const roleEl = document.createElement("span");
      roleEl.className = "pal-swatch-role";
      roleEl.textContent = role.label;
      sw.appendChild(roleEl);

      const codeEl = document.createElement("span");
      codeEl.className = "pal-swatch-code";
      codeEl.textContent = hex;
      sw.appendChild(codeEl);

      const copyBtn = document.createElement("button");
      copyBtn.type = "button";
      copyBtn.className = "pal-btn pal-copy-btn";
      copyBtn.textContent = "Copy";
      copyBtn.dataset.copyLabel = "Copy";
      copyBtn.setAttribute("aria-label", `Copy ${hex}`);
      copyBtn.addEventListener("click", () => copyText(hex, copyBtn));
      sw.appendChild(copyBtn);

      swatches.appendChild(sw);
    }
    card.appendChild(swatches);

    // 60 - 30 - 10 proportion bar
    const ratioBlock = document.createElement("div");
    ratioBlock.className = "pal-ratio-block";

    const ratioBar = document.createElement("div");
    ratioBar.className = "pal-ratio-bar";
    ratioBar.setAttribute("role", "img");
    ratioBar.setAttribute(
      "aria-label",
      "60 percent light neutral, 30 percent secondary and dark neutral, 10 percent primary and accent"
    );
    const segments = [
      { flex: "60 0 0%", color: core.light },
      { flex: "15 0 0%", color: core.secondary },
      { flex: "15 0 0%", color: core.dark },
      { flex: "5 0 0%", color: core.primary },
      { flex: "5 0 0%", color: core.accent },
    ];
    for (const seg of segments) {
      const el = document.createElement("span");
      el.className = "pal-ratio-seg";
      el.style.flex = seg.flex;
      el.style.backgroundColor = seg.color;
      ratioBar.appendChild(el);
    }
    ratioBlock.appendChild(ratioBar);

    const ratioNote = document.createElement("p");
    ratioNote.className = "pal-ratio-note";
    ratioNote.textContent =
      "About 60 % light neutral, 30 % secondary and dark neutral, 10 % primary and accent";
    ratioBlock.appendChild(ratioNote);
    card.appendChild(ratioBlock);

    // Small light and dark screens
    const screens = document.createElement("div");
    screens.className = "pal-screens";
    screens.appendChild(buildMiniScreen("light", "Light mode", built.light));
    screens.appendChild(buildMiniScreen("dark", "Dark mode", built.dark));
    card.appendChild(screens);

    // Palette code row
    const codeRow = document.createElement("div");
    codeRow.className = "pal-code-row";

    const codeLabelWrap = document.createElement("div");
    codeLabelWrap.className = "pal-code-label-wrap";
    const codeLbl = document.createElement("span");
    codeLbl.className = "pal-code-label";
    codeLbl.textContent = "Palette code:";
    codeLabelWrap.appendChild(codeLbl);

    const codeVal = document.createElement("code");
    codeVal.className = "pal-code-value";
    codeVal.textContent = code;
    codeLabelWrap.appendChild(codeVal);
    codeRow.appendChild(codeLabelWrap);

    const codeCopyBtn = document.createElement("button");
    codeCopyBtn.type = "button";
    codeCopyBtn.className = "pal-btn pal-btn-sm";
    codeCopyBtn.textContent = "Copy";
    codeCopyBtn.dataset.copyLabel = "Copy";
    codeCopyBtn.setAttribute("aria-label", `Copy ${code}`);
    codeCopyBtn.addEventListener("click", () => copyText(code, codeCopyBtn));
    codeRow.appendChild(codeCopyBtn);
    card.appendChild(codeRow);

    if (isCustom) {
      const claudeHint = document.createElement("p");
      claudeHint.className = "pal-claude-hint";
      claudeHint.textContent = "Give this code to Claude to use this palette in your project.";
      card.appendChild(claudeHint);
    }

    // Try it on the demo
    const tryBox = document.createElement("div");
    tryBox.className = "pal-try";

    const tryTop = document.createElement("div");
    tryTop.className = "pal-try-top";

    const selectId = `try-style-${slug || "custom"}-${Math.random().toString(36).slice(2, 7)}`;
    const tryLbl = document.createElement("label");
    tryLbl.className = "pal-try-heading";
    tryLbl.setAttribute("for", selectId);
    tryLbl.textContent = "Try it on the demo";
    tryTop.appendChild(tryLbl);

    const styleSelect = document.createElement("select");
    styleSelect.id = selectId;
    styleSelect.className = "pal-select pal-style-select";
    const safeStyles =
      Array.isArray(stylesList) && stylesList.length > 0
        ? stylesList
        : [{ slug: "soft-minimal", name: "Soft minimal" }];
    for (const st of safeStyles) {
      const opt = document.createElement("option");
      opt.value = st.slug;
      opt.textContent = st.name || st.slug;
      if (st.slug === "soft-minimal") opt.selected = true;
      styleSelect.appendChild(opt);
    }
    tryTop.appendChild(styleSelect);
    tryBox.appendChild(tryTop);

    const linksWrap = document.createElement("div");
    linksWrap.className = "pal-try-links";
    const linkSpecs = [
      { label: "Home \u00b7 Light", page: "home.html", theme: "light" },
      { label: "Home \u00b7 Dark", page: "home.html", theme: "dark" },
      { label: "Dashboard \u00b7 Light", page: "index.html", theme: "light" },
      { label: "Dashboard \u00b7 Dark", page: "index.html", theme: "dark" },
    ];
    const linkEls = linkSpecs.map((spec) => {
      const a = document.createElement("a");
      a.className = "pal-btn pal-btn-sm pal-try-link";
      a.textContent = spec.label;
      linksWrap.appendChild(a);
      return { a, spec };
    });

    const syncTryLinks = () => {
      const chosenStyle = styleSelect.value || safeStyles[0].slug;
      for (const { a, spec } of linkEls) {
        a.href = `${spec.page}?style=${encodeURIComponent(chosenStyle)}&theme=${encodeURIComponent(spec.theme)}&palette=${encodeURIComponent(code)}`;
      }
    };
    syncTryLinks();
    styleSelect.addEventListener("change", syncTryLinks);

    tryBox.appendChild(linksWrap);
    card.appendChild(tryBox);

    return card;
  }

  // =========================================================================
  // Page 1: Palette chooser (palettes.html)
  // =========================================================================
  async function initChooserPage() {
    const grid = document.getElementById("palette-grid");
    const filterEl = document.getElementById("industry-filter");
    const countEl = document.getElementById("palette-count");
    if (!grid || !filterEl) return;

    const [palData, stylesData] = await Promise.all([
      fetchJson("../palettes.json"),
      fetchJson("../styles.json"),
    ]);

    const allPalettes =
      palData && Array.isArray(palData.palettes) ? palData.palettes : [];
    const stylesList =
      stylesData && Array.isArray(stylesData.styles) ? stylesData.styles : [];

    if (window.UIPalette && typeof window.UIPalette.setPalettes === "function") {
      window.UIPalette.setPalettes(allPalettes);
    }

    // Optional ?page=1 (1..13) or ?page=2 (14..26) for overview sheet screenshots
    const params = new URLSearchParams(window.location.search);
    const pageParam = params.get("page");
    let visiblePool = allPalettes.map((pal, idx) => ({ pal, num: idx + 1 }));
    if (pageParam === "1") {
      visiblePool = visiblePool.slice(0, 13);
    } else if (pageParam === "2") {
      visiblePool = visiblePool.slice(13);
    }

    // Populate unique industries in order of appearance
    const seenIndustries = new Set();
    for (const pal of allPalettes) {
      const ind = String(pal.industry || "").trim();
      if (ind && !seenIndustries.has(ind)) {
        seenIndustries.add(ind);
        const opt = document.createElement("option");
        opt.value = ind;
        opt.textContent = ind;
        filterEl.appendChild(opt);
      }
    }

    // Pre-build every palette card once
    const builtCards = visiblePool.map(({ pal, num }) => {
      const core = {
        primary: pal.primary,
        secondary: pal.secondary,
        accent: pal.accent,
        dark: pal.dark,
        light: pal.light,
      };
      const built = window.UIPalette.build(core);
      const card = buildPaletteCard(
        {
          number: num,
          name: pal.name,
          seenIn: pal.seen_in,
          industry: pal.industry,
          slug: pal.slug,
          code: pal.slug,
          core,
          built,
          isCustom: false,
        },
        stylesList
      );
      return { pal, card };
    });

    const renderGrid = () => {
      const chosenIndustry = filterEl.value;
      grid.textContent = "";
      let shown = 0;
      for (const item of builtCards) {
        if (!chosenIndustry || item.pal.industry === chosenIndustry) {
          grid.appendChild(item.card);
          shown += 1;
        }
      }
      if (countEl) {
        countEl.textContent =
          chosenIndustry
            ? `Showing ${shown} of ${visiblePool.length} palettes in ${chosenIndustry}`
            : `Showing all ${shown} palettes`;
      }
    };

    filterEl.addEventListener("change", renderGrid);
    renderGrid();
    document.documentElement.dataset.pageReady = "true";
  }

  // =========================================================================
  // Page 2: Make your own palette (palette-custom.html)
  // =========================================================================
  function formatCheckWithTwoDecimalsOnFail(chk, built) {
    if (chk.ok) return chk.text;
    const isDark = chk.id.endsWith("-dark");
    const baseId = isDark ? chk.id.slice(0, -5) : chk.id;
    const prefix = isDark ? "Dark-mode" : "Light-mode";
    const t = isDark ? built.dark : built.light;
    const bg = t["--bg"];
    const surface = t["--surface"];
    const C = window.UIPalette.contrast;

    if (baseId === "text") {
      const r = Math.min(C(t["--text"], bg), C(t["--text"], surface));
      return `${prefix} text contrast is too low (${r.toFixed(2)} : 1; needs at least 4.5 : 1).`;
    }
    if (baseId === "muted") {
      const r = Math.min(C(t["--muted"], bg), C(t["--muted"], surface));
      return `${prefix} quiet text contrast is too low (${r.toFixed(2)} : 1; needs at least 4.5 : 1).`;
    }
    if (baseId === "button") {
      const r = Math.min(C(t["--on-accent"], t["--accent-1"]), C(t["--on-accent"], t["--accent-2"]));
      return `${prefix} main button label contrast is too low (${r.toFixed(2)} : 1; needs at least 4.5 : 1).`;
    }
    if (baseId === "link") {
      const r = Math.min(C(t["--accent"], bg), C(t["--accent"], surface));
      return `${prefix} link contrast is too low (${r.toFixed(2)} : 1; needs at least 4.5 : 1).`;
    }
    if (baseId === "border") {
      const r = Math.min(C(t["--border"], bg), C(t["--border"], surface));
      return `${prefix} control edge contrast is too low (${r.toFixed(2)} : 1; needs at least 3.0 : 1).`;
    }
    if (baseId === "status") {
      const r = Math.min(
        C(t["--danger"], bg),
        C(t["--danger"], surface),
        C(t["--warning"], bg),
        C(t["--warning"], surface),
        C(t["--success"], bg),
        C(t["--success"], surface)
      );
      return `${prefix} status colours need better contrast (${r.toFixed(2)} : 1) or separation from the button.`;
    }
    if (baseId === "chart") {
      let minBg = Infinity;
      for (let i = 1; i <= 6; i++) {
        minBg = Math.min(minBg, C(t[`--chart-${i}`], bg));
      }
      if (minBg < 3.0) {
        return `${chk.text} (Lowest chart contrast: ${minBg.toFixed(2)} : 1; needs at least 3.0 : 1.)`;
      }
      return chk.text;
    }
    return chk.text;
  }

  function invalidCodeMessage(raw) {
    return `\u201c${raw}\u201d is not a colour code. Use # and 6 characters, like #635BFF.`;
  }

  async function initCustomPage() {
    const stylesData = await fetchJson("../styles.json");
    const stylesList =
      stylesData && Array.isArray(stylesData.styles) ? stylesData.styles : [];

    const tablist = document.getElementById("custom-tablist");
    const tabs = Array.from(tablist ? tablist.querySelectorAll("[role='tab']") : []);
    const panels = tabs.map((t) => document.getElementById(t.getAttribute("aria-controls")));
    const errorBox = document.getElementById("custom-error");
    const resultArea = document.getElementById("result-area");
    const cardHost = document.getElementById("custom-card-host");
    const swapBanner = document.getElementById("swap-banner");
    const swapBtn = document.getElementById("swap-light-dark-btn");
    const checksList = document.getElementById("checks-list");
    const fixesList = document.getElementById("fixes-list");

    let activeTabId = "tab-codes";
    let currentCore = null;
    let currentExtraFixes = [];

    function showError(message) {
      errorBox.textContent = message;
      errorBox.hidden = false;
      resultArea.hidden = true;
      cardHost.textContent = "";
    }

    function clearErrorAndResult() {
      errorBox.textContent = "";
      errorBox.hidden = true;
      resultArea.hidden = true;
      cardHost.textContent = "";
      currentCore = null;
      currentExtraFixes = [];
    }

    function renderResult(core, extraFixes) {
      errorBox.textContent = "";
      errorBox.hidden = true;
      currentCore = { ...core };
      currentExtraFixes = Array.isArray(extraFixes) ? extraFixes.slice() : [];

      const built = window.UIPalette.build(core);
      const customCode = window.UIPalette.toCode(built.core);

      cardHost.textContent = "";
      cardHost.appendChild(
        buildPaletteCard(
          {
            name: "Your custom palette",
            slug: "custom",
            code: customCode,
            core: built.core,
            built,
            isCustom: true,
          },
          stylesList
        )
      );

      // Swap warning if light neutral is darker than dark neutral
      const lightL = window.UIPalette.oklch(core.light).L;
      const darkL = window.UIPalette.oklch(core.dark).L;
      swapBanner.hidden = !(lightL < darkL);

      // Checks with ✓ / ✗ and 2-decimal ratios for failing checks
      checksList.textContent = "";
      for (const chk of built.checks) {
        const li = document.createElement("li");
        li.className = "pal-check-item";
        li.dataset.id = chk.id;
        li.dataset.ok = String(Boolean(chk.ok));

        const mark = document.createElement("span");
        mark.className = "pal-check-mark";
        mark.setAttribute("aria-hidden", "true");
        mark.textContent = chk.ok ? "\u2713" : "\u2717";
        li.appendChild(mark);

        const textSpan = document.createElement("span");
        textSpan.textContent = formatCheckWithTwoDecimalsOnFail(chk, built);
        li.appendChild(textSpan);

        checksList.appendChild(li);
      }

      // Automatic fixes
      const allFixes = currentExtraFixes.concat(built.fixes || []);
      fixesList.textContent = "";
      if (allFixes.length === 0) {
        const li = document.createElement("li");
        li.className = "pal-note";
        li.textContent = "No changes were needed.";
        fixesList.appendChild(li);
      } else {
        for (const fx of allFixes) {
          const li = document.createElement("li");
          li.className = "pal-fix-item";
          li.textContent = fx;
          fixesList.appendChild(li);
        }
      }

      resultArea.hidden = false;
    }

    // ---- Tab 1 (Type the codes) & Tab 4 (Adobe Color) shared 5-field logic ----
    function wireFiveCodeFields(prefix, pickPrefix, fillNoteId) {
      const textInputs = {};
      const pickInputs = {};
      const fillNote = document.getElementById(fillNoteId);

      for (const role of ROLES) {
        const txt = document.getElementById(`${prefix}-${role.key}`);
        const pick = document.getElementById(`${pickPrefix}-${role.key}`);
        textInputs[role.key] = txt;
        pickInputs[role.key] = pick;

        if (txt && pick) {
          txt.addEventListener("input", () => {
            const v = txt.value.trim();
            if (HEX_RE.test(v)) {
              pick.value = v.toLowerCase();
            }
            evaluate();
          });
          pick.addEventListener("input", () => {
            txt.value = pick.value.toUpperCase();
            evaluate();
          });
        }
      }

      function evaluate() {
        const entered = {};
        let nonEmptyCount = 0;

        for (const role of ROLES) {
          const raw = textInputs[role.key] ? textInputs[role.key].value.trim() : "";
          if (!raw) continue;
          nonEmptyCount += 1;
          if (!HEX_RE.test(raw)) {
            if (fillNote) {
              fillNote.hidden = true;
              fillNote.textContent = "";
            }
            showError(invalidCodeMessage(raw));
            return;
          }
          entered[role.key] = raw.toUpperCase();
        }

        if (nonEmptyCount === 0) {
          if (fillNote) {
            fillNote.hidden = true;
            fillNote.textContent = "";
          }
          clearErrorAndResult();
          return;
        }

        const missingRoles = ROLES.filter((r) => !entered[r.key]);
        const extraFixes = [];
        let core;

        if (missingRoles.length === 0) {
          core = entered;
          if (fillNote) {
            fillNote.hidden = true;
            fillNote.textContent = "";
          }
        } else {
          const seed = entered.primary || entered[Object.keys(entered)[0]];
          const filled = window.UIPalette.harmony(seed, "split-complementary", "normal");
          core = {};
          for (const role of ROLES) {
            core[role.key] = entered[role.key] || filled[role.key];
          }
          const missingNames = missingRoles.map((r) => r.label).join(", ");
          const msg = `Filled empty roles (${missingNames}) automatically from ${seed} using split-complementary harmony.`;
          if (fillNote) {
            fillNote.textContent = msg;
            fillNote.hidden = false;
          }
          extraFixes.push(msg);
        }

        renderResult(core, extraFixes);
      }

      function swapLightAndDark() {
        const darkEl = textInputs.dark;
        const lightEl = textInputs.light;
        if (!darkEl || !lightEl) return;
        const darkVal = darkEl.value.trim() || (currentCore ? currentCore.dark : "");
        const lightVal = lightEl.value.trim() || (currentCore ? currentCore.light : "");
        darkEl.value = lightVal;
        lightEl.value = darkVal;
        if (HEX_RE.test(lightVal) && pickInputs.dark) pickInputs.dark.value = lightVal.toLowerCase();
        if (HEX_RE.test(darkVal) && pickInputs.light) pickInputs.light.value = darkVal.toLowerCase();
        evaluate();
      }

      return { evaluate, swapLightAndDark };
    }

    const codesCtrl = wireFiveCodeFields("code", "pick", "codes-fill-note");
    const adobeCtrl = wireFiveCodeFields("adobe", "adobe-pick", "adobe-fill-note");

    // ---- Tab 2 (Start from one colour) ----
    const harmonyHex = document.getElementById("harmony-hex");
    const harmonyPicker = document.getElementById("harmony-picker");
    const ruleRadios = Array.from(document.querySelectorAll("input[name='harmony-rule']"));
    const liveRadios = Array.from(document.querySelectorAll("input[name='harmony-liveliness']"));

    function evaluateHarmony() {
      const raw = harmonyHex ? harmonyHex.value.trim() : "";
      if (!raw) {
        clearErrorAndResult();
        return;
      }
      if (!HEX_RE.test(raw)) {
        showError(invalidCodeMessage(raw));
        return;
      }
      const rule = (ruleRadios.find((r) => r.checked) || {}).value || "split-complementary";
      const liveliness = (liveRadios.find((r) => r.checked) || {}).value || "normal";
      const core = window.UIPalette.harmony(raw.toUpperCase(), rule, liveliness);
      renderResult(core, []);
    }

    if (harmonyHex && harmonyPicker) {
      harmonyHex.addEventListener("input", () => {
        const v = harmonyHex.value.trim();
        if (HEX_RE.test(v)) harmonyPicker.value = v.toLowerCase();
        if (activeTabId === "tab-harmony") evaluateHarmony();
      });
      harmonyPicker.addEventListener("input", () => {
        harmonyHex.value = harmonyPicker.value.toUpperCase();
        if (activeTabId === "tab-harmony") evaluateHarmony();
      });
    }
    for (const radio of ruleRadios.concat(liveRadios)) {
      radio.addEventListener("change", () => {
        if (activeTabId === "tab-harmony") evaluateHarmony();
      });
    }

    // ---- Tab 3 (From a picture on this PC) ----
    const picInput = document.getElementById("picture-file");
    const picPreview = document.getElementById("picture-preview");
    let pictureState = null;

    if (picInput) {
      picInput.addEventListener("change", () => {
        const file = picInput.files && picInput.files[0];
        if (!file) {
          pictureState = null;
          if (picPreview) {
            picPreview.hidden = true;
            picPreview.removeAttribute("src");
          }
          clearErrorAndResult();
          return;
        }

        const reader = new FileReader();
        reader.onerror = () => {
          pictureState = null;
          if (picPreview) picPreview.hidden = true;
          showError("This picture could not be read. Try a JPG or PNG file.");
        };
        reader.onload = () => {
          const dataUrl = typeof reader.result === "string" ? reader.result : "";
          const img = new Image();
          img.onerror = () => {
            pictureState = null;
            if (picPreview) picPreview.hidden = true;
            showError("This picture could not be read. Try a JPG or PNG file.");
          };
          img.onload = () => {
            if (!img.naturalWidth || !img.naturalHeight) {
              pictureState = null;
              if (picPreview) picPreview.hidden = true;
              showError("This picture could not be read. Try a JPG or PNG file.");
              return;
            }
            const targetW = 160;
            const targetH = Math.max(1, Math.round((img.naturalHeight / img.naturalWidth) * targetW));
            const canvas = document.createElement("canvas");
            canvas.width = targetW;
            canvas.height = targetH;
            const ctx = canvas.getContext("2d", { willReadFrequently: true });
            ctx.drawImage(img, 0, 0, targetW, targetH);
            const pixels = ctx.getImageData(0, 0, targetW, targetH).data;
            const extracted = window.UIPalette.fromPixels(pixels);
            pictureState = {
              core: extracted.core,
              fixes: extracted.fixes || [],
            };
            if (picPreview) {
              picPreview.src = dataUrl;
              picPreview.hidden = false;
            }
            renderResult(pictureState.core, pictureState.fixes);
          };
          img.src = dataUrl;
        };
        reader.readAsDataURL(file);
      });
    }

    // ---- Swap light & dark button ----
    if (swapBtn) {
      swapBtn.addEventListener("click", () => {
        if (activeTabId === "tab-codes") {
          codesCtrl.swapLightAndDark();
        } else if (activeTabId === "tab-adobe") {
          adobeCtrl.swapLightAndDark();
        } else if (currentCore) {
          const swapped = {
            ...currentCore,
            dark: currentCore.light,
            light: currentCore.dark,
          };
          if (activeTabId === "tab-picture" && pictureState) {
            pictureState.core = swapped;
          }
          renderResult(swapped, currentExtraFixes);
        }
      });
    }

    // ---- Tab switching & keyboard navigation ----
    function activateTab(tab, moveFocus) {
      activeTabId = tab.id;
      tabs.forEach((other, idx) => {
        const selected = other === tab;
        other.setAttribute("aria-selected", String(selected));
        other.tabIndex = selected ? 0 : -1;
        if (panels[idx]) {
          panels[idx].hidden = !selected;
        }
      });
      if (moveFocus) {
        tab.focus();
      }
      if (activeTabId === "tab-codes") {
        codesCtrl.evaluate();
      } else if (activeTabId === "tab-harmony") {
        evaluateHarmony();
      } else if (activeTabId === "tab-picture") {
        if (pictureState) {
          renderResult(pictureState.core, pictureState.fixes);
        } else {
          clearErrorAndResult();
        }
      } else if (activeTabId === "tab-adobe") {
        adobeCtrl.evaluate();
      }
    }

    tabs.forEach((tab, idx) => {
      tab.addEventListener("click", () => activateTab(tab, false));
      tab.addEventListener("keydown", (event) => {
        let nextIdx = null;
        if (event.key === "ArrowRight" || event.key === "ArrowDown") {
          nextIdx = (idx + 1) % tabs.length;
        } else if (event.key === "ArrowLeft" || event.key === "ArrowUp") {
          nextIdx = (idx - 1 + tabs.length) % tabs.length;
        } else if (event.key === "Home") {
          nextIdx = 0;
        } else if (event.key === "End") {
          nextIdx = tabs.length - 1;
        }
        if (nextIdx !== null) {
          event.preventDefault();
          activateTab(tabs[nextIdx], true);
        }
      });
    });

    document.documentElement.dataset.pageReady = "true";
  }

  initThemeToggle();
  const pageKind = document.body ? document.body.dataset.page : "";
  if (pageKind === "palettes") {
    initChooserPage();
  } else if (pageKind === "palette-custom") {
    initCustomPage();
  }
})();
