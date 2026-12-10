# UI/UX style database

**Version 1.3 · 10 Dec 2026** (styles 1.2, palettes 1.0) · part of the owner's guideline (chapter 8) · refreshed every
December and whenever the owner asks

Pages made by Claude or Antigravity used to look flat, bland and different in every project, because no look was
chosen on purpose. This database fixes that: every project with screens (web pages, apps, dashboards) **chooses one
style here at planning** and **one colour palette**, writes both into its style contract (`docs/DESIGN.md`), and every
page follows them. The style gives the shapes, layout and effects; the palette gives every colour. Chatbots and
spreadsheets don't choose a style; they keep the guideline's readability rules.

## Contents
1. [How to use it at planning](#how-to-use-it-at-planning)
2. [The 12 styles](#the-12-styles)
3. [Variants: the ways real products use a style](#variants-the-ways-real-products-use-a-style)
4. [Colour palettes](#colour-palettes)
5. [Top 10 per year, 2020–2026](#top-10-per-year-20202026)
6. [What is in this folder](#what-is-in-this-folder)
7. [Rules for every style](#rules-for-every-style)
8. [Adding or refreshing a style or palette](#adding-or-refreshing-a-style-or-palette)
9. [Version log](#version-log)

## How to use it at planning
1. **After the brief, before the milestones**, the planner (Claude; Antigravity in work mode 3) reads the brief and
   picks **two styles** from the table below that suit the project ("Suits" and "Doesn't suit" in each entry).
2. It shows the owner both styles: one line each on why it suits, and their pictures (`pictures/<style>-home-pc-light.jpg`,
   `pictures/<style>-pc-light.jpg` and the others; on the owner's PC also `private/<style>-sheet.jpg`, our demo next
   to real products in that style). If a style has variants, it names the variant it recommends and shows its
   pictures too (`pictures/<style>--<variant>-…`).
3. **The owner chooses** a style and, where the style has them, a variant.
4. **Then the palette:** the planner recommends **two colour palettes** from [palettes.json](palettes.json) that suit
   the project (industry and mood), one line each on why, with their pictures (`pictures/palettes/card-<slug>.jpg`,
   and `pictures/palettes/<slug>-home-pc-light.jpg` / `-dark.jpg` for the demo in that palette). It also offers
   **"make your own"** (`demo/palette-custom.html`, see [Colour palettes](#colour-palettes)). The owner chooses one, or
   makes one and gives the planner its palette code (`custom-…`).
5. The planner writes the project's `docs/DESIGN.md` from [CONTRACT-TEMPLATE.md](CONTRACT-TEMPLATE.md):
   - the sizes, shapes and effects, taken from the style's look file `demo/styles/<style>.css`, plus the variant's
     file `demo/styles/<style>--<variant>.css` on top of it (it changes only what differs);
   - the layout (menu shape, tiles, headline size) from `styles.json`, the variant's if one is chosen;
   - the **palette**: its 5 codes, its palette code, the colours made from it (`demo/palette.js` makes them; open the
     demo with `&palette=<code>` to see them) and its 60 · 30 · 10 table;
   - the rules;
   - **every known bug** of the style, with how this project prevents it and how it is checked;
   - the Reviewer's checklist.
6. **Contrast is checked before building**, against the real background (the palette's own checks do most of this).
   Every page job names `docs/DESIGN.md`, and the Reviewer ticks its checklist and every known bug on the screenshots,
   and checks that the colours follow the palette.

Without a palette a project keeps the style's own colours, as before.

## The 12 styles

| Style | Years | Look in one line | Suits | Entry |
|---|---|---|---|---|
| Glass (Glassmorphism → Liquid Glass) | 2020–2025 | frosted panels over soft colour light | dashboards, personal tools, media | [glass](styles/glass.md) |
| Neumorphism (Soft UI) | 2020–2021 | soft raised and pressed shapes in one colour | small control panels, calculators | [neumorphism](styles/neumorphism.md) |
| Neo-brutalism | 2021–2024 | thick dark borders, hard shadows, loud flat colour | creative tools, landing pages, playful apps | [neo-brutalism](styles/neo-brutalism.md) |
| Claymorphism | 2021–2023 | puffy, rounded, pastel 3D-like cards | friendly apps, learning, kids, onboarding | [claymorphism](styles/claymorphism.md) |
| Bento grid | 2023–2025 | tidy tiles of different sizes, like a lunch box | overviews, dashboards, feature pages | [bento-grid](styles/bento-grid.md) |
| Material 3 / Material You | 2021–2025 | Google's tonal colours, big rounded shapes | phone-first apps, forms, Android-like tools | [material-3](styles/material-3.md) |
| Fluent 2 | 2021–2024 | Microsoft's calm layers and crisp type | office and business tools, admin pages | [fluent-2](styles/fluent-2.md) |
| Dark SaaS (Linear style) | 2021–2025 | near-black, thin borders, subtle glow, dense data | work tools used all day, developer tools | [dark-saas](styles/dark-saas.md) |
| Aurora gradients | 2021–2024 | vivid flowing colour fields with grain | landing pages, AI tools, sign-up screens | [aurora-gradient](styles/aurora-gradient.md) |
| Swiss bold (big type) | 2020–2026 | strict grid, huge headings, few colours | reports, reading, portfolios, documents | [swiss-bold](styles/swiss-bold.md) |
| Soft minimal | 2020–2026 | airy, light, rounded, one gentle accent | everyday tools, finance, health, forms | [soft-minimal](styles/soft-minimal.md) |
| Tactile (modern skeuomorphism) | 2024–2026 | real-feeling buttons and surfaces, subtle depth | music, hobby, control and "device-like" apps | [tactile](styles/tactile.md) |

Other trends that are not full entries yet: [short-entries.md](styles/short-entries.md).

## Variants: the ways real products use a style
In December 2026 every style was compared with about 5 working commercial products (each entry's part 11 lists
them, with their addresses). The real products use the same style in different ways, so most styles have
**variants**. A variant is named after its look; "seen in" names the products it resembles. It copies the design
language only: no logos, product pictures, texts or paid fonts. The **main look** is the style's own look file; every
other variant adds a small file on top of it. Each variant has light and dark mode and passes every check of its style.

| Style | Main look (seen in) | Other variants (seen in) |
|---|---|---|
| Glass | Soft acrylic (Windows 11) | **Liquid** (Apple iOS, macOS, Vision Pro) · **Dark panel** (Raycast) |
| Neumorphism | the style itself, used as an accent only | none |
| Neo-brutalism | Outlined (Gumroad) | **Colour block** (Linktree, Cash App) · **Playful** (HEY) |
| Claymorphism | Clay icons (Family, Duolingo, Headspace) | **Puffy cards** (design showcases) |
| Bento grid | the style itself | **Showcase** (Apple iPhone, MacBook Pro) · **Developer** (Supabase, Vercel) |
| Material 3 | App (Google Fonts, Gemini) | **Marketing** (Android, Chrome) |
| Fluent 2 | App (Microsoft's apps, Microsoft Learn) | **Microsoft marketing** (Microsoft 365, Copilot, Teams, Edge) |
| Dark SaaS | the style itself | **Mono** (Linear, Cursor) · **Accent** (Supabase) · **Editorial** (Resend) |
| Aurora gradients | Glow ring (mymind, Apple Intelligence) | **Ribbon** (Stripe) · **Dusk** (Superhuman) |
| Swiss bold | the style itself | **Poster** (Wise, Freitag) · **Gallery** (Vitsoe, Pentagram) · **Black** (Uber) |
| Soft minimal | the style itself | **Calm app** (Things, Notion) · **Warm wellness** (Oura, Headspace) |
| Tactile | Hardware (Teenage Engineering, Rabbit) | **Toy** (Playdate, Duolingo) |

27 variants in all: 7 named main looks and 20 variant files. Try any of them in the demo's style chooser
(`demo/index.html` without a style).

## Colour palettes
A **colour palette** is the fixed set of colours an app uses, so every page looks like one product. Here a palette
has **5 core colours**; everything else (lighter and darker steps, buttons, links, status and chart colours, dark
mode) is **made from them** by `demo/palette.js`, and checked. So you only ever choose 5 colours.

| Role | What it is for |
|---|---|
| **Primary** | the brand colour: main buttons, links, the active tab, focus |
| **Secondary** | a supporting colour: second buttons, tags, chart series, coloured bands |
| **Accent** | a small highlight: badges, "new", one bright detail per screen |
| **Dark neutral** | text in light mode, the page in dark mode |
| **Light neutral** | the page in light mode, text in dark mode |

### The 26 palettes (palettes 1.0)
Each is named after its look; "seen in" names the well-known product it resembles (December 2026). It copies only the
colours, never logos, names or texts. Pictures: `pictures/palettes/card-<slug>.jpg` (the card with the codes),
`pictures/palettes/sheet-1.jpg` and `sheet-2.jpg` (all 26), and the demo home page in each palette
(`pictures/palettes/<slug>-home-pc-light.jpg` and `-dark.jpg`).

| # | Palette (seen in) | Industry | Primary | Secondary | Accent | Dark | Light |
|---|---|---|---|---|---|---|---|
| 1 | Trust Indigo (Stripe) | Finance and payments | `#635BFF` | `#00D4FF` | `#FFCB57` | `#0A2540` | `#F6F9FC` |
| 2 | Fresh Lime (Wise) | Finance and payments | `#9FE870` | `#163300` | `#FFC091` | `#0E0F0C` | `#F5F7F2` |
| 3 | Hot Coral (Monzo) | Finance and payments | `#FF4F40` | `#14233C` | `#2BB3E8` | `#091723` | `#F5F2EE` |
| 4 | Night Stage (Spotify) | Music and media | `#1DB954` | `#509BF5` | `#F59B23` | `#121212` | `#F2F2F2` |
| 5 | Cinema Red (Netflix) | Streaming | `#E50914` | `#564D4D` | `#FFA00A` | `#141414` | `#F5F5F1` |
| 6 | Coral Stay (Airbnb) | Travel | `#FF385C` | `#00A699` | `#FC642D` | `#222222` | `#F7F7F7` |
| 7 | Harbour Blue (Booking.com) | Travel | `#0071C2` | `#003580` | `#FEBB02` | `#1A1A1A` | `#F5F5F5` |
| 8 | Owl Green (Duolingo) | Learning | `#58CC02` | `#1CB0F6` | `#FFC800` | `#4B4B4B` | `#F7F7F7` |
| 9 | Aubergine (Slack) | Work chat | `#4A154B` | `#36C5F0` | `#ECB22E` | `#1D1C1D` | `#F4EDE4` |
| 10 | Paper and Ink (Notion) | Productivity | `#2383E2` | `#448361` | `#D9730D` | `#37352F` | `#F7F6F3` |
| 11 | Team Blue (Atlassian (Jira, Trello)) | Work tools | `#0052CC` | `#00B8D9` | `#FFAB00` | `#172B4D` | `#F4F5F7` |
| 12 | Quiet Violet (Linear) | Developer tools | `#5E6AD2` | `#4CB782` | `#F2C94C` | `#08090A` | `#F7F8F8` |
| 13 | Edge Mono (Vercel) | Developer tools | `#0070F3` | `#7928CA` | `#FF0080` | `#111111` | `#FAFAFA` |
| 14 | Open Source (GitHub) | Developer tools | `#2DA44E` | `#0969DA` | `#BF8700` | `#1F2328` | `#F6F8FA` |
| 15 | Market Green (Shopify) | Online shops | `#008060` | `#5C6AC4` | `#EEC200` | `#202223` | `#F6F6F7` |
| 16 | Handmade (Etsy) | Online shops | `#F1641E` | `#4D6BC6` | `#2F7E62` | `#222222` | `#FAF8F5` |
| 17 | Smile Orange (Amazon) | Online shops | `#FF9900` | `#146EB4` | `#00A8E1` | `#232F3E` | `#F3F3F3` |
| 18 | Pin Red (Pinterest) | Social | `#E60023` | `#767676` | `#0074E8` | `#111111` | `#F5F5F5` |
| 19 | Sunset (Instagram) | Social | `#DD2A7B` | `#8134AF` | `#F58529` | `#262626` | `#FAFAFA` |
| 20 | Blurple (Discord) | Gaming and community | `#5865F2` | `#EB459E` | `#FEE75C` | `#23272A` | `#F2F3F5` |
| 21 | Stream Purple (Twitch) | Gaming and community | `#9146FF` | `#FA1ED2` | `#00F593` | `#0E0E10` | `#EFEFF1` |
| 22 | Sunny Calm (Headspace) | Health and wellness | `#F47D31` | `#3A5BD9` | `#FFCE00` | `#2D2C2B` | `#FFF9F0` |
| 23 | Fresh Delivery (Uber Eats) | Food delivery | `#06C167` | `#276EF1` | `#FFC043` | `#141414` | `#F6F6F6` |
| 24 | Electric Mono (Tesla) | Cars and energy | `#3E6AE1` | `#5C5E62` | `#E82127` | `#171A20` | `#F4F4F4` |
| 25 | Newsprint (The Guardian) | News | `#052962` | `#C70000` | `#FFE500` | `#121212` | `#F6F6F6` |
| 26 | Public Service (GOV.UK) | Government | `#1D70B8` | `#00703C` | `#FFDD00` | `#0B0C0C` | `#F3F2F1` |

The codes are typed once, in `palettes.json`; this table is a copy for reading. The demo shows any palette on any
style: `demo/home.html?style=soft-minimal&palette=trust-indigo&theme=dark`.

### What is made from the 5 colours
- **Steps:** each colour gets 11 lighter and darker steps (50 … 950), its own colour being one of them. Steps keep the
  colour's hue: **tints** (lighter), **shades** (darker) and **tones** (greyer) of the same colour.
- **Light and dark mode:** page, cards, text, quiet text, borders, links and the main button for both modes, each
  checked for contrast (text and links ≥ 4.5 : 1, borders ≥ 3 : 1, button label ≥ 4.5 : 1). When a core colour fails,
  the nearest step that passes is used, and the page says so ("Automatic fixes").
- **Status colours:** danger (red), warning (amber), success (green), readable on both backgrounds and clearly
  different from the main button.
- **Chart colours:** 6 colours from the core colours and their tones, every pair easy to tell apart, also for the
  three common kinds of colour blindness; a colour that is too close is replaced by one turned round the colour wheel.
  Plus an **ordered scale** (low → high, 5 steps of the primary) and a **profit/loss scale** (primary ↔ another colour).
- **Never pure white or black.**

### Make your own
`demo/palette-custom.html` (serve the folder on 127.0.0.1, as for the demo) has four ways:
1. **Type the codes:** the 5 codes (empty roles are filled by a harmony rule).
2. **Start from one colour:** one colour plus a harmony rule (monochromatic, analogous, complementary,
   split-complementary, triadic) and calmer / normal / livelier.
3. **From a picture on this PC:** the page finds the main colours of a picture; **the picture never leaves the PC**.
4. **Adobe Color:** a link to [Adobe Color](https://color.adobe.com/create/image) (free); paste its 5 codes back.
   The picture is uploaded to Adobe, so use route 3 for private pictures.
Every way ends in the same result: the checks (✓ / ✗ in plain words), the automatic fixes, and a **palette code**
(`custom-RRGGBB-RRGGBB-RRGGBB-RRGGBB-RRGGBB`) to give Claude. The chooser `demo/palettes.html` shows all 26 with copy
buttons and an industry filter.

### The colour rules in short
| Rule | What it means here |
|---|---|
| **60 · 30 · 10** | about 60 % light neutral (pages, cards), 30 % secondary and dark neutral (text, bands, menus), 10 % primary and accent (buttons, links, highlights). A guide, not a measurement. |
| **One main action colour** | the primary marks the one main action per screen; don't spread it everywhere |
| **Harmony** | colours that sit well together on the colour wheel: monochromatic (one hue), analogous (neighbours), complementary (opposite), split-complementary (the two beside the opposite), triadic (three evenly spaced) |
| **Tints, shades, tones** | lighter, darker and greyer versions of one colour; used for hover, pressed, backgrounds and chart steps instead of new colours |
| **Contrast** | text ≥ 4.5 : 1, large text, borders and chart marks ≥ 3 : 1, against the real background |
| **Status colours only for status** | red, amber and green mean danger, warning and success; never chart series |
| **Chart colours only for data** | different enough from each other, also for colour-blind readers; not used as decoration |
| **No pure white or black** | the guideline's rule; the neutrals are slightly tinted |

The study behind this part (sources, test results): `docs/color-palette-study.md` in the kit workshop project.

## Top 10 per year, 2020–2026
Claude's summary of each year's widely reported UI trends (the sources are in each entry); not an official ranking.
**Bold** = a full entry; the others are short entries. The 2026 list is provisional until the December 2026 refresh.

| # | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 | 2026 |
|---|---|---|---|---|---|---|---|
| 1 | **Neumorphism** | **Glass** | **Neo-brutalism** | **Bento grid** | **Bento grid** | **Glass** (Liquid Glass) | **Glass** |
| 2 | **Glass** | **Material 3** (Material You) | **Dark SaaS** | **Dark SaaS** | **Dark SaaS** | **Material 3** (Expressive) | **Tactile** |
| 3 | Dark mode as default | **Aurora gradients** | **Aurora gradients** | Spatial design | **Swiss bold** | **Tactile** | **Material 3** |
| 4 | 3D illustrations | **Claymorphism** | **Claymorphism** | **Fluent 2** | Spatial design | **Bento grid** | **Bento grid** |
| 5 | **Soft minimal** | **Neo-brutalism** | Y2K revival | **Neo-brutalism** | **Tactile** | **Dark SaaS** | AI-native screens |
| 6 | **Swiss bold** | **Dark SaaS** | **Glass** | **Aurora gradients** | **Aurora gradients** | AI-native screens | **Swiss bold** |
| 7 | Micro-interactions | **Fluent 2** (Windows 11) | Kinetic type | **Swiss bold** | **Neo-brutalism** | **Swiss bold** | **Dark SaaS** |
| 8 | Organic shapes | Y2K revival | **Swiss bold** | Grain textures | **Soft minimal** | **Soft minimal** | **Soft minimal** |
| 9 | Asymmetric layouts | 3D illustrations | Grain textures | **Glass** | Kinetic type | Kinetic type | Kinetic type |
| 10 | Dark-mode neon | **Soft minimal** | **Material 3** | **Soft minimal** | AI-native screens | Maximalism | Organic shapes |

## What is in this folder

| Path | What | Who changes it |
|---|---|---|
| `README.md` | this page: how to use, the lists, the version log | Claude |
| `CONTRACT-TEMPLATE.md` | the template for a project's `docs/DESIGN.md` | Claude |
| `styles.json` | the list of full entries (slug, name, years), each style's layout and its variants: the demo pages, the picture script and the tests read it | Claude (Antigravity for the layout and variant fields) |
| `styles/<style>.md` | one entry per style, with its real products and variants | Claude |
| `styles/short-entries.md` | trends that are not full entries yet | Claude |
| `palettes.json` | the 26 colour palettes (5 codes each, name, "seen in", industry): the one source of their codes; it has its own version (palettes 1.0) | Claude |
| `demo/` | two demo pages with the same content in every style: a home page (`home.html`) and a dashboard (`index.html`); `demo/styles/<style>.css` is each style's **look file**, the one source of its colours and sizes, and `demo/styles/<style>--<variant>.css` a variant's changes on top of it; `demo/palette.js` makes all colours from a palette's 5; `demo/palettes.html` is the palette chooser and `demo/palette-custom.html` "make your own" | Antigravity (code) |
| `pictures/` | our own demo in each style and variant: home page and dashboard, PC and phone, light and dark (free to share); `pictures/palettes/` the palette cards, the two overview sheets, "make your own" and the demo home page in each palette | made by the picture script |
| `private/` | pictures of **real products** in each style, with their source, and one overview sheet per style (our demo next to them): **on the owner's PC only, never uploaded** (other companies' work) | made by the picture script |

Open the demo in a browser: `demo/home.html?style=glass&variant=liquid&theme=dark` or
`demo/index.html?style=glass&theme=light&palette=trust-indigo` (any style; `variant` and `palette` are optional;
`light` or `dark`; `palette` is a slug from `palettes.json` or a `custom-…` code). Without a style, the
page shows the **style chooser**: every style with its variants and links to both pages in light and dark (a plain
tool page, not a style demo). Browsers block these pages when opened straight from disk: serve the folder on this PC
only, for example `.venv\Scripts\python.exe -m http.server 8765 --bind 127.0.0.1 --directory ui-styles`, then open
`http://127.0.0.1:8765/demo/index.html`.

## Rules for every style
On top of each style's own rules, every look file and every project that uses it must keep the guideline's chapter 8:
- **contrast** ≥ 4.5 : 1 for text (3 : 1 for large text and for the edges of inputs and buttons), measured against the
  real background, also behind see-through panels;
- **no pure white or black**;
- buttons, tabs and fields **at least 44 px**;
- **light and dark**, phone (375 px) and PC, with **nothing cut off** and no sideways scrolling;
- **Windows High Contrast** (forced colours) shows clear borders;
- **"reduce motion"** stops all animation;
- **"reduce transparency"** gives solid panels.
- **Charts:** the series colours (`--series-1` … `--series-4`) are clearly different from each other and ≥ 3 : 1
  against the card; status colours (danger, success, warning) are used only for status, never as chart colours.
- **The UI lessons from earlier projects:**
  - all tabs fit on a 375 px phone;
  - every date field shows the date in words next to it ("Tuesday, 8 Dec 2026");
  - words never break in the middle (long values wrap at spaces);
  - charts fill their box;
  - phone pages are also checked with window-sized screenshots, because full-page shots misplace fixed bars.

## Adding or refreshing a style or palette
1. **Refresh** every December, or when the owner asks: a new yearly list, new or upgraded entries, new known bugs;
   and the palettes: check that the "seen in" products still use those colours, add palettes for industries that are
   missing (in `palettes.json` only; raise its version), and let the tests check every palette.
2. **Compare with real products** (part 11 of each entry): `scripts/styleshots.py --references` captures the
   products in `private/sources.txt` (one try each, no clicking, no sign-in) and makes the overview sheets, on this
   PC only. New ways of using a style become new variants.
3. **A new full entry:**
   1. write its entry (same parts and order as the others) and add it to `styles.json`;
   2. Antigravity makes its look file (and any variant files);
   3. the picture script makes its pictures;
   4. the tests check it;
   5. raise the version below.
4. **Published** to the guideline folder with the kit, then pushed. Projects get the new text at their next kit
   install or upgrade (Antigravity's copy: `.antigravity-kit/guideline/ui-styles/`).

## Version log

| Version | Date | What changed |
|---|---|---|
| 1.0 | 8 Dec 2026 | First version: 12 full entries with known bugs, the yearly top 10 2020–2026, short entries, the style contract template, the demo page and pictures. Glass comes from the Asset Tracker feature test (the first proof). |
| 1.1 | 9 Dec 2026 | After comparing with real products: every style has its own layout (menu bar, floating pill or side rail; even or bento tiles; normal, large or giant headline); a new home page next to the dashboard, with a footer showing the database version; the 12 main looks improved to follow the real products (each entry's part 11 says how); home-page pictures. |
| 1.2 | 9 Dec 2026 (entries 10 Dec) | 27 variants (7 named main looks, 20 new variant files) with their own layouts, pictures and checks; the style chooser lists them; each entry has a new part 11 "Real products and variants" (about 5 products per style, with addresses) and part 12 "Pictures"; the contract template has a "variant" line. Real-product pictures and overview sheets stay on the owner's PC only. |
| 1.3 | 10 Dec 2026 | **Colour palettes** (palettes 1.0; styles stay 1.2): 26 tested palettes from 17 industries in `palettes.json`; everything made from 5 core colours (`demo/palette.js`: steps, light and dark colours, status, 6 chart colours safe for colour blindness, ordered and profit/loss scales) with checks; `?palette=` colours the demo on every style and variant (without it nothing changes); the palette chooser and "make your own" pages (codes, one colour + harmony rule, a picture on this PC, Adobe Color); palette pictures; the colour rules (60 · 30 · 10 and others); a palette step at planning and a "Palette" part in the contract template. Same day: **Glass is really see-through again** (main look and "Dark panel": cards about 62 % solid and blurred, clearer colour shapes behind them; a test keeps it so). |
