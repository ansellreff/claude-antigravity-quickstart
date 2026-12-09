# Neo-brutalism

> Thick dark outlines, hard offset shadows and loud flat colours, on purpose. · Slug `neo-brutalism` · Look file
> [`demo/styles/neo-brutalism.css`](../demo/styles/neo-brutalism.css) · Database 1.0

## 1. Names
Neo-brutalism, neubrutalism, neobrutalism; different from the older, rawer "web brutalism" of the mid-2010s.

## 2. Years
- **Appeared:** 2021.
- **Peak:** 2022–2023.
- **Status 2026:** still common for creative and indie products.

## 3. Origin
- **The older trend:** raw "web brutalism" of the mid-2010s.
- **The turning point:** the polished, commercial second wave took off with **Gumroad's redesign**, launched for its
  Black Friday 2021 rebrand and widely cited as the moment the style broke through. Figma's marketing helped spread
  it.
- **Who coined the name:** unclear. Designers including Michał Malewicz popularised the term.

## 4. How to recognise it
1. **Thick dark outlines** (2–3 px) around cards, buttons and inputs.
2. **Hard offset shadows**: a solid dark copy of the shape shifted down and right, with no blur.
3. **Loud, flat colours**: yellow, pink, mint, lilac, orange blocks; no gradients.
4. Big, bold, often geometric or grotesque type.
5. Square or slightly rounded corners.
6. Playful press effect: a button "sinks" onto its shadow when pressed.

## 5. How the main parts look
- **Cards:** a flat colour fill, thick outline, hard shadow, 0–8 px corners.
- **Buttons:** a bright fill, dark text, outline and hard shadow; pressed = moves onto its shadow (off with "reduce
  motion").
- **Tabs:** outlined blocks; the selected one is filled in a bright colour.
- **Forms:** white-ish inputs with a thick outline; the focus ring is in a different colour from the outline, with
  space between.
- **Tables:** outlined grid with bold headers on a coloured band.
- **Charts:** flat bright series colours with dark outlines.
- **Empty screens:** a big bold sentence and a bright button.
- **Messages:** outlined coloured blocks with an icon.

## 6. Colour direction
- **Light:** an off-white or cream page; near-black outlines and text (around `#1a1a1a`, never pure black); bright fills
  carry **dark** text.
- **Dark:** a near-black page; light outlines and text; fills slightly deeper so that light text or dark text still
  passes contrast.

The look file is the source.

## 7. Known bugs
| # | Known bug | Where it was seen | Fix | Check |
|---|---|---|---|---|
| NB1 | **Unreadable text on loud colours** (white text on yellow, pink or mint) | Many neo-brutalist landing pages | Dark text on bright fills; check every fill and text pair | auto: contrast of `--on-accent` on the accent fills; text on every surface |
| NB2 | **Sideways scrolling and overlap on phones**: the hard shadow sticks out past the screen edge or covers the neighbour | Neo-brutalist sites on small screens | Leave space equal to the shadow offset (margin or padding); no fixed widths | auto: no sideways scrolling at 375 px |
| NB3 | **Pure black outlines and text**: harsh, tiring, and against the guideline | Most neo-brutalist kits use `#000` | Near-black (around `#1a1a1a`) and off-white | auto: text and background are not `#000000` / `#ffffff` |
| NB4 | **Jumpy press effect**: the moving button shifts the layout or keeps moving with "reduce motion" on | Press animations with `top` / `margin` instead of `transform` | Move only with `transform`; no movement with "reduce motion" | auto: no running animation with reduced motion; review |
| NB5 | **Focus ring lost among the thick outlines** | Keyboard use on outline-heavy designs | The focus ring is a different colour from the outline, with an offset | review: keyboard focus visible on every control |

## 8. Speed cost
**Low.** Flat colours and solid shadows are cheap to draw.

## 9. Suits / doesn't suit
- **Suits:** creative tools, indie products, landing pages, playful apps, portfolios.
- **Doesn't suit:** serious finance or health tools for older users; long reading; dense tables.

## 10. References
- Nielsen Norman Group: [Neobrutalism: definition and best practices](https://www.nngroup.com/articles/neobrutalism/)
- Gumroad: [Behind Gumroad's new design system](https://gumroad.com/blog/behind-gumroads-new-design-system)
- UX Collective: [Neo-brutalism: breaking rules loudly](https://uxdesign.cc/neo-brutalism-breaking-rules-loudly-28a8d815fb5d)

## 11. Pictures
Our demo page: [PC light](../pictures/neo-brutalism-pc-light.jpg) · [PC dark](../pictures/neo-brutalism-pc-dark.jpg) ·
[phone light](../pictures/neo-brutalism-phone-light.jpg) · [phone dark](../pictures/neo-brutalism-phone-dark.jpg) ·
[whole page, PC light](../pictures/neo-brutalism-pc-full-light.jpg).
Real products (owner's PC only): `private/neo-brutalism-*.jpg`, sources in `private/README.md`.
