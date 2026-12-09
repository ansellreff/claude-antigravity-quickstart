# Aurora gradients

> Vivid, flowing colour fields like the northern lights, often with fine grain. · Slug `aurora-gradient` · Look file
> [`demo/styles/aurora-gradient.css`](../demo/styles/aurora-gradient.css) · Database 1.2

## 1. Names
Aurora UI, aurora gradients, mesh gradients, grainy gradients.

## 2. Years
- **Appeared:** around 2020–2021 ("Aurora UI" was named as a trend for 2021).
- **Peak:** 2022–2024, including many AI products.
- **Status 2026:** common for hero areas and sign-up screens.

## 3. Origin
- **No single creator:** it is a descriptive label, not a movement with one author.
- **Early example:** Stripe's flowing gradient website is the most cited early, mainstream example (an early adopter,
  not the inventor).
- **What helped it spread:** mesh-gradient tools in design apps made it easy.
- **Grain:** fine grain was added to avoid colour banding and give a soft, printed feel.

## 4. How to recognise it
1. **Large, soft, blended colour fields** (two to four vivid colours flowing into each other).
2. Often a **fine grain / noise** layer on top.
3. Content on calm surfaces or in large bold type over the colour.
4. Glow and depth without hard shapes; sometimes combined with [glass](glass.md) panels.
5. Clean, simple type so the colour can speak.

## 5. How the main parts look
- **Background:** an aurora field behind the top of the page (hero), calmer further down.
- **Cards:** solid or nearly solid surfaces over the colour (text never sits straight on the gradient).
- **Buttons:** primary in a deep colour taken from the aurora, light text; secondary outlined.
- **Tabs:** pills on a calm surface.
- **Forms:** on a solid card.
- **Tables:** on a solid card.
- **Charts:** colours from the aurora palette.
- **Empty screens:** a small aurora blob behind an icon.
- **Messages:** solid toasts.

## 6. Colour direction
- **Light:** a pale base with aurora fields of violet, pink, orange and teal at the top; solid near-white cards; dark
  text.
- **Dark:** a deep navy-black base with glowing violet, blue and green fields; solid dark cards; light text.

The look file is the source.

## 7. Known bugs
| # | Known bug | Where it was seen | Fix | Check |
|---|---|---|---|---|
| A1 | **Text unreadable over the gradient**: fine on one colour, failing on another part of the field | Hero sections with text straight on the aurora | Text only on surfaces (or a solid scrim); check contrast against **every** colour in the field | auto: contrast over every `--backdrop-n` |
| A2 | **Colour banding**: visible stripes in smooth gradients | Gradients on 8-bit screens | A fine grain layer (tiny SVG or CSS noise, no big image) | review: no visible bands in the pictures |
| A3 | **Moving blobs**: slow on weak PCs, drain battery, can cause motion sickness | Animated aurora hero sections | Still by default; no animation with "reduce motion" | auto: no running animation with reduced motion |
| A4 | **Huge blur filters slow drawing** (`filter: blur(100px)` on big shapes) | Aurora made from blurred shapes | Use radial gradients instead of blurred shapes | auto: no background element uses `filter: blur` |
| A5 | **The colour disappears in Windows High Contrast**, leaving buttons without edges | Gradient-only buttons | Forced-colours borders on buttons, cards and inputs | auto: visible borders in forced colours |

## 8. Speed cost
**Low** with gradients; **high** with animated blurred shapes (avoid).

## 9. Suits / doesn't suit
- **Suits:** landing pages, AI tools, sign-up and welcome screens, creative products.
- **Doesn't suit:** dense work tools; pages read for a long time; serious finance or health tools (unless very subtle).

## 10. References
- UX Collective: [Aurora UI: a new visual trend for 2021](https://uxdesign.cc/aurora-ui-new-visual-trend-for-2021-c763a7daa7e2)
- Learn UI Design: [Mesh gradients](https://learnui.design/blog/mesh-gradients.html)
- MDN: [radial-gradient()](https://developer.mozilla.org/en-US/docs/Web/CSS/gradient/radial-gradient)

## 11. Real products and variants
Studied on 9 Dec 2026 (database 1.2): working commercial products in this style. Their pictures are on the owner's PC only (`private/`, never uploaded: other companies' work); variants copy the design language only, never logos, product pictures, texts or paid fonts.

**Products:** [Stripe](https://stripe.com/) · [Superhuman](https://superhuman.com/) · [Framer AI](https://www.framer.com/ai) · [Apple Intelligence](https://www.apple.com/apple-intelligence/) · [mymind](https://mymind.com/) · [Webflow](https://webflow.com/) (spare).

**What they share:** The gradient lives in one place (a ribbon in a corner, a glowing ring, a sky); the rest is plain white or black. Headlines are large; mymind uses a big serif.

**Our main look (since database 1.1):** a plain page and plain cards; the gradient only behind the dashboard's balance card and the home hero. The exact values are in the look file.

**Variants:** a project that chooses this style also chooses one variant and writes it in its `docs/DESIGN.md`. A variant's look file goes on top of the style's look file and changes only what differs.

| Variant | Seen in | Look | Layout | Look file | Try it |
|---|---|---|---|---|---|
| **Glow ring (main look)** | mymind, Apple Intelligence | the main look: plain page, the gradient as coloured light around the hero. | menu bar along the top, even tiles, large headline (the style's own) | [`aurora-gradient.css`](../demo/styles/aurora-gradient.css) | [home](../demo/home.html?style=aurora-gradient&variant=glow-ring&theme=light) · [dashboard](../demo/index.html?style=aurora-gradient&variant=glow-ring&theme=dark) |
| **Ribbon** | Stripe | white page; one wide diagonal ribbon of colour towards the top right; the hero card without a frame. | menu bar along the top, even tiles, large headline | [`aurora-gradient--ribbon.css`](../demo/styles/aurora-gradient--ribbon.css) | [home](../demo/home.html?style=aurora-gradient&variant=ribbon&theme=light) · [dashboard](../demo/index.html?style=aurora-gradient&variant=ribbon&theme=dark) |
| **Dusk** | Superhuman | a dark blue-violet sky gradient behind the top section in both themes, light text on it; the rest plain. | menu bar along the top, even tiles, large headline | [`aurora-gradient--dusk.css`](../demo/styles/aurora-gradient--dusk.css) | [home](../demo/home.html?style=aurora-gradient&variant=dusk&theme=light) · [dashboard](../demo/index.html?style=aurora-gradient&variant=dusk&theme=dark) |

## 12. Pictures
Our demo, main look: home page [PC light](../pictures/aurora-gradient-home-pc-light.jpg) · [PC dark](../pictures/aurora-gradient-home-pc-dark.jpg) · [phone light](../pictures/aurora-gradient-home-phone-light.jpg) · [phone dark](../pictures/aurora-gradient-home-phone-dark.jpg); dashboard [PC light](../pictures/aurora-gradient-pc-light.jpg) · [PC dark](../pictures/aurora-gradient-pc-dark.jpg) · [phone light](../pictures/aurora-gradient-phone-light.jpg) · [phone dark](../pictures/aurora-gradient-phone-dark.jpg) · [whole page](../pictures/aurora-gradient-pc-full-light.jpg).
- Ribbon: home page [PC light](../pictures/aurora-gradient--ribbon-home-pc-light.jpg) · [PC dark](../pictures/aurora-gradient--ribbon-home-pc-dark.jpg) · [phone light](../pictures/aurora-gradient--ribbon-home-phone-light.jpg) · [phone dark](../pictures/aurora-gradient--ribbon-home-phone-dark.jpg); dashboard [PC light](../pictures/aurora-gradient--ribbon-pc-light.jpg) · [PC dark](../pictures/aurora-gradient--ribbon-pc-dark.jpg) · [phone light](../pictures/aurora-gradient--ribbon-phone-light.jpg) · [phone dark](../pictures/aurora-gradient--ribbon-phone-dark.jpg) · [whole page](../pictures/aurora-gradient--ribbon-pc-full-light.jpg).
- Dusk: home page [PC light](../pictures/aurora-gradient--dusk-home-pc-light.jpg) · [PC dark](../pictures/aurora-gradient--dusk-home-pc-dark.jpg) · [phone light](../pictures/aurora-gradient--dusk-home-phone-light.jpg) · [phone dark](../pictures/aurora-gradient--dusk-home-phone-dark.jpg); dashboard [PC light](../pictures/aurora-gradient--dusk-pc-light.jpg) · [PC dark](../pictures/aurora-gradient--dusk-pc-dark.jpg) · [phone light](../pictures/aurora-gradient--dusk-phone-light.jpg) · [phone dark](../pictures/aurora-gradient--dusk-phone-dark.jpg) · [whole page](../pictures/aurora-gradient--dusk-pc-full-light.jpg).

Real products (owner's PC only): `private/aurora-gradient-*.jpg` and the overview sheet `private/aurora-gradient-sheet.jpg`, sources and results in `private/README.md`.
