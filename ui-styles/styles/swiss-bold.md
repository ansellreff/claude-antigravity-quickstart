# Swiss bold (big type)

> A strict grid, huge confident headings, few colours, lots of white space. · Slug `swiss-bold` · Look file
> [`demo/styles/swiss-bold.css`](../demo/styles/swiss-bold.css) · Database 1.0

## 1. Names
Swiss style, International Typographic Style, big type, bold minimalism, editorial design.

## 2. Years
- **Background:** the International Typographic Style of the 1950s–60s (Switzerland).
- **On screens:** strong throughout 2020–2026, renewed by the "big type" trend.
- **Status 2026:** timeless; common for reports, portfolios and editorial products.

## 3. Origin
- **Where it comes from:** the Swiss designers of the 1950s (Josef Müller-Brockmann and others), with grids,
  sans-serif type and clear hierarchy.
- **On screens:** brought back as "big type" and editorial layouts, now easy with variable fonts and fluid font sizes
  (`clamp()`).

## 4. How to recognise it
1. **Huge headings** and big numbers; strong difference between heading and body sizes.
2. A **strict grid**: everything lines up on clear columns.
3. **Few colours**: black-ish and white-ish plus one strong accent (often red).
4. Lots of white space; content in clear blocks.
5. Sans-serif type (grotesque); left-aligned, ragged right.
6. Lines and rules instead of shadows and boxes.

## 5. How the main parts look
- **Cards:** often no boxes, just blocks separated by space and thin rules; when needed, flat with a rule on top.
- **Buttons:** rectangular, solid near-black or accent, bold label.
- **Tabs:** bold text with a thick underline on the selected one.
- **Forms:** labels above, underlined or simple boxed inputs.
- **Tables:** clean, with strong header rules and generous rows.
- **Charts:** simple bars and lines in the accent and greys, big labels.
- **Empty screens:** one big sentence and a button.
- **Messages:** a thin bar with a bold label word ("Saved", "Error").

## 6. Colour direction
- **Light:** an off-white page, near-black text (never pure black), one strong accent (for example a deep red), greys
  for rules.
- **Dark:** a near-black page, near-white text, a lighter version of the accent.

The look file is the source.

## 7. Known bugs
| # | Known bug | Where it was seen | Fix | Check |
|---|---|---|---|---|
| S1 | **Huge headings overflow on phones** or words get split mid-word | Big-type sites on small screens | Fluid sizes with `clamp()`; no forced word breaks | auto: no sideways scrolling at 375 px; no `word-break: break-all` |
| S2 | **States shown only by colour** (with so few colours, error and success look alike) | Monochrome designs | Every state has a word or icon as well as a colour | review: messages and errors have a label word |
| S3 | **The grid breaks at in-between widths** (tablet) | Grids designed only for PC and phone | Planned columns for PC, tablet and phone | review: screenshots at 1280, 768 and 375 px |
| S4 | **Thin, light fonts at small sizes are hard to read** | Light-weight grotesques used for body text | Body text ≥ 16 px and weight ≥ 400 | auto: body text at least 16 px |

## 8. Speed cost
**Very low.**

## 9. Suits / doesn't suit
- **Suits:** reports, reading apps, documents, portfolios, data summaries, guides.
- **Doesn't suit:** playful apps; screens with very many small controls.

## 10. References
- Wikipedia: [International Typographic Style](https://en.wikipedia.org/wiki/International_Typographic_Style)
- MDN: [clamp()](https://developer.mozilla.org/en-US/docs/Web/CSS/clamp)
- W3C WCAG 2.2: [1.4.1 Use of colour](https://www.w3.org/WAI/WCAG22/Understanding/use-of-color.html)

## 11. Pictures
Our demo page: [PC light](../pictures/swiss-bold-pc-light.jpg) · [PC dark](../pictures/swiss-bold-pc-dark.jpg) ·
[phone light](../pictures/swiss-bold-phone-light.jpg) · [phone dark](../pictures/swiss-bold-phone-dark.jpg) ·
[whole page, PC light](../pictures/swiss-bold-pc-full-light.jpg).
Real products (owner's PC only): `private/swiss-bold-*.jpg`, sources in `private/README.md`.
