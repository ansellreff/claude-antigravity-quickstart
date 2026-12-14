# Style contract: the progress window (Dark SaaS · Mono, Quiet Violet)

**Chosen by the owner, 13 Dec 2026** (`docs/progress-window-study.md`, Q2 a and Q6 a). This file covers only the kit's
own progress window (`scripts/progress.py`); a project's own screens follow its `docs/DESIGN.md`. The values live in
one place in the code: the CSS variables at the top of the page that `scripts/progress.py` serves. The guideline's
readability rules still apply on top (contrast, 44 px targets, no pure white or black, light and dark, nothing cut
off).

## The style in short
| | |
|---|---|
| **Names** | Dark SaaS (Linear style) |
| **When** | 2021–2025 |
| **Recognisable by** | Near-black base, surfaces a little lighter with thin 1 px borders, quiet grey text in steps, dense rows, monospaced numbers, one accent |
| **Risks** | Faint grey text, pure black, distracting glows, a forgotten light mode, input edges that vanish |
| **Variant** | Mono (`mono`): no colour in the interface itself. Colour is kept for progress and status (see "Palette rules") |
| **Layout** | One column in a narrow window (about 460 px wide), wider rows from 700 px. Bar along the top; even cards; normal headline |
| **Database entry** | `ui-styles/styles/dark-saas.md` and `ui-styles/demo/styles/dark-saas--mono.css`, database 1.2 |

## Palette
| | |
|---|---|
| **Palette** | Quiet Violet (seen in Linear) |
| **Palette code** | `quiet-violet` |
| **Core colours** | primary `#5E6AD2` · secondary `#4CB782` · accent `#F2C94C` · dark neutral `#08090A` · light neutral `#F7F8F8` |
| **Made from it** | `ui-styles/demo/palette.js` → `UIPalette.build(core)`, run 13 Dec 2026; the values are in the token table |
| **Automatic fixes** | light-mode links and button use a darker primary step; dark-mode links use a lighter primary step |

**60 · 30 · 10: which colour goes where**

| Share | Colours | Used for in the progress window |
|---|---|---|
| about 60 % | light neutral (dark neutral in dark mode) | Page, cards |
| about 30 % | secondary and dark neutral | Text, muted labels, borders, the empty part of bars |
| about 10 % | primary and accent | The filled part of progress bars, the current step's marker, focus ring |

**Palette rules**
1. **Read-only interactions only:** the window changes no project files (the "one writer" rule); interactive controls
   only open job details, toggle "Show all" finished jobs, or copy a waiting command (44 px minimum touch targets,
   keyboard accessible). Primary (`--accent-1`) marks **progress** only: the filled part of the milestone bar and the
   current step.
2. **Status colours only for status, always with a word and a symbol:**
   - `--success` "✓ Done" / "✓ Approved";
   - `--warning` "● Building" / "● In review" / "⏸ Paused";
   - `--danger` "✕ Stopped" / "! Fix needed" / alarms;
   - `--muted` "○ Waiting".
   Colour is never the only sign (colour blindness).
3. Chart colours (`--series-1` … `-4`) only for the usage bars of the three plans, in this order: Claude, Google,
   ChatGPT.
4. No colour code outside the palette: new shades come from its steps (`--pal-<role>-<50…950>`).

## Design tokens (what the code must use)
| Token | Light | Dark | Changed from the look file? |
|---|---|---|---|
| Page base colour (`--bg`) | `#F7F8F8` | `#08090A` | Palette |
| Panel fill (`--surface`, `--surface-solid`) | `#FCFDFD` | `#121415` | Palette |
| Text / muted text (`--text`, `--muted`) | `#08090A` / `#676869` | `#F7F8F8` / `#7F8081` | Palette |
| Progress fill and focus (`--accent-1`, `--accent-2`) | `#4851B1` / `#363C8E` | `#7685F0` / `#93A3FC` | Palette (Mono keeps the rest of the interface grey) |
| Danger / success / warning | `#B6322D` / `#127E3B` / `#905C08` | `#FB988D` / `#6FD087` / `#F0A646` | Palette |
| Usage bars (`--series-1` … `--series-3`) | `#5E6AD2` / `#0E8C5A` / `#AE8C1B` | `#5E6AD2` / `#4CB782` / `#F2C94C` | Palette |
| Border (`--border`) | `#7F8081` | `#676869` | Palette |
| Empty part of a bar | `--pal-primary-100` `#E8ECFE` | `--pal-primary-950` `#181A54` | New use of a palette step: the bar's track |
| Corner radius (panels / controls) | 10 px / 8 px | 10 px / 8 px | No |
| Shadow | `0 1px 2px` dark at 6 % | `0 1px 0` light at 6 %, inset | No |
| Fonts (body / headings) | "Segoe UI", system sans-serif; numbers and times in a monospaced font (`ui-monospace, "Cascadia Mono", Consolas`) | same | Monospaced numbers come from the entry's "Tables" |
| Motion | Only the filled part of a bar grows (200 ms), when its value changes; nothing else moves, and nothing moves with "reduce motion" | same | No |

**Contrast checked before building (13 Dec 2026)**, measured on the page base and on the panel fill, lowest ratio:

| Theme | Text | Muted | Accent | Success | Warning | Danger | Edges | Usage bars |
|---|---|---|---|---|---|---|---|---|
| Light | 18.7 | 5.2 | 6.4 | 4.8 | 5.3 | 5.7 | 3.7 | 3.0 |
| Dark | 17.4 | 4.7 | 5.6 | 9.7 | 9.0 | 8.8 | 3.3 | 3.9 |

`palette.js` also reports that its own 14 checks pass, including colour blindness for the chart colours.

## Rules
1. **Readable first:** text ≥ 4.5 : 1, and large text and the edges of bars ≥ 3 : 1, against the real background.
   If a check fails, change the background, never make the text lighter.
2. **Dark SaaS rules:**
   - near-black, never `#000`;
   - surfaces separated by 1 px borders;
   - dense rows;
   - numbers and times monospaced and right-aligned;
   - no glows or gradients.
3. **Follows the PC's theme:** `prefers-color-scheme` chooses light or dark; both are full versions.
4. **Fallbacks:** "reduce motion" (bars jump to their value), Windows High Contrast (forced colours: bars keep a
   visible border and the status words carry the meaning).
5. **Nothing cut off:**
   - long job names wrap between words, never in the middle of a word;
   - at 375 px wide everything still fits in one column;
   - times never wrap.
6. **Plain words:**
   - **Times** are real only — no guessed time left or guessed job percentages ("12 min", "since 13:02", "Updated 3 s ago");
   - **Dates** read "Sunday, 13 Dec 2026";
   - **Connection state** shows "Reconnecting…" and greys the cards if live updates drop;
   - **An empty screen** says what to do first: "No work running. Claude Code opens this window when a job starts."
7. **It never shows** paths, user names or text from any tool's chat records: only job numbers, file names inside
   the project, times, models and usage.

## Known bugs of this style, and how the progress window prevents them
| # | Known bug | Where it was seen | How to prevent it | Check (test or review point) | Status |
|---|---|---|---|---|---|
| D1 | Grey-on-black text too faint | Many dark SaaS sites | Muted text from the palette (4.7 : 1 at the lowest), never lowered opacity | Test: muted contrast in both themes on page and panel | Passed in Edge |
| D2 | Pure black background | Dark themes using `#000` | `--bg` `#08090A` | Test: no `#000000` in the page | Passed in Edge |
| D3 | Animated glows behind content | Hero sections | No glows; only bars grow, and not with "reduce motion" | Test: no running animation with reduced motion | Passed in Edge |
| D4 | Light mode forgotten | Dark-first products | Both themes full; every check runs in both | Screenshots in both themes | 20 screenshots saved |
| D5 | Edges vanish (thin borders below 3 : 1) | Dark forms | `--border` 3.3 : 1 at the lowest; bar tracks have a border | Test: border contrast ≥ 3 : 1 | Passed in Edge |

## Checklist for the Reviewer
- [ ] Follows the tokens and rules above, in light and dark, at 460 px and 1000 px wide (and 375 px)
- [ ] Contrast numbers recorded and passing
- [ ] Colours only from the palette; primary only for progress; status colours always with a word and a symbol
- [ ] D1–D5 prevented, and their checks pass
- [ ] "Reduce motion" and High Contrast checked
- [ ] Screenshots of every state (no work, building, in review, alarm, paused role) in both themes
- [ ] No path, user name or chat text anywhere on the page
