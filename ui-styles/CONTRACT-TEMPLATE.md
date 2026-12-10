# Style contract: <style name>

<!-- Template from the owner's UI/UX style database (ui-styles/CONTRACT-TEMPLATE.md). Copy it to the project's
docs/DESIGN.md at planning, fill in every <...>, and delete these comment lines. -->

**Chosen by the owner, <date>.** Every page and every new part follows this file. The values live in one place in
the code: <where, e.g. the CSS variables at the top of `app/css/app.css`>. The guideline's readability rules still
apply on top (contrast, 44 px targets, no pure white or black, light and dark, phone and PC, nothing cut off).

## The style in short
| | |
|---|---|
| **Names** | <from the entry> |
| **When** | <from the entry> |
| **Recognisable by** | <the entry's "How to recognise it", shortened> |
| **Risks** | <the entry's main risks> |
| **Variant** | <the variant's name and slug from the entry's part 11, e.g. "Liquid (`liquid`)", or "main look" / "none"> |
| **Layout** | <menu: top bar / floating pill / side rail · tiles: even / bento · headline: normal / large / giant, from `styles.json` (the variant's if one is chosen)> |
| **Database entry** | `ui-styles/styles/<style>.md`, version <database version> |

## Palette
<!-- From the palette the owner chose at planning (ui-styles/README.md, "Colour palettes"). Write "none: the style's
own colours" if the owner chose no palette, and delete the rest of this part. -->

| | |
|---|---|
| **Palette** | <name (seen in …)> or "custom", palettes <version> |
| **Palette code** | `<slug or custom-RRGGBB-RRGGBB-RRGGBB-RRGGBB-RRGGBB>` (open the demo with `&palette=<code>` to see it) |
| **Core colours** | primary `<#…>` · secondary `<#…>` · accent `<#…>` · dark neutral `<#…>` · light neutral `<#…>` |
| **Made from it** | `ui-styles/demo/palette.js` → `UIPalette.build(core)`: copy its light and dark values into the token table below (the style keeps its shapes, sizes and effects; every colour comes from the palette) |
| **Automatic fixes** | <the `fixes` it listed, e.g. "links use a darker primary step", or "none"> |

**60 · 30 · 10: which colour goes where**

| Share | Colours | Used for in this project |
|---|---|---|
| about 60 % | light neutral (dark neutral in dark mode) | <pages, cards, …> |
| about 30 % | secondary and dark neutral | <text, menus, bands, second buttons, …> |
| about 10 % | primary and accent | <main buttons, links, active tab, badges, …> |

**Palette rules**
1. One main action colour per screen: the primary (`--accent-1`) marks the main action only.
2. Status colours (`--danger`, `--warning`, `--success`) only for status.
3. Chart colours (`--chart-1` … `-6`, `--series-1` … `-4`, ordered `--seq-1` … `-5`, profit/loss `--div-1` … `-5`)
   only for data, and drawn on `--bg` or a background they reach ≥ 3 : 1 on.
4. No colour code outside the palette: new shades come from its steps (`--pal-<role>-<50…950>`).

## Design tokens (what the code must use)
<!-- Start from the style's look file `ui-styles/demo/styles/<style>.css` (both themes), then apply the variant's
file `ui-styles/demo/styles/<style>--<variant>.css` on top of it, if a variant was chosen (it overrides only what
differs). With a palette, the colour rows come from `UIPalette.build` (part "Palette" above); the other rows still
come from the look file. Change a value only on purpose, and write why in the last column. -->

| Token | Light | Dark | Changed from the look file? |
|---|---|---|---|
| Page base colour (`--bg`) | | | |
| Brightest background colours (`--backdrop-1` … `-4`) | | | |
| Panel fill (`--surface`) / solid fallback (`--surface-solid`) | | | |
| Text / muted text (`--text`, `--muted`) | | | |
| Accent / primary button (`--accent`, `--accent-1`, `--accent-2`, `--on-accent`) | | | |
| Danger / success / warning (status only, never chart colours) | | | |
| Chart series (`--series-1` … `--series-4`): clearly different, each ≥ 3 : 1 on the card | | | |
| Border (`--border`) | | | |
| Corner radius (panels / controls) | | | |
| Shadow | | | |
| Fonts (body / headings) | | | |
| Motion | <what moves, how long; all off with "reduce motion"> | | |

**Contrast checked before building (<date>)**, panel fill over the base and every bright background colour, lowest
ratio: light: text <n>, muted <n>, accent <n>, danger <n> · dark: … · button text on the accent: light <n>, dark <n>.

## Rules
1. **Readable first:** text ≥ 4.5 : 1 (large text and the edges of inputs and buttons ≥ 3 : 1) against the real
   background. If a check fails, change the background or the panel, never make the text lighter.
2. <the style's own rules from its entry>
3. **Fallbacks:** "reduce motion", "reduce transparency" and Windows High Contrast (forced colours) each have a
   working, readable version.
4. **The general UI lessons:**
   - all tabs fit on a 375 px phone;
   - dates in words next to every date field;
   - words never break in the middle;
   - charts fill their box;
   - phone pages are also checked with window-sized screenshots.

## Known bugs of this style, and how this project prevents them
Copied from the database entry. **Every one must be prevented here, and each has a check.** A page is not done while
one of them can happen.

| # | Known bug | Where it was seen | How to prevent it | Check (test or review point) | Status in this project |
|---|---|---|---|---|---|
| <K1> | | | | | <Covered / to add> |

## Checklist for the Reviewer
- [ ] Every page follows the tokens and rules above, in light and dark, on phone and PC
- [ ] Contrast numbers recorded and passing
- [ ] Colours follow the palette: only its tokens, the 60 · 30 · 10 table, one main action colour per screen, status
      and chart colours only for their job
- [ ] Every known bug above prevented and its check passing
- [ ] "Reduce motion", "reduce transparency" and High Contrast checked
- [ ] Screenshots of every page type in both themes (phone also window-sized)
- [ ] <style-specific points from the entry>
