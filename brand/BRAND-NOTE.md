# SpecterRealm Pack Forge: brand note

"Pack Forge" is a working name. To rename: edit the one `<text>` element holding the name in each lockup SVG under `logos/`, then re-export the PNGs from those SVGs (for example `rsvg-convert -w 1280 lockup-horizontal-dark.svg -o lockup-horizontal-dark.png`). The SVGs carry the mark and the IBM Plex fonts embedded, so they render the same anywhere.

## Using it
Load `tokens/tokens.css`, then `tokens/bundle.css`. Nothing else is needed: tokens.css defines every custom property bundle.css uses and loads the fonts from `fonts/` by relative path, so keep the `tokens/` and `fonts/` folders side by side. Dark is the default; set `data-theme="light"` on `<html>` (or any container) for light.

## Colour: every colour is a token
Every colour used anywhere in this package (tokens.css, bundle.css, the lockup and icon SVGs and PNGs, and the screen renders) is a token in `tokens/tokens.json`, listed below. The one exception is the SpecterRealm mark itself, which is supplied artwork and is never recoloured.

`glyph-tier-2` is an icon-only colour: the middle bar of the app icon and glyph. In dark it equals `tier-2`. In light, `tier-2` (#d6a21e) is only 2.0:1 on the paper ground, and at 16 px the bar has no label, so it uses a darker brass, #a97d10 (3.3:1). It is not used in the interface.

| Token | Dark | Light | Use |
|---|---|---|---|
| `surface-000` | `#161618` | `#f3f0ea` | Page ground behind panels; the app frame and the landing page background. |
| `surface-100` | `#1d1d20` | `#fbfaf7` | Panels, tables, cards and the side panel. The default ground for all text tokens. |
| `surface-200` | `#26262a` | `#f0ece5` | Raised or hovered rows, table header band, toolbar wells. |
| `surface-300` | `#303035` | `#e6e0d6` | Selected row, pressed tab, input wells, the dragging placeholder. |
| `line` | `#34343a` | `#e0dbd1` | Hairline dividers between rows and panels. Decorative only, never the only edge of a control. |
| `line-strong` | `#4a4a52` | `#cbc4b7` | Table header rule, column dividers on the tier board. |
| `line-control` | `#7a7a83` | `#8a8479` | Borders of inputs, secondary buttons and checkboxes: 3:1 on surface-000 to surface-200 in both themes. |
| `ink` | `#ece7df` | `#1e1e20` | Body copy, item names, headings on surface-000 to surface-300. |
| `ink-muted` | `#b0aba2` | `#57534c` | Secondary text: column headers, reasons, metadata, on surface-000 to surface-300. |
| `ink-subtle` | `#928e86` | `#6a665e` | Tertiary text: counts, timestamps, placeholder text, on surface-000 to surface-200 (not on surface-300). |
| `primary` | `#5cc2b3` | `#1b6e65` | Verdigris, from the staff crystal. The one action colour: primary buttons, links, selected tab underline, the selected tree node outline. Also text on surface-000 to surface-200. |
| `primary-hover` | `#7fd4c7` | `#14574f` | Hover and pressed fill of primary buttons. |
| `on-primary` | `#0d2622` | `#ffffff` | Text and icons on primary and primary-hover fills. |
| `primary-soft` | `#183531` | `#d9eeea` | Selected-row wash and the tier-board drop target. primary text stays legible on it. |
| `secondary` | `#d6905e` | `#94502a` | Copper, from the gears. Brand warmth: the SPECTERREALM overline, marketing accents, the change-file "edited" marker. Not for status. Also text on surface-000 to surface-200. |
| `on-secondary` | `#2a160a` | `#ffffff` | Text on a secondary fill. |
| `secondary-soft` | `#3a2619` | `#f4e3d6` | Copper wash behind edited or pinned items; secondary text stays legible on it. |
| `focus` | `#8fe6d8` | `#0f5c54` | Focus ring: 2px solid, 2px offset, on every interactive element; 3:1 or more on every surface. |
| `pass` | `#6db3ee` | `#0b5fa0` | Pass status, blue so it never relies on a red/green split. Always paired with the circle-check icon and the word "Pass". |
| `pass-soft` | `#13283a` | `#dde9f5` | Wash behind a pass chip; pass text on it holds 4.5:1. |
| `warn` | `#f0c04a` | `#835600` | Warn status. Always with the triangle icon and the word "Warn". |
| `warn-soft` | `#33290f` | `#faefd0` | Wash behind a warn chip. |
| `fail` | `#ff8f5a` | `#b23d0a` | Fail status, vermillion (orange-leaning, opposite pass on the blue/orange axis). Always with the square-cross icon and the word "Fail". |
| `fail-soft` | `#3b1d12` | `#f9dfd2` | Wash behind a fail chip and a failing row. |
| `info` | `#b9b2ec` | `#5847a8` | Info status: notes that need no action. Always with the diamond icon and the word "Info". |
| `info-soft` | `#25223d` | `#e8e5f7` | Wash behind an info chip. |
| `tier-0` | `#8a6748` | `#6b4a2e` | T0 Survive. Loam. Fill of the T0 badge, column head and node chip; always shown with its label. |
| `tier-1` | `#e08a4c` | `#a8551c` | T1 Gather and settle. Copper ore. |
| `tier-2` | `#ecc650` | `#d6a21e` | T2 Established. Brass. In light, its badge carries the 1px tier-edge inset because it sits under 3:1 on paper. |
| `tier-3` | `#6f9c3e` | `#41702a` | T3 Basic automation. Moss. |
| `tier-4` | `#52c4b2` | `#1a7f74` | T4 The pack's first real automation. Verdigris, the brand colour, marks the turning point. |
| `tier-5` | `#6f8fe8` | `#3a5fc0` | T5 Mid game. Cobalt. |
| `tier-6` | `#cfaaf7` | `#5b2d8f` | T6 End game. Ether, the spectral end of the scale. |
| `on-tier-0` | `#ffffff` | `#ffffff` | Label text on tier-0. |
| `on-tier-1` | `#141416` | `#ffffff` | Label text on tier-1. |
| `on-tier-2` | `#141416` | `#141416` | Label text on tier-2. |
| `on-tier-3` | `#141416` | `#ffffff` | Label text on tier-3. |
| `on-tier-4` | `#141416` | `#ffffff` | Label text on tier-4. |
| `on-tier-5` | `#141416` | `#ffffff` | Label text on tier-5. |
| `on-tier-6` | `#141416` | `#ffffff` | Label text on tier-6. |
| `tier-edge` | `#00000000` | `#0000002e` | Inset 1px edge on tier fills so light fills (tier-2) hold their shape on paper. Transparent in dark. |
| `glyph-tier-2` | `#ecc650` | `#a97d10` | App icon and app glyph only: the middle (T2) bar. In dark it equals tier-2. In light it is a darker brass than tier-2 (#d6a21e, 2.0:1 on paper) because at 16px the bar sits straight on surface-000 with no label and must hold 3:1; #a97d10 gives 3.3:1. Never use it in the interface. |

Every text pair named in a usage note meets 4.5:1 in both themes; control borders, the focus ring and the icon bars meet 3:1. Status colours sit on a blue and orange axis and always carry their own icon shape and word. Tier colours were checked for separation under deuteranopia, protanopia and tritanopia simulation and always show their T0 to T6 label.

### Shadows

| Token | Dark | Light | Use |
|---|---|---|---|
| `shadow-drag` | `0 8px 24px rgba(0,0,0,0.55)` | `0 8px 24px rgba(40,30,20,0.18)` | The item card while it is being dragged. The only elevated object in the app. |
| `shadow-panel` | `0 1px 0 rgba(255,255,255,0.03)` | `0 1px 2px rgba(40,30,20,0.06)` | Panels and the side panel; near-flat, edges come from line tokens. |

## Type
- UI: **IBM Plex Sans** 400, 500, 600, 700. Ids, file names and numbers: **IBM Plex Mono** 400, 500, 600. Both are under the SIL Open Font License 1.1 (`fonts/OFL.txt`).

| Style | Family | Size / line | Weight | Use |
|---|---|---|---|---|
| `display` | sans | 48px / 52px | 600 | Landing hero headline only. |
| `title-1` | sans | 28px / 34px | 600 | Screen titles, landing section heads. |
| `title-2` | sans | 18px / 24px | 600 | Side panel item name, card group heads. |
| `title-3` | sans | 15px / 20px | 600 | Tier column heads, panel section heads. |
| `body` | sans | 14px / 20px | 400 | Default UI text, reasons, descriptions. |
| `body-sm` | sans | 13px / 18px | 400 | Dense table cells, card metadata. |
| `label` | sans | 12px / 16px | 600 | Buttons (sm), status chips, tier badges, tab labels at 13px. |
| `overline` | sans | 11px / 14px | 600 | Uppercase section labels and table column heads. |
| `id` | mono | 13px / 18px | 400 | Item, block, recipe and quest ids anywhere they appear. |
| `id-sm` | mono | 12px / 16px | 400 | Ids under an item name on cards and tree nodes. |
| `id-strong` | mono | 13px / 18px | 500 | File names and the id that is the subject of a row. |
| `code` | mono | 13px / 20px | 400 | Change-file and report excerpts. |

## Spacing, radius, size
- Spacing on a 4px grid: 4, 8, 12, 16, 24, 32, 48, 64.
- Radius: 2 (badges, chips), 4 (controls, nodes, cards), 6 (panels, tables), 10 (landing only).
- Row and control height 32px; small controls 24px; side panel 360px.

## Every file in this package

| File | What it is |
|---|---|
| `BRAND-NOTE.md` | This note. |
| `app-icons/app-glyph-dark.svg` | Source for the dark 32 and 16 px glyph. |
| `app-icons/app-glyph-light.svg` | Source for the light 32 and 16 px glyph. |
| `app-icons/app-icon-dark-128.png` | App icon, dark, 128 px (mark plus tier-step badge). |
| `app-icons/app-icon-dark-16.png` | App icon, dark, 16 px (tier-step glyph). |
| `app-icons/app-icon-dark-32.png` | App icon, dark, 32 px (tier-step glyph). |
| `app-icons/app-icon-dark-512.png` | App icon, dark, 512 px (mark plus tier-step badge). |
| `app-icons/app-icon-dark.svg` | Source for the dark 512 and 128 px icons (mark embedded). |
| `app-icons/app-icon-light-128.png` | App icon, light, 128 px (mark plus tier-step badge). |
| `app-icons/app-icon-light-16.png` | App icon, light, 16 px (tier-step glyph). |
| `app-icons/app-icon-light-32.png` | App icon, light, 32 px (tier-step glyph). |
| `app-icons/app-icon-light-512.png` | App icon, light, 512 px (mark plus tier-step badge). |
| `app-icons/app-icon-light.svg` | Source for the light 512 and 128 px icons (mark embedded). |
| `fonts/IBMPlexMono-400.woff2` | IBM Plex Mono weight 400, latin subset, woff2. |
| `fonts/IBMPlexMono-500.woff2` | IBM Plex Mono weight 500, latin subset, woff2. |
| `fonts/IBMPlexMono-600.woff2` | IBM Plex Mono weight 600, latin subset, woff2. |
| `fonts/IBMPlexSans-400.woff2` | IBM Plex Sans weight 400, latin subset, woff2. |
| `fonts/IBMPlexSans-500.woff2` | IBM Plex Sans weight 500, latin subset, woff2. |
| `fonts/IBMPlexSans-600.woff2` | IBM Plex Sans weight 600, latin subset, woff2. |
| `fonts/IBMPlexSans-700.woff2` | IBM Plex Sans weight 700, latin subset, woff2. |
| `fonts/OFL.txt` | SIL Open Font License 1.1 for IBM Plex Sans and IBM Plex Mono. |
| `logos/lockup-horizontal-dark.png` | Horizontal lockup, 640×160, for dark grounds, PNG at 2x. |
| `logos/lockup-horizontal-dark.svg` | Horizontal lockup, 640×160, for dark grounds, self-contained SVG (mark and fonts embedded). |
| `logos/lockup-horizontal-light.png` | Horizontal lockup, 640×160, for light grounds, PNG at 2x. |
| `logos/lockup-horizontal-light.svg` | Horizontal lockup, 640×160, for light grounds, self-contained SVG (mark and fonts embedded). |
| `logos/lockup-stacked-dark.png` | Stacked lockup, 360×352, for dark grounds, PNG at 2x. |
| `logos/lockup-stacked-dark.svg` | Stacked lockup, 360×352, for dark grounds, self-contained SVG (mark and fonts embedded). |
| `logos/lockup-stacked-light.png` | Stacked lockup, 360×352, for light grounds, PNG at 2x. |
| `logos/lockup-stacked-light.svg` | Stacked lockup, 360×352, for light grounds, self-contained SVG (mark and fonts embedded). |
| `logos/specterrealm-disc-512.png` | The mark cropped to its ring, transparent outside, 512 px. |
| `logos/specterrealm-mark-512.png` | The parent SpecterRealm mark as supplied, 512 px. |
| `screens/Cover-dark.png` | Cover, dark theme, PNG at 2x. |
| `screens/Cover-light.png` | Cover, light theme, PNG at 2x. |
| `screens/LandingPage-dark.png` | Landing hero and features, dark theme, PNG at 2x. |
| `screens/LandingPage-light.png` | Landing hero and features, light theme, PNG at 2x. |
| `screens/Logo-dark.png` | Logo and icon sheet, dark theme, PNG at 2x. |
| `screens/Logo-light.png` | Logo and icon sheet, light theme, PNG at 2x. |
| `screens/QuestReportScreen-dark.png` | Quest check report, dark theme, PNG at 2x. |
| `screens/QuestReportScreen-light.png` | Quest check report, light theme, PNG at 2x. |
| `screens/RecipeTreeScreen-dark.png` | Recipe tree, dark theme, PNG at 2x. |
| `screens/RecipeTreeScreen-light.png` | Recipe tree, light theme, PNG at 2x. |
| `screens/TierBoardScreen-dark.png` | Tier board, dark theme, PNG at 2x. |
| `screens/TierBoardScreen-light.png` | Tier board, light theme, PNG at 2x. |
| `tokens/bundle.css` | Component classes (pf-*). Needs only tokens.css loaded before it. |
| `tokens/tokens.css` | CSS custom properties for every token in tokens.json: dark on :root, light under [data-theme="light"], plus --font-sans, --font-mono, the type style classes and @font-face rules pointing at ../fonts/. |
| `tokens/tokens.json` | Every token with its value per theme and a usage note. The source of truth. |
