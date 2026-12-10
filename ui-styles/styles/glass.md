# Glass (Glassmorphism → Liquid Glass)

> Frosted see-through panels floating over a soft, colourful light. · Slug `glass` · Look file
> [`demo/styles/glass.css`](../demo/styles/glass.css) · Database 1.2 · First proof: the Asset Tracker feature test
> (8 Dec 2026)

## 1. Names
Glassmorphism, frosted glass, glass UI; Apple's **Liquid Glass** (2025); related to Microsoft's Acrylic and Mica
materials (see [fluent-2](fluent-2.md)).

## 2. Years
- **Appeared:** 2020 (named in November 2020).
- **Peak:** 2021.
- **Second wave:** June 2025, when Apple made Liquid Glass the look of all its systems.
- **Status 2026:** mainstream.

## 3. Origin
- **Older roots:** see-through blurred layers go back to Windows Vista's "Aero" (2007) and iOS 7 (2013).
- **The name:** designer Michał Malewicz named the web trend "glassmorphism" in 2020, after Apple's macOS Big Sur
  brought translucency back.
- **Liquid Glass:** on 9 June 2025 Apple introduced it across iOS 26, iPadOS 26, macOS Tahoe 26, watchOS 26 and
  tvOS 26, as "a new translucent material that behaves like glass in the real world".

## 4. How to recognise it
1. Panels look like frosted glass: the background shows through, blurred.
2. A colourful, softly lit background (big blurred colour spots) behind everything.
3. Thin light edges and a soft shine along the top of each panel.
4. Rounded, pill-shaped buttons, tabs and chips.
5. Depth from layers and soft shadows, not from lines.
6. One accent family (for example indigo–violet); colour mostly comes from the background.
7. A big, clear headline number or title on the main panel.

## 5. How the main parts look
- **Cards and panels:** glass fill (about 60 % opaque), blur, 1 px light edge, top shine, soft shadow, 20 px corners.
- **Buttons:** primary = accent gradient with a soft coloured glow; secondary = glass pill with an edge; danger =
  solid danger colour.
- **Tabs:** glass pill row; on a phone a floating glass tab bar at the bottom, with an icon above each name.
- **Forms:** inputs with a lighter glass fill, 14 px corners, a clear focus ring in the accent.
- **Tables:** rows inside one glass card (rows themselves not blurred), thin dividers.
- **Charts:** vivid series colours on the glass; a soft area fade under lines.
- **Empty screens:** a line icon in a glass circle, one sentence, one primary button.
- **Messages:** glass toasts with a coloured left edge or icon.
- **Dialogs:** more solid (about 85 %), in the browser's top layer.

## 6. Colour direction
- **Light:** pale blue-grey base; spots of indigo, violet, teal and peach.
- **Dark:** deep navy base; spots of indigo, violet, teal and amber.
- **Panel fill:** near-white or near-navy at about 0.62.

The pilot's exact values (Asset Tracker `docs/DESIGN.md`) are the starting point; the look file is the source.

## 7. Known bugs
| # | Known bug | Where it was seen | Fix | Check |
|---|---|---|---|---|
| G1 | **Text unreadable on glass** when bright or busy content is behind it | Apple's first Liquid Glass betas (summer 2025): many complaints; Apple made the glass more frosted and later added a more solid "Tinted" choice (iOS 26.1); early Dribbble glass concepts | Fill ≥ 0.62 (bars over moving content 0.85); measure contrast over the brightest background **and** over the busiest content that can scroll under a fixed bar; offer a solid choice | auto: contrast over every `--backdrop-n` |
| G2 | **No blur in some browsers**: panels turn see-through and text unreadable | Firefox only switched `backdrop-filter` on by default in version 103 (2022); Safari needs the `-webkit-` name | Write both names; `@supports not (backdrop-filter: blur(1px))` → solid panels | auto: the solid fallback rule exists; review |
| G3 | **Slow, jumpy pages and battery drain**: the blur is recalculated whenever something behind it moves, and every blurred layer costs extra | Early glass websites; Apple limits live blur layers for this reason | Blur only top-level surfaces (never rows inside a card); nothing moving behind glass by default; smaller blur on phones | auto: at most 12 blurred elements on the demo page; no running animation |
| G4 | **Fixed parts jump or lose their blur**: an element with `backdrop-filter`, `filter` or `transform` becomes the frame for fixed children; glass inside glass shows no page blur | Long-known browser behaviour ("backdrop root"); frequent bug reports | Never glass inside glass; dialogs as `<dialog>`; fixed bars and messages as direct children of `<body>`, with no transform on their parents | auto: fixed parts are children of `<body>` or in the top layer |
| G5 | **Glass and gradient buttons vanish in Windows High Contrast**: fills dropped, edges gone, buttons look like plain text | Many glass and gradient designs on Windows | `@media (forced-colors: active)`: no blur, system colours, 1 px border on every panel, button and input, focus ring in `Highlight` | auto: visible borders in forced colours |

## 8. Speed cost
**Medium to high.** Every blurred layer is redrawn when what is behind it changes. Keep it to the main surfaces,
blur 20 px on PC and 14 px on phones, and don't animate the background.

## 9. Suits / doesn't suit
- **Suits:** dashboards, personal tools, media and photo apps, anything with a strong hero number or picture.
- **Doesn't suit:** dense data tables used all day; very weak PCs; pages printed or read for a long time.

## 10. References
- Apple Newsroom, 9 Jun 2025: [Apple introduces a delightful and elegant new software design](https://www.apple.com/newsroom/2025/06/apple-introduces-a-delightful-and-elegant-new-software-design/)
- Nielsen Norman Group: [Glassmorphism](https://www.nngroup.com/articles/glassmorphism/)
- Figma resource library: [Glassmorphism](https://www.figma.com/resource-library/glassmorphism/)
- MDN: [backdrop-filter](https://developer.mozilla.org/en-US/docs/Web/CSS/backdrop-filter) · Can I use: [CSS backdrop-filter](https://caniuse.com/css-backdrop-filter)
- MDN: [forced-colors](https://developer.mozilla.org/en-US/docs/Web/CSS/@media/forced-colors) · [prefers-reduced-transparency](https://developer.mozilla.org/en-US/docs/Web/CSS/@media/prefers-reduced-transparency)
- Proof: Asset Tracker feature test, `docs/DESIGN.md` and `docs/design-pilot-glass.md` (8 Dec 2026)

## 11. Real products and variants
Studied on 9 Dec 2026 (database 1.2): working commercial products in this style. Their pictures are on the owner's PC only (`private/`, never uploaded: other companies' work); variants copy the design language only, never logos, product pictures, texts or paid fonts.

**Products:** [Apple iOS](https://www.apple.com/ios/) · [Apple macOS](https://www.apple.com/macos/) · [Apple Vision Pro](https://www.apple.com/apple-vision-pro/) · [Raycast](https://www.raycast.com/) · [Windows 11](https://www.microsoft.com/en-us/windows/windows-11) · [Apple watchOS](https://www.apple.com/watchos/) (spare).

**What they share:** Glass sits on top of something worth blurring: black pages, photos or strong colour. It is used for the controls (a pill-shaped menu bar, buttons), not for every box.

**Our main look (since database 1.1, glass cards since 1.3):** a stronger background (a deep gradient with bright soft shapes); glass on the top bar and the menu pill (at least 85 % solid); **see-through glass cards: about 62 % solid and blurred**, so the colours behind them show through while the text stays easy to read (contrast is checked over every background colour); buttons on the cards are not blurred (never glass inside glass). The exact values are in the look file.

**Lesson (10 Dec 2026):** database 1.1 made the cards 86 % solid and took their blur away to be safe. The text was readable, but the glass was gone: the cards looked like plain white or dark boxes. A test now fails when a glass card is more than 70 % solid or not blurred.

**Variants:** a project that chooses this style also chooses one variant and writes it in its `docs/DESIGN.md`. A variant's look file goes on top of the style's look file and changes only what differs.

| Variant | Seen in | Look | Layout | Look file | Try it |
|---|---|---|---|---|---|
| **Soft acrylic (main look)** | Windows 11 | the main look: soft colour background, frosted panels, glass controls. | floating pill menu, even tiles, large headline (the style's own) | [`glass.css`](../demo/styles/glass.css) | [home](../demo/home.html?style=glass&variant=soft-acrylic&theme=light) · [dashboard](../demo/index.html?style=glass&variant=soft-acrylic&theme=dark) |
| **Liquid** | Apple iOS, macOS, Apple Vision Pro | near-white or near-black page with soft colour shapes only behind the hero; glass on the menu pill and buttons with a thin bright rim; solid neutral cards, 28 px corners. | floating pill menu, even tiles, giant headline | [`glass--liquid.css`](../demo/styles/glass--liquid.css) | [home](../demo/home.html?style=glass&variant=liquid&theme=light) · [dashboard](../demo/index.html?style=glass&variant=liquid&theme=dark) |
| **Dark panel** | Raycast | near-black page (in light mode: pale with soft coral, orange and slate shapes) with one diagonal red-to-orange beam of light; see-through glass cards (about 62 % solid, blurred) with thin light edges. | menu bar along the top, even tiles, large headline | [`glass--dark-panel.css`](../demo/styles/glass--dark-panel.css) | [home](../demo/home.html?style=glass&variant=dark-panel&theme=light) · [dashboard](../demo/index.html?style=glass&variant=dark-panel&theme=dark) |

## 12. Pictures
Our demo, main look: home page [PC light](../pictures/glass-home-pc-light.jpg) · [PC dark](../pictures/glass-home-pc-dark.jpg) · [phone light](../pictures/glass-home-phone-light.jpg) · [phone dark](../pictures/glass-home-phone-dark.jpg); dashboard [PC light](../pictures/glass-pc-light.jpg) · [PC dark](../pictures/glass-pc-dark.jpg) · [phone light](../pictures/glass-phone-light.jpg) · [phone dark](../pictures/glass-phone-dark.jpg) · [whole page](../pictures/glass-pc-full-light.jpg).
- Liquid: home page [PC light](../pictures/glass--liquid-home-pc-light.jpg) · [PC dark](../pictures/glass--liquid-home-pc-dark.jpg) · [phone light](../pictures/glass--liquid-home-phone-light.jpg) · [phone dark](../pictures/glass--liquid-home-phone-dark.jpg); dashboard [PC light](../pictures/glass--liquid-pc-light.jpg) · [PC dark](../pictures/glass--liquid-pc-dark.jpg) · [phone light](../pictures/glass--liquid-phone-light.jpg) · [phone dark](../pictures/glass--liquid-phone-dark.jpg) · [whole page](../pictures/glass--liquid-pc-full-light.jpg).
- Dark panel: home page [PC light](../pictures/glass--dark-panel-home-pc-light.jpg) · [PC dark](../pictures/glass--dark-panel-home-pc-dark.jpg) · [phone light](../pictures/glass--dark-panel-home-phone-light.jpg) · [phone dark](../pictures/glass--dark-panel-home-phone-dark.jpg); dashboard [PC light](../pictures/glass--dark-panel-pc-light.jpg) · [PC dark](../pictures/glass--dark-panel-pc-dark.jpg) · [phone light](../pictures/glass--dark-panel-phone-light.jpg) · [phone dark](../pictures/glass--dark-panel-phone-dark.jpg) · [whole page](../pictures/glass--dark-panel-pc-full-light.jpg).

Real products (owner's PC only): `private/glass-*.jpg` and the overview sheet `private/glass-sheet.jpg`, sources and results in `private/README.md`.
