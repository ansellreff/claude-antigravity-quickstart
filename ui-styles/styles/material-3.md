# Material 3 / Material You

> Google's design system: tonal colour families, big rounded shapes, clear states. · Slug `material-3` · Look file
> [`demo/styles/material-3.css`](../demo/styles/material-3.css) · Database 1.0

## 1. Names
Material 3 (M3), Material You (its first name, 2021), Material 3 Expressive (the 2025 update).

## 2. Years
- **Appeared:** May 2021, as Material You.
- **Expressive update:** May 2025.
- **Status 2026:** the look of Android and Google's apps.

## 3. Origin
- **Material You (2021):** Google introduced it at I/O 2021 with Android 12. Its colours could come from the user's
  wallpaper ("dynamic colour").
- **Material 3 Expressive (2025):** Google announced it on 13 May 2025 (The Android Show) as a bolder take on Material 3:
  springy motion, brighter colours and new shapes, based on 46 studies with over 18,000 participants. Google said it is
  **not** "Material 4". It reached Pixel phones with Android 16 in September 2025.
- **Licence:** the guidelines are public; the demo page is only *inspired* by them, with no Google logos or product
  names.

## 4. How to recognise it
1. **Tonal colour roles:** primary, secondary and tertiary, each with a soft "container" tone and an "on" colour for
   text on it.
2. Big rounded shapes: 12–28 px corners; full pills for buttons and chips.
3. A **navigation bar** with a pill-shaped indicator behind the selected item.
4. Filled, tonal, outlined and text buttons with clear rules.
5. Surfaces separated by tone (slightly different background shades), little use of shadows.
6. Expressive (2025): bigger type contrast, playful shapes, springy motion.

## 5. How the main parts look
- **Cards:** "surface container" tones, 16 px corners, no or very light shadow.
- **Buttons:** filled pill (primary), tonal pill (secondary container), outlined pill, text button; 40–48 px high.
- **Tabs:** a navigation bar with a pill indicator around the selected icon and a bold label.
- **Forms:** filled or outlined text fields with a floating label.
- **Tables:** on a surface container; thin dividers in an outline tone.
- **Charts:** primary, secondary and tertiary tones.
- **Empty screens:** an icon in a tonal circle, a headline, one filled button.
- **Messages:** snackbars at the bottom (dark tone in light mode).

## 6. Colour direction
- **Light:** a near-white surface with a slight tint of the primary hue; primary for example a deep blue-violet;
  containers are soft pastel versions; "on" colours are dark.
- **Dark:** a dark tinted surface; primary becomes a light tone; containers become deep tones.

The look file is the source. Text always uses the matching "on" colour of its background.

## 7. Known bugs
| # | Known bug | Where it was seen | Fix | Check |
|---|---|---|---|---|
| M1 | **Low-contrast colour pairs from generated tones** (for example "on-surface-variant" text on tinted containers, or wallpaper colours that clash) | Dynamic-colour themes in apps and third-party themes | Only use the role pairs ("on-X" text on "X"); check every pair used in both themes | auto: contrast of text on every surface |
| M2 | **You can't see which item is selected**: tonal states are too similar | Navigation bars and chips with subtle selected tones | The selected item gets the pill indicator, a bolder label and `aria-selected` | auto: the selected tab has a different background colour from the others |
| M3 | **Ripples and springy motion ignore "reduce motion"** | Web copies of Material motion | Every animation and transition is off with "reduce motion" | auto: no running animation with reduced motion |
| M4 | **Big rounded shapes clip their content** (text or icons cut by large corners and pills) | Chips and buttons with long labels | Enough padding for the corner radius; labels wrap or shorten, never cut | auto: no element's text overflows its box at 375 px |

## 8. Speed cost
**Low.** Mostly flat tones.

## 9. Suits / doesn't suit
- **Suits:** phone-first apps, forms, Android-like tools, everyday apps.
- **Doesn't suit:** projects that must look like Apple or Microsoft products; strong brand identities of their own.

## 10. References
- Google: [Material Design 3](https://m3.material.io/)
- Google blog: [Android and Wear OS are getting a big refresh (Material 3 Expressive)](https://blog.google/products/android/material-3-expressive-android-wearos-launch/)
- Material: [Colour roles](https://m3.material.io/styles/color/roles)

## 11. Pictures
Our demo page: [PC light](../pictures/material-3-pc-light.jpg) · [PC dark](../pictures/material-3-pc-dark.jpg) ·
[phone light](../pictures/material-3-phone-light.jpg) · [phone dark](../pictures/material-3-phone-dark.jpg) ·
[whole page, PC light](../pictures/material-3-pc-full-light.jpg).
Real products (owner's PC only): `private/material-3-*.jpg`, sources in `private/README.md`.
