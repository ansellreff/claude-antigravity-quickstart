# Neo-brutalism

> Thick dark outlines, hard offset shadows and loud flat colours, on purpose. · Slug `neo-brutalism` · Look file
> [`demo/styles/neo-brutalism.css`](../demo/styles/neo-brutalism.css) · Database 1.2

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

## 11. Real products and variants
Studied on 9 Dec 2026 (database 1.2): working commercial products in this style. Their pictures are on the owner's PC only (`private/`, never uploaded: other companies' work); variants copy the design language only, never logos, product pictures, texts or paid fonts.

**Products:** [Gumroad](https://gumroad.com/) · [Figma](https://www.figma.com/) · [Linktree](https://linktr.ee/) · [HEY](https://www.hey.com/) · [Cash App](https://cash.app/).

**What they share:** Big flat fields of bright colour, very heavy and very large type, black solid or pill buttons. Thick black outlines and hard shadows appear mainly at Gumroad.

**Our main look (since database 1.1):** the outlines and hard shadows stay; a giant headline; the balance card and the home hero are a bright colour field with dark text. The exact values are in the look file.

**Variants:** a project that chooses this style also chooses one variant and writes it in its `docs/DESIGN.md`. A variant's look file goes on top of the style's look file and changes only what differs.

| Variant | Seen in | Look | Layout | Look file | Try it |
|---|---|---|---|---|---|
| **Outlined (main look)** | Gumroad | the main look: thick outlines and hard shadows on bright cards. | menu bar along the top, even tiles, giant headline (the style's own) | [`neo-brutalism.css`](../demo/styles/neo-brutalism.css) | [home](../demo/home.html?style=neo-brutalism&variant=outlined&theme=light) · [dashboard](../demo/index.html?style=neo-brutalism&variant=outlined&theme=dark) |
| **Colour block** | Linktree, Cash App | no outlines and no hard shadows; whole cards in different bright flat colours with dark text; black pill buttons. | menu bar along the top, even tiles, giant headline | [`neo-brutalism--colour-block.css`](../demo/styles/neo-brutalism--colour-block.css) | [home](../demo/home.html?style=neo-brutalism&variant=colour-block&theme=light) · [dashboard](../demo/index.html?style=neo-brutalism&variant=colour-block&theme=dark) |
| **Playful** | HEY | bright yellow page in light mode, thinner 2 px outlines, a wavy underline under the headline's accent word, badges turned slightly. | menu bar along the top, even tiles, giant headline | [`neo-brutalism--playful.css`](../demo/styles/neo-brutalism--playful.css) | [home](../demo/home.html?style=neo-brutalism&variant=playful&theme=light) · [dashboard](../demo/index.html?style=neo-brutalism&variant=playful&theme=dark) |

## 12. Pictures
Our demo, main look: home page [PC light](../pictures/neo-brutalism-home-pc-light.jpg) · [PC dark](../pictures/neo-brutalism-home-pc-dark.jpg) · [phone light](../pictures/neo-brutalism-home-phone-light.jpg) · [phone dark](../pictures/neo-brutalism-home-phone-dark.jpg); dashboard [PC light](../pictures/neo-brutalism-pc-light.jpg) · [PC dark](../pictures/neo-brutalism-pc-dark.jpg) · [phone light](../pictures/neo-brutalism-phone-light.jpg) · [phone dark](../pictures/neo-brutalism-phone-dark.jpg) · [whole page](../pictures/neo-brutalism-pc-full-light.jpg).
- Colour block: home page [PC light](../pictures/neo-brutalism--colour-block-home-pc-light.jpg) · [PC dark](../pictures/neo-brutalism--colour-block-home-pc-dark.jpg) · [phone light](../pictures/neo-brutalism--colour-block-home-phone-light.jpg) · [phone dark](../pictures/neo-brutalism--colour-block-home-phone-dark.jpg); dashboard [PC light](../pictures/neo-brutalism--colour-block-pc-light.jpg) · [PC dark](../pictures/neo-brutalism--colour-block-pc-dark.jpg) · [phone light](../pictures/neo-brutalism--colour-block-phone-light.jpg) · [phone dark](../pictures/neo-brutalism--colour-block-phone-dark.jpg) · [whole page](../pictures/neo-brutalism--colour-block-pc-full-light.jpg).
- Playful: home page [PC light](../pictures/neo-brutalism--playful-home-pc-light.jpg) · [PC dark](../pictures/neo-brutalism--playful-home-pc-dark.jpg) · [phone light](../pictures/neo-brutalism--playful-home-phone-light.jpg) · [phone dark](../pictures/neo-brutalism--playful-home-phone-dark.jpg); dashboard [PC light](../pictures/neo-brutalism--playful-pc-light.jpg) · [PC dark](../pictures/neo-brutalism--playful-pc-dark.jpg) · [phone light](../pictures/neo-brutalism--playful-phone-light.jpg) · [phone dark](../pictures/neo-brutalism--playful-phone-dark.jpg) · [whole page](../pictures/neo-brutalism--playful-pc-full-light.jpg).

Real products (owner's PC only): `private/neo-brutalism-*.jpg` and the overview sheet `private/neo-brutalism-sheet.jpg`, sources and results in `private/README.md`.
