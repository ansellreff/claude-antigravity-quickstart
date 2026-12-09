# Bento grid

> Content in tidy tiles of different sizes, fitted together like a Japanese lunch box. · Slug `bento-grid` · Look file
> [`demo/styles/bento-grid.css`](../demo/styles/bento-grid.css) · Database 1.0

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

## 11. Pictures
Our demo page: [PC light](../pictures/bento-grid-pc-light.jpg) · [PC dark](../pictures/bento-grid-pc-dark.jpg) ·
[phone light](../pictures/bento-grid-phone-light.jpg) · [phone dark](../pictures/bento-grid-phone-dark.jpg) ·
[whole page, PC light](../pictures/bento-grid-pc-full-light.jpg).
Real products (owner's PC only): `private/bento-grid-*.jpg`, sources in `private/README.md`.
