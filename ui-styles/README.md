# UI/UX style database

**Version 1.2 · 9 Dec 2026** (write-up finished 10 Dec 2026) · part of the owner's guideline (chapter 8) · refreshed every December and whenever the
owner asks

Pages made by Claude or Antigravity used to look flat, bland and different in every project, because no look was
chosen on purpose. This database fixes that: every project with screens (web pages, apps, dashboards) **chooses one
style here at planning**, writes it into its style contract (`docs/DESIGN.md`), and every page follows it. Chatbots and
spreadsheets don't choose a style; they keep the guideline's readability rules.

## Contents
1. [How to use it at planning](#how-to-use-it-at-planning)
2. [The 12 styles](#the-12-styles)
3. [Variants: the ways real products use a style](#variants-the-ways-real-products-use-a-style)
4. [Top 10 per year, 2020–2026](#top-10-per-year-20202026)
5. [What is in this folder](#what-is-in-this-folder)
6. [Rules for every style](#rules-for-every-style)
7. [Adding or refreshing a style](#adding-or-refreshing-a-style)
8. [Version log](#version-log)

## How to use it at planning
1. **After the brief, before the milestones**, the planner (Claude; Antigravity in work mode 3) reads the brief and
   picks **two styles** from the table below that suit the project ("Suits" and "Doesn't suit" in each entry).
2. It shows the owner both styles: one line each on why it suits, and their pictures (`pictures/<style>-home-pc-light.jpg`,
   `pictures/<style>-pc-light.jpg` and the others; on the owner's PC also `private/<style>-sheet.jpg`, our demo next
   to real products in that style). If a style has variants, it names the variant it recommends and shows its
   pictures too (`pictures/<style>--<variant>-…`).
3. **The owner chooses** a style and, where the style has them, a variant. The planner then writes the project's
   `docs/DESIGN.md` from [CONTRACT-TEMPLATE.md](CONTRACT-TEMPLATE.md):
   - the colours and sizes, taken from the style's look file `demo/styles/<style>.css`, plus the variant's file
     `demo/styles/<style>--<variant>.css` on top of it (it changes only what differs);
   - the layout (menu shape, tiles, headline size) from `styles.json`, the variant's if one is chosen;
   - the rules;
   - **every known bug** of the style, with how this project prevents it and how it is checked;
   - the Reviewer's checklist.
4. **Contrast is checked before building**, against the real background. Every page job names `docs/DESIGN.md`, and
   the Reviewer ticks its checklist and every known bug on the screenshots.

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
| `demo/` | two demo pages with the same content in every style: a home page (`home.html`) and a dashboard (`index.html`); `demo/styles/<style>.css` is each style's **look file**, the one source of its colours and sizes, and `demo/styles/<style>--<variant>.css` a variant's changes on top of it | Antigravity (code) |
| `pictures/` | our own demo in each style and variant: home page and dashboard, PC and phone, light and dark (free to share) | made by the picture script |
| `private/` | pictures of **real products** in each style, with their source, and one overview sheet per style (our demo next to them): **on the owner's PC only, never uploaded** (other companies' work) | made by the picture script |

Open the demo in a browser: `demo/home.html?style=glass&variant=liquid&theme=dark` or
`demo/index.html?style=glass&theme=light` (any style; `variant` is optional; `light` or `dark`). Without a style, the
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

## Adding or refreshing a style
1. **Refresh** every December, or when the owner asks: a new yearly list, new or upgraded entries, new known bugs.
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
