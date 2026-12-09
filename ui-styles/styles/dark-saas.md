# Dark SaaS (Linear style)

> Near-black work tools: thin borders, quiet greys, one glowing accent, dense and precise. · Slug `dark-saas` · Look
> file [`demo/styles/dark-saas.css`](../demo/styles/dark-saas.css) · Database 1.2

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

## 11. Real products and variants
Studied on 9 Dec 2026 (database 1.2): working commercial products in this style. Their pictures are on the owner's PC only (`private/`, never uploaded: other companies' work); variants copy the design language only, never logos, product pictures, texts or paid fonts.

**Products:** [Linear](https://linear.app/) · [Resend](https://resend.com/) · [Supabase](https://supabase.com/) · [Cursor](https://cursor.com/) · [Clerk](https://clerk.com/) (stays light even on a dark PC) · [Framer](https://www.framer.com/) (spare).

**What they share:** Near-black (hardly any blue), white text, very thin borders, the product's own screen as the main picture, white pill buttons, almost no colour. Supabase adds one green; Resend uses a serif headline.

**Our main look (since database 1.1):** dark mode: a near-black page, neutral cards, thin borders, a white main button with dark text; light mode: a white page, a near-black main button; violet only for focus, links and the first chart colour; a large headline. The exact values are in the look file.

**Variants:** a project that chooses this style also chooses one variant and writes it in its `docs/DESIGN.md`. A variant's look file goes on top of the style's look file and changes only what differs.

| Variant | Seen in | Look | Layout | Look file | Try it |
|---|---|---|---|---|---|
| **Mono** | Linear, Cursor | no colour at all except the chart colours: links, focus ring, labels and the main button in greys and white. | menu bar along the top, even tiles, large headline | [`dark-saas--mono.css`](../demo/styles/dark-saas--mono.css) | [home](../demo/home.html?style=dark-saas&variant=mono&theme=light) · [dashboard](../demo/index.html?style=dark-saas&variant=mono&theme=dark) |
| **Accent** | Supabase | one green brand colour for the main button and links (dark text on green where needed). | menu bar along the top, even tiles, large headline | [`dark-saas--accent.css`](../demo/styles/dark-saas--accent.css) | [home](../demo/home.html?style=dark-saas&variant=accent&theme=light) · [dashboard](../demo/index.html?style=dark-saas&variant=accent&theme=dark) |
| **Editorial** | Resend | a serif headline in a normal weight; the hero drawing gets dark, shaded 3D-like surfaces. | menu bar along the top, even tiles, giant headline | [`dark-saas--editorial.css`](../demo/styles/dark-saas--editorial.css) | [home](../demo/home.html?style=dark-saas&variant=editorial&theme=light) · [dashboard](../demo/index.html?style=dark-saas&variant=editorial&theme=dark) |

## 12. Pictures
Our demo, main look: home page [PC light](../pictures/dark-saas-home-pc-light.jpg) · [PC dark](../pictures/dark-saas-home-pc-dark.jpg) · [phone light](../pictures/dark-saas-home-phone-light.jpg) · [phone dark](../pictures/dark-saas-home-phone-dark.jpg); dashboard [PC light](../pictures/dark-saas-pc-light.jpg) · [PC dark](../pictures/dark-saas-pc-dark.jpg) · [phone light](../pictures/dark-saas-phone-light.jpg) · [phone dark](../pictures/dark-saas-phone-dark.jpg) · [whole page](../pictures/dark-saas-pc-full-light.jpg).
- Mono: home page [PC light](../pictures/dark-saas--mono-home-pc-light.jpg) · [PC dark](../pictures/dark-saas--mono-home-pc-dark.jpg) · [phone light](../pictures/dark-saas--mono-home-phone-light.jpg) · [phone dark](../pictures/dark-saas--mono-home-phone-dark.jpg); dashboard [PC light](../pictures/dark-saas--mono-pc-light.jpg) · [PC dark](../pictures/dark-saas--mono-pc-dark.jpg) · [phone light](../pictures/dark-saas--mono-phone-light.jpg) · [phone dark](../pictures/dark-saas--mono-phone-dark.jpg) · [whole page](../pictures/dark-saas--mono-pc-full-light.jpg).
- Accent: home page [PC light](../pictures/dark-saas--accent-home-pc-light.jpg) · [PC dark](../pictures/dark-saas--accent-home-pc-dark.jpg) · [phone light](../pictures/dark-saas--accent-home-phone-light.jpg) · [phone dark](../pictures/dark-saas--accent-home-phone-dark.jpg); dashboard [PC light](../pictures/dark-saas--accent-pc-light.jpg) · [PC dark](../pictures/dark-saas--accent-pc-dark.jpg) · [phone light](../pictures/dark-saas--accent-phone-light.jpg) · [phone dark](../pictures/dark-saas--accent-phone-dark.jpg) · [whole page](../pictures/dark-saas--accent-pc-full-light.jpg).
- Editorial: home page [PC light](../pictures/dark-saas--editorial-home-pc-light.jpg) · [PC dark](../pictures/dark-saas--editorial-home-pc-dark.jpg) · [phone light](../pictures/dark-saas--editorial-home-phone-light.jpg) · [phone dark](../pictures/dark-saas--editorial-home-phone-dark.jpg); dashboard [PC light](../pictures/dark-saas--editorial-pc-light.jpg) · [PC dark](../pictures/dark-saas--editorial-pc-dark.jpg) · [phone light](../pictures/dark-saas--editorial-phone-light.jpg) · [phone dark](../pictures/dark-saas--editorial-phone-dark.jpg) · [whole page](../pictures/dark-saas--editorial-pc-full-light.jpg).

Real products (owner's PC only): `private/dark-saas-*.jpg` and the overview sheet `private/dark-saas-sheet.jpg`, sources and results in `private/README.md`.
