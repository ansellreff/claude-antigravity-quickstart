(() => {
  "use strict";

  const ALLOWED_NAV = new Set(["top", "pill", "rail"]);
  const ALLOWED_CARDS = new Set(["grid", "bento"]);
  const ALLOWED_HEADLINE = new Set(["normal", "large", "giant"]);
  const SLUG_RE = /^[a-z0-9-]+$/;

  const LINE_DATA = [
    { label: "Jul", value: 2410 },
    { label: "Aug", value: 2190 },
    { label: "Sep", value: 2320 },
    { label: "Oct", value: 2050 },
    { label: "Nov", value: 2240 },
    { label: "Dec", value: 2170 },
  ];

  const DONUT_DATA = [
    { label: "Housing", value: 1150, pct: 53, colorVar: "--series-1" },
    { label: "Groceries", value: 480, pct: 22, colorVar: "--series-2" },
    { label: "Utilities", value: 290, pct: 13, colorVar: "--series-3" },
    { label: "Leisure", value: 250, pct: 12, colorVar: "--series-4" },
  ];

  const WEEKDAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
  const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

  function resolveLayout(layout) {
    const src = layout && typeof layout === "object" ? layout : {};
    return {
      nav: ALLOWED_NAV.has(src.nav) ? src.nav : "top",
      cards: ALLOWED_CARDS.has(src.cards) ? src.cards : "grid",
      headline: ALLOWED_HEADLINE.has(src.headline) ? src.headline : "normal",
    };
  }

  function formatDateWords(isoDate) {
    const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(isoDate || "").trim());
    if (!match) {
      return "Choose a valid date";
    }
    const year = Number(match[1]);
    const month = Number(match[2]) - 1;
    const day = Number(match[3]);
    const dt = new Date(Date.UTC(year, month, day));
    if (Number.isNaN(dt.getTime())) {
      return "Choose a valid date";
    }
    return `${WEEKDAYS[dt.getUTCDay()]}, ${day} ${MONTHS[dt.getUTCMonth()]} ${year}`;
  }

  function renderLineChart() {
    const host = document.getElementById("line-chart-box");
    if (!host) return;

    const w = 520;
    const h = 210;
    const padL = 46;
    const padR = 16;
    const padT = 16;
    const padB = 30;
    const plotW = w - padL - padR;
    const plotH = h - padT - padB;

    const minV = 1800;
    const maxV = 2600;
    const ticks = [1800, 2000, 2200, 2400, 2600];

    const points = LINE_DATA.map((d, i) => {
      const x = padL + (i / (LINE_DATA.length - 1)) * plotW;
      const y = padT + (1 - (d.value - minV) / (maxV - minV)) * plotH;
      return { ...d, x, y };
    });

    const linePath = points
      .map((p, i) => `${i === 0 ? "M" : "L"}${p.x.toFixed(1)},${p.y.toFixed(1)}`)
      .join(" ");
    const areaPath =
      `${linePath} L${points[points.length - 1].x.toFixed(1)},${(padT + plotH).toFixed(1)} ` +
      `L${points[0].x.toFixed(1)},${(padT + plotH).toFixed(1)} Z`;

    const gridLines = ticks
      .map((val) => {
        const y = padT + (1 - (val - minV) / (maxV - minV)) * plotH;
        return (
          `<line class="chart-grid" x1="${padL}" y1="${y.toFixed(1)}" x2="${w - padR}" y2="${y.toFixed(1)}" />` +
          `<text class="chart-axis-text" x="${padL - 8}" y="${(y + 4).toFixed(1)}" text-anchor="end">$${val}</text>`
        );
      })
      .join("");

    const xLabels = points
      .map(
        (p) =>
          `<text class="chart-axis-text" x="${p.x.toFixed(1)}" y="${h - 8}" text-anchor="middle">${p.label}</text>`
      )
      .join("");

    const dots = points
      .map(
        (p) =>
          `<circle class="chart-dot" cx="${p.x.toFixed(1)}" cy="${p.y.toFixed(1)}" r="4.5">` +
          `<title>${p.label}: $${p.value}</title></circle>`
      )
      .join("");

    host.innerHTML = `
      <svg viewBox="0 0 ${w} ${h}" preserveAspectRatio="xMidYMid meet" aria-hidden="true">
        <defs>
          <linearGradient id="line-area-grad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stop-color="var(--series-1)" stop-opacity="0.28"></stop>
            <stop offset="100%" stop-color="var(--series-1)" stop-opacity="0.02"></stop>
          </linearGradient>
        </defs>
        ${gridLines}
        <path class="chart-area" d="${areaPath}" fill="url(#line-area-grad)"></path>
        <path class="chart-line" d="${linePath}" fill="none" stroke="var(--series-1)" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"></path>
        ${dots}
        ${xLabels}
      </svg>
    `;
  }

  function renderDonutChart() {
    const host = document.getElementById("donut-chart-box");
    const legend = document.getElementById("donut-legend");
    if (!host || !legend) return;

    const size = 180;
    const cx = size / 2;
    const cy = size / 2;
    const radius = 64;
    const strokeW = 24;
    const circumference = 2 * Math.PI * radius;
    const total = DONUT_DATA.reduce((sum, item) => sum + item.value, 0);

    let offset = 0;
    const slices = DONUT_DATA.map((item) => {
      const length = (item.value / total) * circumference;
      const seg =
        `<circle class="donut-slice" cx="${cx}" cy="${cy}" r="${radius}" fill="none" ` +
        `stroke="var(${item.colorVar})" stroke-width="${strokeW}" ` +
        `stroke-dasharray="${length.toFixed(2)} ${(circumference - length).toFixed(2)}" ` +
        `stroke-dashoffset="${(-offset).toFixed(2)}" transform="rotate(-90 ${cx} ${cy})">` +
        `<title>${item.label}: $${item.value} (${item.pct}%)</title></circle>`;
      offset += length;
      return seg;
    }).join("");

    host.innerHTML = `
      <svg viewBox="0 0 ${size} ${size}" preserveAspectRatio="xMidYMid meet" aria-hidden="true">
        <circle class="donut-track" cx="${cx}" cy="${cy}" r="${radius}" fill="none" stroke="var(--border)" stroke-width="${strokeW}" stroke-opacity="0.35"></circle>
        ${slices}
        <text class="donut-total-num" x="${cx}" y="${cy - 2}" text-anchor="middle">$${total.toLocaleString("en-US")}</text>
        <text class="donut-total-sub" x="${cx}" y="${cy + 16}" text-anchor="middle">Dec total</text>
      </svg>
    `;

    legend.innerHTML = DONUT_DATA.map(
      (item) => `
        <li class="legend-item">
          <span class="legend-left">
            <span class="legend-swatch" style="background: var(${item.colorVar});"></span>
            <span>${item.label}</span>
          </span>
          <strong>$${item.value} (${item.pct}%)</strong>
        </li>
      `
    ).join("");
  }

  function buildPageQuery(slug, variantForUrl, theme, paletteForUrl) {
    const parts = [`style=${encodeURIComponent(slug)}`];
    if (variantForUrl) {
      parts.push(`variant=${encodeURIComponent(variantForUrl)}`);
    }
    parts.push(`theme=${encodeURIComponent(theme)}`);
    if (paletteForUrl) {
      parts.push(`palette=${encodeURIComponent(paletteForUrl)}`);
    }
    return `?${parts.join("&")}`;
  }

  function buildAllStylesHref(paletteForUrl) {
    return paletteForUrl ? `index.html?palette=${encodeURIComponent(paletteForUrl)}` : "index.html";
  }

  function updateDynamicLinks(slug, variantForUrl, theme, paletteForUrl) {
    const q = buildPageQuery(slug, variantForUrl, theme, paletteForUrl);
    const homeHref = `home.html${q}`;
    const dashHref = `index.html${q}`;
    const entryHref = `../styles/${encodeURIComponent(slug)}.md`;
    const allStylesHref = buildAllStylesHref(paletteForUrl);

    const brandLink = document.getElementById("brand-link");
    if (brandLink) brandLink.href = homeHref;

    const topbarAll = document.getElementById("topbar-all-styles");
    if (topbarAll) topbarAll.href = allStylesHref;

    const navHome = document.getElementById("nav-home");
    if (navHome) navHome.href = homeHref;

    const navBudget = document.getElementById("nav-budget");
    if (navBudget) navBudget.href = dashHref;

    const navHelp = document.getElementById("nav-help");
    if (navHelp) navHelp.href = entryHref;

    const heroOpen = document.getElementById("hero-open-budget");
    if (heroOpen) heroOpen.href = dashHref;

    const footerHome = document.getElementById("footer-home-link");
    if (footerHome) footerHome.href = homeHref;

    const footerAbout = document.getElementById("footer-about-link");
    if (footerAbout) footerAbout.href = entryHref;

    const footerAll = document.getElementById("footer-all-styles");
    if (footerAll) footerAll.href = allStylesHref;
  }

  function renderFooter(
    slug,
    variantForUrl,
    styleName,
    variantName,
    version,
    dateStr,
    theme,
    paletteForUrl,
    paletteFooterSuffix
  ) {
    const metaEl = document.getElementById("footer-meta");
    const linksEl = document.getElementById("footer-links");
    if (!metaEl || !linksEl) return;

    const isDashboard = document.body.dataset.page !== "home";
    const verPart = version ? `Style database ${version}` : "Style database";
    const datePart = dateStr ? ` (${dateStr})` : "";
    const styleDisplay = variantName ? `${styleName} \u00b7 ${variantName}` : styleName;
    const palettePart = paletteFooterSuffix ? ` \u00b7 ${paletteFooterSuffix}` : "";
    metaEl.textContent = `Home budget \u00b7 UI style demo \u00b7 ${styleDisplay} \u00b7 ${verPart}${datePart}${palettePart}`;

    linksEl.textContent = "";

    const aboutLink = document.createElement("a");
    aboutLink.id = "footer-about-link";
    aboutLink.className = "footer-link";
    aboutLink.href = `../styles/${encodeURIComponent(slug)}.md`;
    aboutLink.textContent = "About this style";
    linksEl.appendChild(aboutLink);

    const allLink = document.createElement("a");
    allLink.id = "footer-all-styles";
    allLink.className = "footer-link";
    allLink.href = buildAllStylesHref(paletteForUrl);
    allLink.textContent = "All styles";
    linksEl.appendChild(allLink);

    if (isDashboard) {
      const homeLink = document.createElement("a");
      homeLink.id = "footer-home-link";
      homeLink.className = "footer-link";
      homeLink.href = `home.html${buildPageQuery(slug, variantForUrl, theme, paletteForUrl)}`;
      homeLink.textContent = "Home page";
      linksEl.appendChild(homeLink);
    }
  }

  function applyPaletteTokens(root, builtPalette, theme) {
    if (!builtPalette) return;
    const modeTokens = theme === "dark" ? builtPalette.dark : builtPalette.light;
    if (!modeTokens) return;
    for (const [prop, val] of Object.entries(modeTokens)) {
      root.style.setProperty(prop, val);
    }
  }

  function wireInteractions(slug, getVariantForUrl, getPaletteState) {
    const root = document.documentElement;
    const toggleBtn = document.getElementById("theme-toggle");
    if (toggleBtn) {
      const updateToggleLabel = () => {
        const isDark = root.dataset.theme === "dark";
        toggleBtn.textContent = isDark ? "Light mode" : "Dark mode";
        toggleBtn.setAttribute("aria-pressed", String(isDark));
      };
      updateToggleLabel();

      toggleBtn.addEventListener("click", () => {
        const next = root.dataset.theme === "dark" ? "light" : "dark";
        const variantForUrl = getVariantForUrl();
        const palState = getPaletteState();
        root.dataset.theme = next;
        if (palState.built) {
          applyPaletteTokens(root, palState.built, next);
        }
        updateToggleLabel();
        updateDynamicLinks(slug, variantForUrl, next, palState.urlCode);
        window.history.replaceState(
          null,
          "",
          buildPageQuery(slug, variantForUrl, next, palState.urlCode)
        );
      });
    }

    const tabs = Array.from(document.querySelectorAll(".tab[role='tab']"));
    tabs.forEach((tab) => {
      tab.addEventListener("click", () => {
        tabs.forEach((other) => {
          const active = other === tab;
          other.classList.toggle("is-active", active);
          other.setAttribute("aria-selected", String(active));
        });
      });
    });

    const dateInput = document.getElementById("entry-date");
    const dateWords = document.getElementById("date-words");
    if (dateInput && dateWords) {
      dateWords.textContent = formatDateWords(dateInput.value);
      dateInput.addEventListener("input", () => {
        dateWords.textContent = formatDateWords(dateInput.value);
      });
    }

    const form = document.getElementById("budget-form");
    if (form) {
      form.addEventListener("submit", (event) => {
        event.preventDefault();
      });
    }

    const resetBtn = document.getElementById("reset-form-btn");
    if (resetBtn && form) {
      resetBtn.addEventListener("click", () => {
        form.reset();
        if (dateInput && dateWords) {
          dateWords.textContent = formatDateWords(dateInput.value);
        }
      });
    }

    const dialog = document.getElementById("detail-dialog");
    const openBtn = document.getElementById("open-dialog-btn");
    const closeBtn = document.getElementById("close-dialog-btn");
    const confirmBtn = document.getElementById("confirm-dialog-btn");
    if (dialog && openBtn) {
      openBtn.addEventListener("click", () => {
        if (!dialog.open) {
          dialog.showModal();
        }
      });
      if (closeBtn) {
        closeBtn.addEventListener("click", () => dialog.close());
      }
      if (confirmBtn) {
        confirmBtn.addEventListener("click", () => dialog.close());
      }
    }
  }

  async function fetchStylesMeta() {
    try {
      const resp = await fetch("../styles.json");
      if (!resp.ok) return null;
      return await resp.json();
    } catch {
      return null;
    }
  }

  async function fetchPalettesMeta() {
    try {
      const resp = await fetch("../palettes.json");
      if (!resp.ok) return null;
      return await resp.json();
    } catch {
      return null;
    }
  }

  function resolvePaletteParam(paletteParam, palettesData) {
    const raw = String(paletteParam || "").trim();
    if (!raw || !window.UIPalette) return null;
    const list =
      palettesData && Array.isArray(palettesData.palettes) ? palettesData.palettes : [];
    if (list.length > 0 && typeof window.UIPalette.setPalettes === "function") {
      window.UIPalette.setPalettes(list);
    }
    const parsed = window.UIPalette.parseCode(raw, list);
    if (!parsed || !parsed.core) return null;
    const palVersion =
      palettesData && palettesData.version ? String(palettesData.version) : "1.0";
    if (parsed.type === "preset") {
      const entry = list.find((p) => p && p.slug === parsed.slug) || null;
      const name = entry && entry.name ? String(entry.name) : parsed.slug;
      return {
        attr: parsed.slug,
        urlCode: parsed.slug,
        footerSuffix: `Palette: ${name} (palettes ${palVersion})`,
        core: parsed.core,
      };
    }
    return {
      attr: "custom",
      urlCode: parsed.code,
      footerSuffix: "Palette: custom",
      core: parsed.core,
    };
  }

  function buildLinkGroups(slugText, variantForUrl, paletteForUrl) {
    const groups = document.createElement("div");
    groups.className = "picker-groups";

    for (const [groupLabel, pageFile] of [
      ["Home", "home.html"],
      ["Dashboard", "index.html"],
    ]) {
      const row = document.createElement("div");
      row.className = "picker-group";

      const rowLabel = document.createElement("span");
      rowLabel.className = "picker-group-label";
      rowLabel.textContent = groupLabel;
      row.appendChild(rowLabel);

      const links = document.createElement("div");
      links.className = "picker-links";
      for (const [themeKey, label] of [
        ["light", "Light"],
        ["dark", "Dark"],
      ]) {
        const a = document.createElement("a");
        a.className = "picker-link";
        a.href = `${pageFile}${buildPageQuery(slugText, variantForUrl, themeKey, paletteForUrl)}`;
        a.textContent = label;
        links.appendChild(a);
      }
      row.appendChild(links);
      groups.appendChild(row);
    }

    return groups;
  }

  async function showPicker(paletteParam) {
    const pickerView = document.getElementById("picker-view");
    const pickerGrid = document.getElementById("picker-grid");
    pickerView.hidden = false;

    try {
      const [data, palettesData] = await Promise.all([
        fetchStylesMeta(),
        paletteParam ? fetchPalettesMeta() : Promise.resolve(null),
      ]);
      if (!data) throw new Error("Missing styles.json");
      const styles = Array.isArray(data.styles) ? data.styles : [];
      const resolvedPal = resolvePaletteParam(paletteParam, palettesData);
      const pickerPaletteCode = resolvedPal ? resolvedPal.urlCode : "";

      const checks = await Promise.all(
        styles.map(async (item) => {
          try {
            const headResp = await fetch(`styles/${item.slug}.css`, { method: "HEAD" });
            return { ...item, available: headResp.ok };
          } catch {
            return { ...item, available: false };
          }
        })
      );

      pickerGrid.textContent = "";
      for (const item of checks) {
        const slugText = String(item.slug || "");
        const nameText = String(item.name || "");
        const yearsText = String(item.years || "");
        const variants = Array.isArray(item.variants) ? item.variants : [];

        const card = document.createElement("article");
        card.className = "picker-item";
        card.setAttribute("role", "listitem");
        card.dataset.slug = slugText;
        card.dataset.available = String(Boolean(item.available));

        const heading = document.createElement("h2");
        heading.textContent = nameText;
        card.appendChild(heading);

        const meta = document.createElement("p");
        meta.className = "picker-meta";
        meta.append("Slug: ");
        const codeEl = document.createElement("code");
        codeEl.textContent = slugText;
        meta.appendChild(codeEl);
        meta.append(` \u00b7 ${yearsText}`);
        card.appendChild(meta);

        if (item.available) {
          const variantsWrap = document.createElement("div");
          variantsWrap.className = "picker-variants";

          const mainVar = variants.find((v) => v && v.main === true) || null;
          const otherVars = variants.filter((v) => v && v.main !== true);

          if (mainVar) {
            const block = document.createElement("div");
            block.className = "picker-variant";
            block.dataset.variant = String(mainVar.slug || "");

            const head = document.createElement("div");
            head.className = "picker-variant-head";
            const vName = document.createElement("span");
            vName.className = "picker-variant-name";
            vName.textContent = String(mainVar.name || "");
            head.appendChild(vName);
            const badge = document.createElement("span");
            badge.className = "picker-main-badge";
            badge.textContent = "main look";
            head.appendChild(badge);
            block.appendChild(head);

            if (mainVar.seen_in) {
              const seen = document.createElement("p");
              seen.className = "picker-variant-seen";
              seen.textContent = `seen in ${String(mainVar.seen_in)}`;
              block.appendChild(seen);
            }

            block.appendChild(buildLinkGroups(slugText, "", pickerPaletteCode));
            variantsWrap.appendChild(block);
          } else {
            const mainBlock = document.createElement("div");
            mainBlock.className = "picker-variant";
            mainBlock.dataset.variant = "";

            const head = document.createElement("div");
            head.className = "picker-variant-head";
            const badge = document.createElement("span");
            badge.className = "picker-main-badge";
            badge.textContent = "main look";
            head.appendChild(badge);
            mainBlock.appendChild(head);

            mainBlock.appendChild(buildLinkGroups(slugText, "", pickerPaletteCode));
            variantsWrap.appendChild(mainBlock);
          }

          for (const v of otherVars) {
            const vSlug = String(v.slug || "");
            const block = document.createElement("div");
            block.className = "picker-variant";
            block.dataset.variant = vSlug;

            const head = document.createElement("div");
            head.className = "picker-variant-head";
            const vName = document.createElement("span");
            vName.className = "picker-variant-name";
            vName.textContent = String(v.name || "");
            head.appendChild(vName);
            block.appendChild(head);

            if (v.seen_in) {
              const seen = document.createElement("p");
              seen.className = "picker-variant-seen";
              seen.textContent = `seen in ${String(v.seen_in)}`;
              block.appendChild(seen);
            }

            block.appendChild(buildLinkGroups(slugText, vSlug, pickerPaletteCode));
            variantsWrap.appendChild(block);
          }

          card.appendChild(variantsWrap);
        } else {
          const status = document.createElement("span");
          status.className = "picker-status";
          status.textContent = "not built yet";
          card.appendChild(status);
        }

        pickerGrid.appendChild(card);
      }
    } catch {
      pickerGrid.textContent = "";
      const errP = document.createElement("p");
      errP.textContent = "Could not load styles.json. Serve the ui-styles folder over HTTP to use the picker.";
      pickerGrid.appendChild(errP);
    } finally {
      document.documentElement.dataset.styleReady = "true";
    }
  }

  function loadStylesheet(id, href) {
    return new Promise((resolve) => {
      const link = document.createElement("link");
      link.id = id;
      link.rel = "stylesheet";
      link.href = href;
      link.addEventListener("load", () => resolve(true));
      link.addEventListener("error", () => resolve(false));
      document.head.appendChild(link);
    });
  }

  async function showDemo(slug, variantParam, theme, paletteParam) {
    const safeSlug = SLUG_RE.test(slug) ? slug : "";
    if (!safeSlug) {
      showPicker(paletteParam);
      return;
    }

    const safeVariantParam = variantParam && SLUG_RE.test(variantParam) ? variantParam : "";
    const safeTheme = theme === "dark" ? "dark" : "light";
    const root = document.documentElement;
    root.dataset.theme = safeTheme;
    root.dataset.style = safeSlug;

    let activeVariantForUrl = "";
    const paletteState = { built: null, urlCode: "", footerSuffix: "" };

    renderLineChart();
    renderDonutChart();
    wireInteractions(safeSlug, () => activeVariantForUrl, () => paletteState);

    const revealApp = () => {
      const topbar = document.getElementById("app-topbar");
      const tabbar = document.getElementById("app-tabbar");
      const view = document.getElementById("app-view");
      const footer = document.getElementById("app-footer");
      if (topbar) topbar.hidden = false;
      if (tabbar) tabbar.hidden = false;
      if (view) view.hidden = false;
      if (footer) footer.hidden = false;
    };

    const [metaData, palettesData, baseCssOk] = await Promise.all([
      fetchStylesMeta(),
      paletteParam ? fetchPalettesMeta() : Promise.resolve(null),
      loadStylesheet("style-sheet", `styles/${safeSlug}.css`),
    ]);

    const stylesList = metaData && Array.isArray(metaData.styles) ? metaData.styles : [];
    const entry = stylesList.find((item) => item && item.slug === safeSlug) || null;
    const variants = entry && Array.isArray(entry.variants) ? entry.variants : [];
    const mainVariant = variants.find((v) => v && v.main === true) || null;
    const matchedVariant = safeVariantParam
      ? variants.find((v) => v && v.slug === safeVariantParam) || null
      : null;

    let variantCssOk = true;
    let activeVariantSlug = "";
    let activeVariantName = "";
    let activeLayoutObj = entry ? entry.layout : null;

    if (matchedVariant && matchedVariant.main !== true) {
      activeVariantSlug = String(matchedVariant.slug || "");
      activeVariantName = String(matchedVariant.name || "");
      activeVariantForUrl = activeVariantSlug;
      if (matchedVariant.layout) {
        activeLayoutObj = matchedVariant.layout;
      }
      variantCssOk = await loadStylesheet(
        "variant-sheet",
        `styles/${safeSlug}--${activeVariantSlug}.css`
      );
    } else if (mainVariant) {
      activeVariantSlug = String(mainVariant.slug || "");
      activeVariantName = String(mainVariant.name || "");
      activeVariantForUrl = matchedVariant && matchedVariant.main === true ? activeVariantSlug : "";
    } else {
      activeVariantSlug = "";
      activeVariantName = "";
      activeVariantForUrl = "";
    }

    const layout = resolveLayout(activeLayoutObj);
    root.dataset.nav = layout.nav;
    root.dataset.cards = layout.cards;
    root.dataset.headline = layout.headline;
    if (activeVariantSlug) {
      root.dataset.variant = activeVariantSlug;
    } else {
      delete root.dataset.variant;
    }

    // Apply palette tokens after look file(s) and palettes.json are in place
    const resolvedPal = resolvePaletteParam(paletteParam, palettesData);
    if (resolvedPal) {
      const built = window.UIPalette.build(resolvedPal.core);
      paletteState.built = built;
      paletteState.urlCode = resolvedPal.urlCode;
      paletteState.footerSuffix = resolvedPal.footerSuffix;
      applyPaletteTokens(root, built, safeTheme);
      root.dataset.palette = resolvedPal.attr;
    }

    const styleLabel = document.getElementById("style-label");
    if (styleLabel) {
      styleLabel.textContent = activeVariantName
        ? `${safeSlug} \u00b7 ${activeVariantName} \u00b7 Dec 2026`
        : `${safeSlug} \u00b7 Dec 2026`;
    }

    const styleName = entry && entry.name ? String(entry.name) : safeSlug;
    const version = metaData && metaData.version ? String(metaData.version) : "";
    const dateStr = metaData && metaData.date ? String(metaData.date) : "";

    renderFooter(
      safeSlug,
      activeVariantForUrl,
      styleName,
      activeVariantName,
      version,
      dateStr,
      safeTheme,
      paletteState.urlCode,
      paletteState.footerSuffix
    );
    updateDynamicLinks(safeSlug, activeVariantForUrl, safeTheme, paletteState.urlCode);

    revealApp();
    root.dataset.styleReady = baseCssOk && variantCssOk ? "true" : "error";
  }

  const params = new URLSearchParams(window.location.search);
  const slugParam = params.get("style");
  const variantParam = params.get("variant") || "";
  const themeParam = params.get("theme") || "light";
  const paletteParam = params.get("palette") || "";

  if (slugParam) {
    showDemo(slugParam.trim(), variantParam.trim(), themeParam.trim(), paletteParam.trim());
  } else {
    showPicker(paletteParam.trim());
  }
})();
