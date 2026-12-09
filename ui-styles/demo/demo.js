(() => {
  "use strict";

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

  function wireInteractions(slug) {
    const root = document.documentElement;
    const toggleBtn = document.getElementById("theme-toggle");
    const updateToggleLabel = () => {
      const isDark = root.dataset.theme === "dark";
      toggleBtn.textContent = isDark ? "Light mode" : "Dark mode";
      toggleBtn.setAttribute("aria-pressed", String(isDark));
    };
    updateToggleLabel();

    toggleBtn.addEventListener("click", () => {
      const next = root.dataset.theme === "dark" ? "light" : "dark";
      root.dataset.theme = next;
      updateToggleLabel();
      const params = new URLSearchParams(window.location.search);
      params.set("style", slug);
      params.set("theme", next);
      window.history.replaceState(null, "", `?${params.toString()}`);
    });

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

  async function showPicker() {
    const pickerView = document.getElementById("picker-view");
    const pickerGrid = document.getElementById("picker-grid");
    pickerView.hidden = false;

    try {
      const resp = await fetch("../styles.json");
      const data = await resp.json();
      const styles = Array.isArray(data.styles) ? data.styles : [];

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
          const links = document.createElement("div");
          links.className = "picker-links";
          for (const [themeKey, label] of [["light", "Light"], ["dark", "Dark"]]) {
            const a = document.createElement("a");
            a.className = "picker-link";
            a.href = `?style=${encodeURIComponent(slugText)}&theme=${themeKey}`;
            a.textContent = label;
            links.appendChild(a);
          }
          card.appendChild(links);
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

  function showDemo(slug, theme) {
    const safeSlug = /^[a-z0-9-]+$/.test(slug) ? slug : "";
    if (!safeSlug) {
      showPicker();
      return;
    }

    const root = document.documentElement;
    root.dataset.theme = theme === "dark" ? "dark" : "light";
    root.dataset.style = safeSlug;

    const styleLabel = document.getElementById("style-label");
    if (styleLabel) {
      styleLabel.textContent = `${safeSlug} · Dec 2026`;
    }

    renderLineChart();
    renderDonutChart();
    wireInteractions(safeSlug);

    const revealApp = () => {
      document.getElementById("app-topbar").hidden = false;
      document.getElementById("app-tabbar").hidden = false;
      document.getElementById("app-view").hidden = false;
    };

    const link = document.createElement("link");
    link.id = "style-sheet";
    link.rel = "stylesheet";
    link.href = `styles/${safeSlug}.css`;
    link.addEventListener("load", () => {
      revealApp();
      root.dataset.styleReady = "true";
    });
    link.addEventListener("error", () => {
      revealApp();
      root.dataset.styleReady = "error";
    });
    document.head.appendChild(link);
  }

  const params = new URLSearchParams(window.location.search);
  const slugParam = params.get("style");
  const themeParam = params.get("theme") || "light";

  if (slugParam) {
    showDemo(slugParam.trim(), themeParam.trim());
  } else {
    showPicker();
  }
})();
