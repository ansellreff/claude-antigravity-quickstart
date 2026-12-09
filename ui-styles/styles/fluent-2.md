# Fluent 2

> Microsoft's design system: calm layers, soft materials, crisp type, clear focus. · Slug `fluent-2` · Look file
> [`demo/styles/fluent-2.css`](../demo/styles/fluent-2.css) · Database 1.2

## 1. Names
Fluent 2, Fluent Design System; materials **Mica** (the window background tinted by the desktop) and **Acrylic**
(frosted panels); related to [glass](glass.md).

## 2. Years
- **Appeared:** Fluent itself in 2017. The Windows 11 look (Mica, rounded corners) came in October 2021, and Fluent 2
  was announced in May 2023.
- **Status 2026:** the look of Windows 11, Microsoft 365 and Teams.

## 3. Origin
- **Microsoft:** it introduced Fluent in 2017. Fluent 2 (2023) brought a more unified colour system, design tokens,
  standard corners, more customisation and accessibility notes, with Figma kits that match the code libraries.
- **Licence:** the code libraries (Fluent UI) are open source; the demo page is only *inspired* by the guidelines, with
  no Microsoft logos or product names.

## 4. How to recognise it
1. Calm neutral surfaces in layers (background, card, flyout), separated by subtle tone and thin strokes.
2. Small, consistent corners: 4 px for controls, 8 px for cards and dialogs.
3. Crisp system type (Segoe UI on Windows) with a clear size ramp.
4. One brand accent (Microsoft-style blue by default) for primary buttons, links and selection.
5. Soft depth with light shadows; Mica/Acrylic see-through materials in apps.
6. A very visible keyboard **focus ring**.

## 5. How the main parts look
- **Cards:** a neutral layer, 8 px corners, a 1 px subtle stroke, a light shadow.
- **Buttons:** primary = accent fill, 4 px corners; secondary = neutral with a stroke; subtle = transparent until hover.
- **Tabs:** a text tab list with an accent underline on the selected tab.
- **Forms:** inputs with a bottom accent line on focus, 4 px corners.
- **Tables:** a dense, tidy data grid with hover rows.
- **Charts:** accent plus a limited palette.
- **Empty screens:** a simple illustration or icon, a title, one primary button.
- **Messages:** a message bar across the top (info, success, warning, error).

## 6. Colour direction
- **Light:** a near-white neutral page with white-ish cards, grey strokes and a blue accent.
- **Dark:** a near-black neutral page with lighter grey cards and a lighter blue accent.

The look file is the source.

## 7. Known bugs
| # | Known bug | Where it was seen | Fix | Check |
|---|---|---|---|---|
| F1 | **See-through materials missing or unreadable in browsers** (Mica and Acrylic are Windows features; web copies with blur fail where it isn't supported) | Web imitations of Acrylic | Solid neutral surfaces by default; blur only with `@supports` and a solid fallback | review: solid fallback present |
| F2 | **Input and button edges too faint** (subtle grey strokes below 3 : 1) | Neutral strokes in light themes | Edges of inputs and secondary buttons ≥ 3 : 1 against their background (WCAG 1.4.11) | auto: input and button border contrast ≥ 3 : 1 |
| F3 | **Controls too small for touch**: the dense 32 px default height is under the 44 px rule | Desktop-first control sizes used on phones | 44 px minimum for buttons, tabs and inputs on every screen | auto: 44 px minimum at 375 px |
| F4 | **The focus ring is lost on custom controls** | Custom-built controls without `:focus-visible` | A 2 px focus ring with an offset on every control | review: keyboard focus visible on every control |
| F5 | **Accent colours lost in Windows High Contrast** | Apps with hard-coded colours | `@media (forced-colors: active)` with system colours and borders | auto: visible borders in forced colours |

## 8. Speed cost
**Low** (higher only if blur materials are used).

## 9. Suits / doesn't suit
- **Suits:** office and business tools, admin pages, internal tools, Windows-like utilities.
- **Doesn't suit:** playful consumer apps, strong brand looks, marketing pages.

## 10. References
- Microsoft: [Fluent 2 design system](https://fluent2.microsoft.design/) · [What's new in Fluent 2](https://fluent2.microsoft.design/get-started/whatisnew)
- Wikipedia: [Fluent Design System](https://en.wikipedia.org/wiki/Fluent_Design_System)
- W3C WCAG 2.2: [2.4.7 Focus visible](https://www.w3.org/WAI/WCAG22/Understanding/focus-visible.html)

## 11. Real products and variants
Studied on 9 Dec 2026 (database 1.2): working commercial products in this style. Their pictures are on the owner's PC only (`private/`, never uploaded: other companies' work); variants copy the design language only, never logos, product pictures, texts or paid fonts.

**Products:** [Microsoft Store](https://apps.microsoft.com/home?hl=en-US&gl=US) · [Microsoft 365](https://www.microsoft.com/en-us/microsoft-365) · [Microsoft Learn](https://learn.microsoft.com/en-us/) · [Copilot](https://copilot.microsoft.com/) · [Microsoft Teams](https://www.microsoft.com/en-us/microsoft-teams/group-chat-software) · [Microsoft Edge](https://www.microsoft.com/en-us/edge) (spare).

**What they share:** Two faces. Microsoft's websites use warm cream or lavender gradients, glossy 3D shapes, black or blue buttons, a pill-shaped bar of choices and an italic word in the headline. The apps are crisp and white.

**Our main look (since database 1.1):** unchanged: it is the crisp "App" face. The website face is the Microsoft marketing variant. The exact values are in the look file.

**Variants:** a project that chooses this style also chooses one variant and writes it in its `docs/DESIGN.md`. A variant's look file goes on top of the style's look file and changes only what differs.

| Variant | Seen in | Look | Layout | Look file | Try it |
|---|---|---|---|---|---|
| **App (main look)** | Microsoft's apps, Microsoft Learn | the main look. | menu bar along the top, even tiles, normal headline (the style's own) | [`fluent-2.css`](../demo/styles/fluent-2.css) | [home](../demo/home.html?style=fluent-2&variant=app&theme=light) · [dashboard](../demo/index.html?style=fluent-2&variant=app&theme=dark) |
| **Microsoft marketing** | Microsoft 365, Copilot, Teams, Edge | warm cream-to-lavender gradient page (deep navy-violet in dark mode), glossy shading on the drawing's coins, a black (dark mode: white) main button, the headline's accent word in italic serif; pill menu bar. | floating pill menu, even tiles, large headline | [`fluent-2--marketing.css`](../demo/styles/fluent-2--marketing.css) | [home](../demo/home.html?style=fluent-2&variant=marketing&theme=light) · [dashboard](../demo/index.html?style=fluent-2&variant=marketing&theme=dark) |

## 12. Pictures
Our demo, main look: home page [PC light](../pictures/fluent-2-home-pc-light.jpg) · [PC dark](../pictures/fluent-2-home-pc-dark.jpg) · [phone light](../pictures/fluent-2-home-phone-light.jpg) · [phone dark](../pictures/fluent-2-home-phone-dark.jpg); dashboard [PC light](../pictures/fluent-2-pc-light.jpg) · [PC dark](../pictures/fluent-2-pc-dark.jpg) · [phone light](../pictures/fluent-2-phone-light.jpg) · [phone dark](../pictures/fluent-2-phone-dark.jpg) · [whole page](../pictures/fluent-2-pc-full-light.jpg).
- Microsoft marketing: home page [PC light](../pictures/fluent-2--marketing-home-pc-light.jpg) · [PC dark](../pictures/fluent-2--marketing-home-pc-dark.jpg) · [phone light](../pictures/fluent-2--marketing-home-phone-light.jpg) · [phone dark](../pictures/fluent-2--marketing-home-phone-dark.jpg); dashboard [PC light](../pictures/fluent-2--marketing-pc-light.jpg) · [PC dark](../pictures/fluent-2--marketing-pc-dark.jpg) · [phone light](../pictures/fluent-2--marketing-phone-light.jpg) · [phone dark](../pictures/fluent-2--marketing-phone-dark.jpg) · [whole page](../pictures/fluent-2--marketing-pc-full-light.jpg).

Real products (owner's PC only): `private/fluent-2-*.jpg` and the overview sheet `private/fluent-2-sheet.jpg`, sources and results in `private/README.md`.
