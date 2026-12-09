# Bento grid

> Content in tidy tiles of different sizes, fitted together like a Japanese lunch box. · Slug `bento-grid` · Look file
> [`demo/styles/bento-grid.css`](../demo/styles/bento-grid.css) · Database 1.2

## 1. Names
Bento grid, bento box layout, bento UI.

## 2. Years
- **Appeared:** around 2022.
- **Peak:** 2023–2024.
- **Status 2026:** a standard layout for overview and feature pages.

## 3. Origin
- **Older roots:** the idea goes back to Microsoft's Metro tiles (Windows Phone, Windows 8).
- **Who made it popular:** Apple's product pages and keynote summary slides (for example for the iPhone 14 Pro) are
  the most cited. Saying it started at a specific keynote (WWDC 2023) is common but **not confirmed**.
- **Who adopted it:** software companies such as Vercel and Linear.

It is a **layout** more than a colour style: it combines well with [soft-minimal](soft-minimal.md) or
[dark-saas](dark-saas.md) colours.

## 4. How to recognise it
1. A grid of rounded tiles, **some 2× wide or 2× tall**, all fitting with equal gaps.
2. Each tile holds **one idea**: one number, one chart, one feature, one picture.
3. One **hero tile** is bigger and says the most important thing.
4. Calm backgrounds; tiles separated by space, not lines.
5. Big numbers and short labels inside tiles.

## 5. How the main parts look
- **Cards:** the tiles: 20–24 px corners, a soft fill, equal 16 px gaps; the hero tile spans 2 columns and 2 rows on PC.
- **Buttons:** simple filled pills inside tiles.
- **Tabs:** a simple segmented control above the grid.
- **Forms:** the form gets its own wide tile.
- **Tables:** a wide tile spanning the full row.
- **Charts:** each chart in its own tile and filling it.
- **Empty screens:** an empty tile with an icon and one action.
- **Messages:** a slim tile across the top.

On a phone, all tiles stack in **one column in reading order**.

## 6. Colour direction
- **Light:** a light warm-grey page with near-white tiles; one or two tiles get a soft accent fill to break the
  rhythm.
- **Dark:** a near-black page with slightly lighter tiles.

The look file is the source. This style may rearrange the layout (CSS grid areas).

## 7. Known bugs
| # | Known bug | Where it was seen | Fix | Check |
|---|---|---|---|---|
| BG1 | **Reading order scrambled**: the visual order of tiles differs from the page order, so keyboard and screen readers jump around, and on phones the stacked order makes no sense | Bento pages using `grid-auto-flow: dense` or reordered grid areas | Page order = reading order; no `dense` packing; on phones one column in page order | auto: at 375 px the tiles' top positions follow their page order |
| BG2 | **Text cut off in small tiles** with fixed heights | Feature grids with fixed tile heights | No fixed heights; `min-height` only; text wraps | auto: no tile's content overflows its box |
| BG3 | **Holes in the grid** at in-between widths, when a big tile wraps | Bento grids that only planned for one width | Planned spans for each width (PC, tablet, phone) that fill every row | review: screenshots at 1280, 768 and 375 px |
| BG4 | **Everything equally loud**: no tile stands out, so nothing is clear | Many bento feature pages | One hero tile, bigger and with the main number; the others quieter | review |

## 8. Speed cost
**Low.** It is a layout; the cost depends on the colours chosen.

## 9. Suits / doesn't suit
- **Suits:** overviews, dashboards, feature or "about" pages, personal summaries.
- **Doesn't suit:** long forms, long text, step-by-step flows.

## 10. References
- freeCodeCamp: [Bento grids in web design](https://www.freecodecamp.org/news/bento-grids-in-web-design/)
- SaaSFrame: [Understanding the bento layout trend](https://www.saasframe.io/blog/the-bento-layout-trend)
- MDN: [CSS grid layout](https://developer.mozilla.org/en-US/docs/Web/CSS/CSS_grid_layout) ·
  [Grid layout and accessibility](https://developer.mozilla.org/en-US/docs/Web/CSS/CSS_grid_layout/Grid_layout_and_accessibility)

## 11. Real products and variants
Studied on 9 Dec 2026 (database 1.2): working commercial products in this style. Their pictures are on the owner's PC only (`private/`, never uploaded: other companies' work); variants copy the design language only, never logos, product pictures, texts or paid fonts.

**Products:** [Apple iPhone](https://www.apple.com/iphone/) · [Apple MacBook Pro](https://www.apple.com/macbook-pro/) · [Vercel](https://vercel.com/) · [Notion](https://www.notion.com/) · [Supabase](https://supabase.com/) · [Apple AirPods](https://www.apple.com/airpods/) (spare).

**What they share:** Tiles of mixed sizes (one big tile, smaller ones around it), large rounded corners, a picture or chart filling each tile, and a giant headline above.

**Our main look (since database 1.1):** real mixed tile sizes, corners of 24 px or more, every tile filled; a giant headline. The exact values are in the look file.

**Variants:** a project that chooses this style also chooses one variant and writes it in its `docs/DESIGN.md`. A variant's look file goes on top of the style's look file and changes only what differs.

| Variant | Seen in | Look | Layout | Look file | Try it |
|---|---|---|---|---|---|
| **Showcase** | Apple iPhone, Apple MacBook Pro | neutral tiles (white on light grey, dark grey on near-black), big drawings, the home headline centred. | menu bar along the top, bento tiles of mixed sizes, giant headline | [`bento-grid--showcase.css`](../demo/styles/bento-grid--showcase.css) | [home](../demo/home.html?style=bento-grid&variant=showcase&theme=light) · [dashboard](../demo/index.html?style=bento-grid&variant=showcase&theme=dark) |
| **Developer** | Supabase, Vercel | white or near-black page, tiles with a 1 px border and no shadow, 12 px corners, small labels in a monospace font, one green accent. | menu bar along the top, bento tiles of mixed sizes, large headline | [`bento-grid--developer.css`](../demo/styles/bento-grid--developer.css) | [home](../demo/home.html?style=bento-grid&variant=developer&theme=light) · [dashboard](../demo/index.html?style=bento-grid&variant=developer&theme=dark) |

## 12. Pictures
Our demo, main look: home page [PC light](../pictures/bento-grid-home-pc-light.jpg) · [PC dark](../pictures/bento-grid-home-pc-dark.jpg) · [phone light](../pictures/bento-grid-home-phone-light.jpg) · [phone dark](../pictures/bento-grid-home-phone-dark.jpg); dashboard [PC light](../pictures/bento-grid-pc-light.jpg) · [PC dark](../pictures/bento-grid-pc-dark.jpg) · [phone light](../pictures/bento-grid-phone-light.jpg) · [phone dark](../pictures/bento-grid-phone-dark.jpg) · [whole page](../pictures/bento-grid-pc-full-light.jpg).
- Showcase: home page [PC light](../pictures/bento-grid--showcase-home-pc-light.jpg) · [PC dark](../pictures/bento-grid--showcase-home-pc-dark.jpg) · [phone light](../pictures/bento-grid--showcase-home-phone-light.jpg) · [phone dark](../pictures/bento-grid--showcase-home-phone-dark.jpg); dashboard [PC light](../pictures/bento-grid--showcase-pc-light.jpg) · [PC dark](../pictures/bento-grid--showcase-pc-dark.jpg) · [phone light](../pictures/bento-grid--showcase-phone-light.jpg) · [phone dark](../pictures/bento-grid--showcase-phone-dark.jpg) · [whole page](../pictures/bento-grid--showcase-pc-full-light.jpg).
- Developer: home page [PC light](../pictures/bento-grid--developer-home-pc-light.jpg) · [PC dark](../pictures/bento-grid--developer-home-pc-dark.jpg) · [phone light](../pictures/bento-grid--developer-home-phone-light.jpg) · [phone dark](../pictures/bento-grid--developer-home-phone-dark.jpg); dashboard [PC light](../pictures/bento-grid--developer-pc-light.jpg) · [PC dark](../pictures/bento-grid--developer-pc-dark.jpg) · [phone light](../pictures/bento-grid--developer-phone-light.jpg) · [phone dark](../pictures/bento-grid--developer-phone-dark.jpg) · [whole page](../pictures/bento-grid--developer-pc-full-light.jpg).

Real products (owner's PC only): `private/bento-grid-*.jpg` and the overview sheet `private/bento-grid-sheet.jpg`, sources and results in `private/README.md`.
