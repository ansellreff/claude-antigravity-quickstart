# Soft minimal

> Airy, light and rounded, with one gentle accent, calm but never bland. · Slug `soft-minimal` · Look file
> [`demo/styles/soft-minimal.css`](../demo/styles/soft-minimal.css) · Database 1.2

## 1. Names
Soft minimal, soft UI (not to be confused with neumorphism), calm UI, modern minimal.

## 2. Years
- **Strong:** throughout 2020–2026.
- **Status 2026:** the most common look of everyday consumer apps.

## 3. Origin
- **Where it comes from:** "flat design" (around 2013), which removed realistic textures. Through the 2010s, designers
  added back **soft shadows, round corners and gentle colour** so screens didn't feel cold.
- **No single creator:** no one person or company started it; banking, health and productivity apps made it the norm.
- **Warning:** done carelessly it becomes exactly the flat, bland look the owner dislikes, so this entry's rules ask
  for deliberate accents, depth and icons.

## 4. How to recognise it
1. A light, airy page with **lots of space**.
2. White-ish cards with **soft, wide shadows** and 16–20 px corners.
3. **One gentle accent** (for example a calm green, blue or coral) used on purpose: primary buttons, highlights,
   charts.
4. Friendly, rounded sans-serif type; clear size steps.
5. Simple line icons in every tab, button and empty screen.
6. Small touches of colour: tinted chips, a coloured header band, illustrations.

## 5. How the main parts look
- **Cards:** near-white with a soft shadow, 20 px corners; a coloured top strip or icon for the important ones.
- **Buttons:** primary filled with the accent; secondary with a visible border; never "ghost only".
- **Tabs:** pills; the selected one filled with a soft accent tint.
- **Forms:** soft grey inputs with a visible border; the accent focus ring.
- **Tables:** airy rows, light dividers, tinted header.
- **Charts:** the accent plus two calm companions.
- **Empty screens:** a friendly icon, one sentence, one primary button.
- **Messages:** soft tinted toasts with an icon.

## 6. Colour direction
- **Light:** a warm off-white page, near-white cards, dark slate text, one gentle accent with a darker shade for text
  on light backgrounds.
- **Dark:** a deep slate page, slightly lighter cards, near-white text, the accent lightened.

The look file is the source.

## 7. Known bugs
| # | Known bug | Where it was seen | Fix | Check |
|---|---|---|---|---|
| SM1 | **Too-light greys**: muted text and placeholders that are hard to read | Minimal apps everywhere | Muted text ≥ 4.5 : 1; placeholders never used as labels | auto: muted text contrast |
| SM2 | **Buttons you can't recognise** ("ghost" buttons with no border or fill) | Minimal designs that strip every edge | Primary filled; secondary with an edge ≥ 3 : 1 | auto: input and button border contrast ≥ 3 : 1 |
| SM3 | **Flat and bland**: so little colour and depth that nothing stands out (the owner's problem) | Generic templates and AI-made pages | One accent used on purpose; soft depth on cards; icons in tabs and empty screens; one hero element per page | review: every page has a clear hero element, icons and accent use |
| SM4 | **Hover-only hints** that touch screens never show | Minimal tables and cards | Nothing important only on hover; actions always visible on phones | review |

## 8. Speed cost
**Low.**

## 9. Suits / doesn't suit
- **Suits:** everyday tools, finance, health, habit and household apps, forms for everyone.
- **Doesn't suit:** products that must look bold, loud or very technical.

## 10. References
- Nielsen Norman Group: [Flat design: its origins, its problems](https://www.nngroup.com/articles/flat-design/)
- Nielsen Norman Group: [Flat UI elements attract less attention](https://www.nngroup.com/articles/flat-ui-less-attention-cause-uncertainty/)
- W3C WCAG 2.2: [1.4.3 Contrast (minimum)](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html)

## 11. Real products and variants
Studied on 9 Dec 2026 (database 1.2): working commercial products in this style. Their pictures are on the owner's PC only (`private/`, never uploaded: other companies' work); variants copy the design language only, never logos, product pictures, texts or paid fonts.

**Products:** [Monzo](https://monzo.com/) · [Things](https://culturedcode.com/things/) · [Oura](https://ouraring.com/) · [Headspace](https://www.headspace.com/) · [Notion](https://www.notion.com/product).

**What they share:** Off-white or cream, very round corners, one calm accent, much space; Oura uses a thin serif headline.

**Our main look (since database 1.1):** corners of 20 px or more, more space inside cards, a large headline, a warm off-white page in light mode. The exact values are in the look file.

**Variants:** a project that chooses this style also chooses one variant and writes it in its `docs/DESIGN.md`. A variant's look file goes on top of the style's look file and changes only what differs.

| Variant | Seen in | Look | Layout | Look file | Try it |
|---|---|---|---|---|---|
| **Calm app** | Things, Notion | cool grey-white page, blue accent, the hero centred with the drawing above the text. | floating pill menu, even tiles, large headline | [`soft-minimal--calm-app.css`](../demo/styles/soft-minimal--calm-app.css) | [home](../demo/home.html?style=soft-minimal&variant=calm-app&theme=light) · [dashboard](../demo/index.html?style=soft-minimal&variant=calm-app&theme=dark) |
| **Warm wellness** | Oura, Headspace | cream page, thin serif headline, soft round shapes, a warm accent. | menu bar along the top, even tiles, large headline | [`soft-minimal--warm-wellness.css`](../demo/styles/soft-minimal--warm-wellness.css) | [home](../demo/home.html?style=soft-minimal&variant=warm-wellness&theme=light) · [dashboard](../demo/index.html?style=soft-minimal&variant=warm-wellness&theme=dark) |

## 12. Pictures
Our demo, main look: home page [PC light](../pictures/soft-minimal-home-pc-light.jpg) · [PC dark](../pictures/soft-minimal-home-pc-dark.jpg) · [phone light](../pictures/soft-minimal-home-phone-light.jpg) · [phone dark](../pictures/soft-minimal-home-phone-dark.jpg); dashboard [PC light](../pictures/soft-minimal-pc-light.jpg) · [PC dark](../pictures/soft-minimal-pc-dark.jpg) · [phone light](../pictures/soft-minimal-phone-light.jpg) · [phone dark](../pictures/soft-minimal-phone-dark.jpg) · [whole page](../pictures/soft-minimal-pc-full-light.jpg).
- Calm app: home page [PC light](../pictures/soft-minimal--calm-app-home-pc-light.jpg) · [PC dark](../pictures/soft-minimal--calm-app-home-pc-dark.jpg) · [phone light](../pictures/soft-minimal--calm-app-home-phone-light.jpg) · [phone dark](../pictures/soft-minimal--calm-app-home-phone-dark.jpg); dashboard [PC light](../pictures/soft-minimal--calm-app-pc-light.jpg) · [PC dark](../pictures/soft-minimal--calm-app-pc-dark.jpg) · [phone light](../pictures/soft-minimal--calm-app-phone-light.jpg) · [phone dark](../pictures/soft-minimal--calm-app-phone-dark.jpg) · [whole page](../pictures/soft-minimal--calm-app-pc-full-light.jpg).
- Warm wellness: home page [PC light](../pictures/soft-minimal--warm-wellness-home-pc-light.jpg) · [PC dark](../pictures/soft-minimal--warm-wellness-home-pc-dark.jpg) · [phone light](../pictures/soft-minimal--warm-wellness-home-phone-light.jpg) · [phone dark](../pictures/soft-minimal--warm-wellness-home-phone-dark.jpg); dashboard [PC light](../pictures/soft-minimal--warm-wellness-pc-light.jpg) · [PC dark](../pictures/soft-minimal--warm-wellness-pc-dark.jpg) · [phone light](../pictures/soft-minimal--warm-wellness-phone-light.jpg) · [phone dark](../pictures/soft-minimal--warm-wellness-phone-dark.jpg) · [whole page](../pictures/soft-minimal--warm-wellness-pc-full-light.jpg).

Real products (owner's PC only): `private/soft-minimal-*.jpg` and the overview sheet `private/soft-minimal-sheet.jpg`, sources and results in `private/README.md`.
