# Dark SaaS (Linear style)

> Near-black work tools: thin borders, quiet greys, one glowing accent, dense and precise. · Slug `dark-saas` · Look
> file [`demo/styles/dark-saas.css`](../demo/styles/dark-saas.css) · Database 1.0

## 1. Names
Dark SaaS, "Linear style" or "Linear design" (after the planning tool Linear), dark-mode-first.

## 2. Years
- **Appeared:** 2021.
- **Peak:** 2022–2024.
- **Status 2026:** the default look of many developer and work tools.

## 3. Origin
- **The name:** it comes from Linear, a product-planning tool whose app and website were widely copied, so much that
  critics say many products now look the same.
- **Why it spread:** it suits the dark coding screens engineers prefer and makes glow and light effects possible.
- **Who adopted it:** Vercel and Supabase are among the tools that design dark-first.
- **Our demo page:** it uses the *style*, not Linear's brand.

## 4. How to recognise it
1. A **near-black** background (not pure black), slightly blue or grey.
2. Surfaces only a little lighter, separated by **thin 1 px borders** at low strength.
3. Quiet grey text in steps; one **accent** (violet, blue or green) for primary actions and focus.
4. Subtle glows and gradients behind hero areas; small, crisp icons.
5. **Dense** layouts: compact rows, keyboard shortcuts shown, command menus.
6. Sharp, modern sans-serif type; small sizes but strong contrast.

## 5. How the main parts look
- **Cards:** a slightly lighter surface, a 1 px border, 8–12 px corners, no big shadow.
- **Buttons:** primary = accent fill with light text and a faint glow; secondary = dark with a border.
- **Tabs:** compact text tabs; the selected one gets a lighter pill or underline.
- **Forms:** dark inputs with a visible border, an accent focus ring.
- **Tables:** dense rows, hover highlight, monospaced numbers.
- **Charts:** thin lines and bars in the accent and a few cool tones on dark.
- **Empty screens:** a small icon, a short line, a keyboard hint.
- **Messages:** compact toasts at a corner.

## 6. Colour direction
- **Dark (main):** a near-black base (around `#0b0d12`); surfaces a few steps lighter; text near-white (not pure
  white); muted text a light grey that still passes 4.5 : 1.
- **Light (a full version, not an afterthought):** a near-white base, light grey surfaces, dark text, the same accent
  darkened.

The look file is the source.

## 7. Known bugs
| # | Known bug | Where it was seen | Fix | Check |
|---|---|---|---|---|
| D1 | **Grey-on-black text too faint** (muted grey around `#666` on near-black) | Many dark SaaS sites and apps | Muted text ≥ 4.5 : 1; never use lowered opacity for important text | auto: muted text contrast in both themes |
| D2 | **Pure black background**: harsh, and causes smearing when scrolling on OLED screens | Dark themes using `#000` | Near-black (around `#0b0d12`) | auto: the background is not `#000000` |
| D3 | **Animated glows and gradients behind content**: distracting, and slow on weak PCs | Hero sections with moving light | Still by default; no animation with "reduce motion" | auto: no running animation with reduced motion; review |
| D4 | **The light mode is forgotten** or broken | Dark-first products | Both themes are full versions with the same contrast checks | auto: every check runs in light and dark |
| D5 | **Inputs vanish**: 1 px borders at low strength fall below 3 : 1 | Dark forms | Input and button edges ≥ 3 : 1 against their background | auto: input and button border contrast ≥ 3 : 1 |

## 8. Speed cost
**Low**, unless large animated glows are used.

## 9. Suits / doesn't suit
- **Suits:** work tools used all day, developer tools, admin dashboards, power users.
- **Doesn't suit:** beginners and older users who need a friendly look; bright consumer products.

## 10. References
- UX Collective (Bootcamp): [The rise of Linear style design: origins, trends and techniques](https://bootcamp.uxdesign.cc/the-rise-of-linear-style-design-origins-trends-and-techniques-4fd96aab7646)
- LogRocket: [Linear design: the SaaS design trend](https://blog.logrocket.com/ux-design/linear-design)
- Anthony Hobday: [A critique of the Linear website](https://anthonyhobday.com/blog/20230119.html)
- Material: [Dark theme guidance](https://m2.material.io/design/color/dark-theme.html)

## 11. Pictures
Our demo page: [PC light](../pictures/dark-saas-pc-light.jpg) · [PC dark](../pictures/dark-saas-pc-dark.jpg) ·
[phone light](../pictures/dark-saas-phone-light.jpg) · [phone dark](../pictures/dark-saas-phone-dark.jpg) ·
[whole page, PC light](../pictures/dark-saas-pc-full-light.jpg).
Real products (owner's PC only): `private/dark-saas-*.jpg`, sources in `private/README.md`.
