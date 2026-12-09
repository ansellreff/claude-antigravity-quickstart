# Claymorphism

> Puffy, rounded, pastel shapes that look like soft clay or inflated plastic. · Slug `claymorphism` · Look file
> [`demo/styles/claymorphism.css`](../demo/styles/claymorphism.css) · Database 1.0

## 1. Names
Claymorphism, clay UI, "inflated" UI; a friendly cousin of [neumorphism](neumorphism.md).

## 2. Years
- **Appeared:** 2021.
- **Peak:** 2022.
- **Status 2026:** still used for friendly, playful products and 3D-style illustrations.

## 3. Origin
- **The name:** designer Michał Malewicz (Hype4 Academy) named it in 2021, from "clay" and "skeuomorphism". It was
  inspired by the soft 3D clay illustrations popular at the time.
- **The CSS recipe:** the usual multi-shadow recipe was popularised by Adrian Bece's `clay.css`.

## 4. How to recognise it
1. Big, very rounded shapes (24–32 px corners) that look **puffy**.
2. **Two inner shadows** (a light one at the top left, a darker one at the bottom right) plus a soft outer drop
   shadow.
3. Pastel colours: each card can have its own soft colour (peach, mint, lavender, sky).
4. Floating, slightly lifted look, often with 3D clay illustrations or emoji-like icons.
5. Friendly, rounded type; generous spacing.

## 5. How the main parts look
- **Cards:** pastel fills with the clay shadow stack, 28 px corners.
- **Buttons:** fat pill buttons in a saturated pastel; pressed = slightly flatter (less shadow), with a colour change.
- **Tabs:** pill tabs; the selected one is puffed out and coloured.
- **Forms:** soft inputs with an inner shadow and a clear 1 px edge.
- **Tables:** inside one clay card; rows plain (no clay on rows).
- **Charts:** rounded bars and thick rounded lines in pastel colours with dark labels.
- **Empty screens:** a big friendly icon in a clay bubble.
- **Messages:** pastel clay bubbles with an icon.

## 6. Colour direction
- **Light:** a warm off-white page; pastel card fills with **dark** text; one stronger accent (for example a violet or
  coral) for primary buttons.
- **Dark:** a deep plum or slate page; muted, deeper pastel fills; light text.

The look file is the source.

## 7. Known bugs
| # | Known bug | Where it was seen | Fix | Check |
|---|---|---|---|---|
| C1 | **Slow scrolling on long pages**: three or four shadows on every element are costly to draw | Clay-style lists and card grids | The clay stack only on cards and buttons; rows and small items plain | auto: at most 20 elements with more than two box-shadows |
| C2 | **White text on pastel fills is unreadable** | Many clay UI kits | Dark text on pastel fills | auto: text contrast on every surface |
| C3 | **Shapes vanish in dark mode and in High Contrast**: the shadows are lost | Dark clay variants; forced colours | Separate dark-theme shadows plus a 1 px edge; forced-colours borders | auto: visible borders in forced colours; review dark screenshots |
| C4 | **Cut-off text on phones**: the big corners and padding leave too little room | Clay cards on small screens | Smaller corners and padding at ≤ 600 px; no fixed heights | auto: no element's text overflows its box at 375 px |

## 8. Speed cost
**Medium.** Many shadows per element. Keep them to the main surfaces.

## 9. Suits / doesn't suit
- **Suits:** friendly apps, learning, children's and family apps, onboarding, habit trackers.
- **Doesn't suit:** serious business tools, dense data, finance dashboards for experts.

## 10. References
- Hype4 Academy: [Claymorphism in user interfaces](https://hype4.academy/articles/design/claymorphism-in-user-interfaces)
- LogRocket: [What is claymorphism?](https://blog.logrocket.com/ux-design/what-is-claymorphism-web-design/) ·
  [Implementing claymorphism with CSS](https://blog.logrocket.com/implementing-claymorphism-css)

## 11. Pictures
Our demo page: [PC light](../pictures/claymorphism-pc-light.jpg) · [PC dark](../pictures/claymorphism-pc-dark.jpg) ·
[phone light](../pictures/claymorphism-phone-light.jpg) · [phone dark](../pictures/claymorphism-phone-dark.jpg) ·
[whole page, PC light](../pictures/claymorphism-pc-full-light.jpg).
Real products (owner's PC only): `private/claymorphism-*.jpg`, sources in `private/README.md`.
