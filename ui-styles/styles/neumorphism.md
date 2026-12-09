# Neumorphism (Soft UI)

> Soft shapes pushed out of, or pressed into, one single-coloured surface. · Slug `neumorphism` · Look file
> [`demo/styles/neumorphism.css`](../demo/styles/neumorphism.css) · Database 1.2

## 1. Names
Neumorphism, neuomorphism, Soft UI, "new skeuomorphism".

## 2. Years
- **Appeared:** late 2019 on Dribbble.
- **Peak:** 2020.
- **Faded:** 2021, mostly because of its readability problems.
- **Status 2026:** a niche style, and the base of the later "tactile" revival ([tactile](tactile.md)).

## 3. Origin
- **The design that started it:** a banking-app concept that Alexander Plyuto shared on Dribbble in 2019. He called
  it "skeuomorphism which kept evolving".
- **Who coined the name is disputed:** Wikipedia credits Jason Kelly (2019); other sources say it came from the
  comments on Michał Malewicz's article.
- **Who made it known:** Malewicz popularised the style and its spelling, and also wrote about its accessibility
  problems.

## 4. How to recognise it
1. Background, cards and buttons all share **one colour**.
2. Shapes are made only by **two soft shadows**: light from the top left, dark to the bottom right.
3. "Raised" elements seem to come out of the surface; "pressed" ones are pushed in (inner shadows).
4. Very soft, rounded corners; no hard lines.
5. Low-saturation colours (light grey-blue, beige, dark slate); one small accent for state.
6. Calm, quiet, physical look, like moulded plastic.

## 5. How the main parts look
- **Cards:** raised from the page by the double shadow, 20–24 px corners.
- **Buttons:** raised; **pressed state = inset shadow plus a colour change** (never the shadow alone).
- **Tabs:** a sunken track with the selected tab raised and in the accent colour.
- **Forms:** inputs pressed in (inner shadow), with a visible edge.
- **Tables:** on one raised card, simple dividers.
- **Charts:** in the accent and a few muted tones, inside pressed-in wells.
- **Empty screens:** an icon in a raised circle.
- **Messages:** raised cards with a coloured icon and text.

## 6. Colour direction
- **Light:** a soft grey-blue base (around `#e6ebf2`); the highlight shadow is near-white (not pure white) and the dark
  shadow a deeper blue-grey. A single accent (for example a deep blue) for selected and primary states.
- **Dark:** slate base; a slightly lighter highlight and a near-black shadow, tuned separately.

The look file is the source.

## 7. Known bugs
| # | Known bug | Where it was seen | Fix | Check |
|---|---|---|---|---|
| N1 | **Controls and text blend into the background**: everything is the same colour, and only faint shadows mark edges | The 2019–2020 Dribbble concepts; criticised widely, including by Malewicz himself | Text ≥ 4.5 : 1; the edge of every input and button ≥ 3 : 1 against the page (WCAG 1.4.11), using a visible border or a stronger shadow | auto: text contrast; input and button border contrast ≥ 3 : 1 |
| N2 | **You can't tell what is clickable, or whether a button is on or off**: raised and pressed look almost the same | Neumorphic switches and toggle buttons in many concepts | The pressed or selected state also changes colour (accent fill or text) and keeps `aria-pressed` / `aria-selected` | auto: the selected tab has a different background colour from the others |
| N3 | **Dark mode loses all shapes**: the soft shadows disappear on dark backgrounds | Dark variants of neumorphic UI kits | Separate dark-theme shadows (lighter highlight, deeper shadow) plus a 1 px edge | review: dark screenshots show every card and button |
| N4 | **Nothing is visible in Windows High Contrast**: shadows are dropped, so the page goes flat and blank | Any shadow-only design under forced colours | `@media (forced-colors: active)`: 1 px borders in system colours on every card, button and input | auto: visible borders in forced colours |
| N5 | **Disabled and enabled look the same** | Neumorphic forms | Disabled = lower contrast fill, no shadow, a "not allowed" pointer, and the label says why if needed | review |

## 8. Speed cost
**Low to medium.** Two shadows on every surface. Keep shadows on cards and controls, not on every row.

## 9. Suits / doesn't suit
- **Suits:** small control panels, calculators, smart-home or music controls, a few big buttons.
- **Doesn't suit:** forms with many fields, data tables, anything that needs strong hierarchy or must be read fast.

## 10. References
- Wikipedia: [Neumorphism](https://en.wikipedia.org/wiki/Neumorphism)
- Built In: [Neumorphism shows accessibility is still a UI afterthought](https://builtin.com/design-ux/neumorphism-accessibility)
- W3C WCAG 2.2: [1.4.11 Non-text contrast](https://www.w3.org/WAI/WCAG22/Understanding/non-text-contrast.html)

## 11. Real products and variants
Studied on 9 Dec 2026 (database 1.2): working commercial products in this style. Their pictures are on the owner's PC only (`private/`, never uploaded: other companies' work); variants copy the design language only, never logos, product pictures, texts or paid fonts.

**Products:** [Teenage Engineering (embossed tiles)](https://teenage.engineering/) (shows it only in part).

**What they share:** No real product uses it for a whole page. Teenage Engineering uses pressed-in tiles as decoration only.

**Our main look (since database 1.1):** **accent only** (owner's choice): a flat page and flat cards; the soft raised or pressed-in look only on buttons, inputs, switches, menu items and small icons. The exact values are in the look file.

**Variants:** none. The style is used as an accent only, so it has no separate looks.

## 12. Pictures
Our demo, main look: home page [PC light](../pictures/neumorphism-home-pc-light.jpg) · [PC dark](../pictures/neumorphism-home-pc-dark.jpg) · [phone light](../pictures/neumorphism-home-phone-light.jpg) · [phone dark](../pictures/neumorphism-home-phone-dark.jpg); dashboard [PC light](../pictures/neumorphism-pc-light.jpg) · [PC dark](../pictures/neumorphism-pc-dark.jpg) · [phone light](../pictures/neumorphism-phone-light.jpg) · [phone dark](../pictures/neumorphism-phone-dark.jpg) · [whole page](../pictures/neumorphism-pc-full-light.jpg).

Real products (owner's PC only): `private/neumorphism-*.jpg` and the overview sheet `private/neumorphism-sheet.jpg`, sources and results in `private/README.md`.
