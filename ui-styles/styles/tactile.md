# Tactile (modern skeuomorphism)

> Buttons and surfaces that feel real to touch (subtle depth, light and material), but kept simple. · Slug `tactile`
> · Look file [`demo/styles/tactile.css`](../demo/styles/tactile.css) · Database 1.0

## 1. Names
Tactile UI, modern skeuomorphism, "skeuomorphic minimalism", neo-skeuomorphism.

## 2. Years
- **Appeared:** 2024.
- **Grew strongly:** 2025, with Apple's Liquid Glass and new 3D app icons (for example Airbnb's).
- **Status 2026:** rising.

## 3. Origin
- **Older roots:** a return of skeuomorphism (realistic, physical-looking interfaces, like the iPhone before 2013),
  in a **restrained** form.
- **What changed in 2025:** reporters (for example Bloomberg, June 2025) described big tech "dealing flat design a
  death blow" when Airbnb's new 3D icons and Apple's Liquid Glass brought dimensionality back.
- **What it borrows:** physical cues used **selectively** on top of simple layouts.

## 4. How to recognise it
1. Buttons that look **pressable**: a subtle top highlight, a soft gradient, a crisp shadow underneath.
2. Surfaces with a **material feel** (soft matte, metal, glassy keys) but no heavy photographic textures.
3. **One light source** (from the top): every highlight and shadow agrees.
4. Satisfying **pressed states**: the control sinks and darkens when pressed.
5. Rich but restrained colour; 3D-like icons; simple layouts around them.

## 5. How the main parts look
- **Cards:** matte surfaces with a soft top highlight and a defined bottom shadow, 14–18 px corners.
- **Buttons:** "key" buttons with a gradient (light top, darker bottom), an inner top highlight and a crisp drop
  shadow; pressed = inner shadow and darker.
- **Tabs:** a recessed track with a raised selected "key".
- **Forms:** recessed inputs (inner shadow) with a visible edge.
- **Tables:** on a matte card, simple rows.
- **Charts:** solid colours with a slight sheen on bars.
- **Empty screens:** a 3D-like icon on a small pedestal shadow.
- **Messages:** raised cards with an icon.

## 6. Colour direction
- **Light:** a warm light-grey page, off-white matte cards, deep accent keys (for example a rich blue or orange) with
  light text, near-black text.
- **Dark:** a charcoal page with slightly lighter matte cards; keys keep their colour; near-white text.

The look file is the source.

## 7. Known bugs
| # | Known bug | Where it was seen | Fix | Check |
|---|---|---|---|---|
| T1 | **Heavy textures and pictures slow the page** | Early skeuomorphic apps; texture-heavy web designs | CSS gradients and shadows only; no texture images | auto: no background image other than gradients or tiny inline data |
| T2 | **Shine over text lowers contrast** (gloss highlights crossing labels) | Glossy buttons; Liquid Glass early-tester complaints about hard-to-read text and hard-to-find buttons | Highlights stay at the edges; check text against the darkest and lightest part of the key | auto: `--on-accent` contrast on `--accent-1` and `--accent-2` |
| T3 | **Mixed light directions** make it look fake and messy | Kits mixing shadows from different sides | One light source token used everywhere | review |
| T4 | **Edges disappear in Windows High Contrast** | Shadow-defined controls | Forced-colours borders | auto: visible borders in forced colours |
| T5 | **Press animation ignores "reduce motion"** | Animated key presses | No movement with "reduce motion" (colour change only) | auto: no running animation with reduced motion |

## 8. Speed cost
**Low to medium** (several shadows per control; no images).

## 9. Suits / doesn't suit
- **Suits:** music and hobby apps, controls, "device-like" tools, calculators, playful personal tools.
- **Doesn't suit:** dense data work, long reading, very formal business tools.

## 10. References
- Bloomberg, 13 Jun 2025: [Big Tech is dealing flat design a death blow](https://www.bloomberg.com/news/articles/2025-06-13/apple-airbnb-ditch-flat-app-icons-for-new-3d-ui-design) (may need a subscription)
- Creative Bloq: [From Apple to Airbnb, brands are finally ditching boring icons](https://www.creativebloq.com/web-design/ux-ui/from-apple-to-airbnb-retro-icon-design-is-making-a-comeback)
- Web Designer Depot: [How Apple quietly brought skeuomorphism back to life](https://webdesignerdepot.com/how-apple-quietly-brought-skeuomorphism-back-to-life/)

## 11. Pictures
Our demo page: [PC light](../pictures/tactile-pc-light.jpg) · [PC dark](../pictures/tactile-pc-dark.jpg) ·
[phone light](../pictures/tactile-phone-light.jpg) · [phone dark](../pictures/tactile-phone-dark.jpg) ·
[whole page, PC light](../pictures/tactile-pc-full-light.jpg).
Real products (owner's PC only): `private/tactile-*.jpg`, sources in `private/README.md`.
