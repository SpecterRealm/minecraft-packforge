# SpecterRealm Pack Forge: brand note

"Pack Forge" is a working name. To rename: edit the one `<text>` element holding the name in each lockup SVG under `logos/`, then re-export the PNGs from those SVGs (for example `rsvg-convert -w 1280 lockup-horizontal-dark.svg -o lockup-horizontal-dark.png`). The SVGs carry the mark and the IBM Plex fonts embedded, so they render the same anywhere.

## Using it
Load `tokens/tokens.css`, then `tokens/bundle.css`. Nothing else is needed: tokens.css defines every custom property bundle.css uses and loads the fonts from `fonts/` by relative path, so keep the `tokens/` and `fonts/` folders side by side. Dark is the default; set `data-theme="light"` on `<html>` (or any container) for light.

## Colour: every colour is a token
Every colour used anywhere in this package (tokens.css, bundle.css, the lockup, app icon and icon SVGs and PNGs, and the screen renders) is a token in `tokens/tokens.json`, listed below. The one exception is the SpecterRealm mark itself, which is supplied artwork and is never recoloured.

`glyph-tier-2` is an icon-only colour: the middle bar of the app icon and glyph. In dark it equals `tier-2`. In light, `tier-2` (#d6a21e) is only 2.0:1 on the paper ground, and at 16 px the bar has no label, so it uses a darker brass, #a97d10 (3.3:1). It is not used in the interface.

`on-pass`, `on-fail` and `on-line-control` are icon-only colours added for the icon tiles that sit on `pass`, `fail` and `line-control` fills. They are not for text.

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
| `on-pass` | `#141416` | `#ffffff` | Glyph on a pass fill: the Storage category icon tile. Icons only. |
| `on-fail` | `#141416` | `#ffffff` | Glyph on a fail fill: the Armor, tools and weapons and Redstone category icon tiles. Icons only; fail stays a status colour everywhere else. |
| `on-line-control` | `#141416` | `#141416` | Glyph on a line-control fill: the Add-ons, API and library category icon tile. Icons only, never text: 4.3:1 in dark, above the 3:1 needed for graphics. |
| `glyph-tier-2` | `#ecc650` | `#a97d10` | App icon and app glyph only: the middle (T2) bar. In dark it equals tier-2. In light it is a darker brass than tier-2 (#d6a21e, 2.0:1 on paper) because at 16px the bar sits straight on surface-000 with no label and must hold 3:1; #a97d10 gives 3.3:1. Never use it in the interface. |

Every text pair named in a usage note meets 4.5:1 in both themes; control borders, the focus ring and icon glyphs meet 3:1. Status colours sit on a blue and orange axis and always carry their own icon shape and word. Tier colours were checked for separation under deuteranopia, protanopia and tritanopia simulation and always show their T0 to T6 label.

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

## Icons
- Drawn on a 24 px grid in the app glyph's language: flat geometric shapes, filled, small corner radii, bars at least 2 px wide (most at 2.4 to 2.8), no gradients and no outline-plus-fill shapes. They are not copies of any company's logo or of Mojang's art.
- **Mono** (`icons/mono/<name>.svg`): every icon, one colour, `currentColor`. Give it `ink`, `ink-muted` or `primary` from the page. Inline the SVG, or use it as a CSS mask, for `currentColor` to apply.
- **Tile** (`icons/tile/<name>-dark.svg`, `-light.svg`): the mono glyph at 20/24 scale, centred on a 32 px rounded square (radius 6) filled with one token, the glyph in that fill's `on-` token. Placeholders use `surface-300` with an `ink-muted` glyph so they read as empty, not as errors.
- One weight across the set: ink coverage on the 24 px grid runs 15 to 43% (median 30%), apart from the solid status badges (40 to 51%, solid by design so they hold their shape inside text) and the single-stroke chevrons and arrows (8 to 15%, drawn with the same 2.6 px bar as everything else).
- Shared drawings, where the meaning is the same: `section-minecraft`, `loader-vanilla` and `vanilla` (pickaxe); `section-mods`, `pack-mods`, `release-mods` and `mod-placeholder` (puzzle piece); `section-modpack`, `release-modpacks` and `pack-placeholder` (crate); `section-recipes` and `recipes` (crafting grid); `items` and `mod-items` (gem); `blocks` and `thing-placeholder` (cube); `biomes` and `cat-biomes`; `structures` and `cat-structures`; `mobs-and-entities` and `cat-mobs`; `cat-energy` and `power` (bolt).

| Tile family | Icons (fill token) |
|---|---|
| Top section | `section-minecraft` (tier-3), `section-mods` (tier-6), `section-modpack` (primary), `section-recipes` (tier-1) |
| Game content kind | `mobs-and-entities` (tier-2), `items` (tier-1), `blocks` (tier-0), `biomes` (tier-3), `structures` (tier-0), `enchantments` (tier-6), `effects` (tier-4), `potions` (tier-5), `armor-trims` (tier-4), `trim-materials` (tier-2), `paintings` (tier-1), `music-discs` (tier-5), `banner-patterns` (tier-6), `instruments` (tier-2), `wolf-variants` (tier-1), `recipes` (tier-1), `advancements` (tier-4) |
| Mod loader | `loader-vanilla` (tier-0), `loader-neoforge` (tier-1), `loader-forge` (tier-2), `loader-fabric` (tier-5), `loader-quilt` (tier-6) |
| Mod category | `cat-technology` (tier-1), `cat-automation` (tier-1), `cat-energy` (tier-1), `cat-processing` (tier-1), `cat-transport` (tier-1), `cat-farming` (tier-3), `cat-genetics` (tier-3), `cat-magic` (tier-6), `cat-armor` (fail), `cat-storage` (pass), `cat-resource` (tier-4), `cat-ores` (tier-4), `cat-world` (tier-3), `cat-biomes` (tier-3), `cat-dimensions` (tier-3), `cat-structures` (tier-3), `cat-mobs` (tier-2), `cat-food` (tier-2), `cat-decoration` (secondary), `cat-redstone` (fail), `cat-adventure` (tier-5), `cat-addons` (line-control) |
| Placeholder | `mod-placeholder` (surface-300), `pack-placeholder` (surface-300), `thing-placeholder` (surface-300) |

| Mono family | Icons |
|---|---|
| Rail link | `overview`, `tags`, `mapping`, `loot`, `progression`, `tier-check`, `machines`, `compare`, `quests`, `quest-map`, `quest-list`, `pack-mods`, `overlap`, `mod-impact`, `configs`, `key-bindings`, `health`, `log-issues`, `upgrade-check`, `export`, `versions-and-loaders`, `in-the-game`, `mod-overview`, `mod-items`, `works-with`, `settings`, `links`, `mojang-says`, `what-it-added`, `release-mods`, `release-modpacks` |
| UI glyph | `status-pass`, `status-warn`, `status-fail`, `status-info`, `in-your-pack`, `vanilla`, `external-link`, `back`, `next`, `previous`, `first`, `last`, `edit`, `remove`, `power`, `info`, `link-curseforge`, `link-modrinth`, `link-website`, `link-source`, `link-discord`, `chevron-down`, `chevron-right` |

### Size limits found at 16 px
Checked on the contact sheet at true pixel size.
- **Mono at 16 px:** all read by silhouette. These lose their inner detail and are better at 20 px where there is room: `works-with`, `links`, `mojang-says`, `key-bindings`, `cat-genetics`, `cat-technology`, `cat-storage`, `loader-fabric`, `advancements`.
- **Tiles:** use 20 px or larger. At 16 px the glyph is only about 13 px across and the detail goes, so a 16 px slot should use the mono icon instead. Tiles hold well at 20 and 32 px.

## Every file in this package (251 files)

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
| `icons/contact-sheet.png` | Every icon in both themes at true 16, 20 and 32 px: mono in ink, then the tile. |
| `icons/mono/advancements.svg` | Game content kind, mono, currentColor, 24 px grid. |
| `icons/mono/armor-trims.svg` | Game content kind, mono, currentColor, 24 px grid. |
| `icons/mono/back.svg` | UI glyph, mono, currentColor, 24 px grid. |
| `icons/mono/banner-patterns.svg` | Game content kind, mono, currentColor, 24 px grid. |
| `icons/mono/biomes.svg` | Game content kind, mono, currentColor, 24 px grid. |
| `icons/mono/blocks.svg` | Game content kind, mono, currentColor, 24 px grid. |
| `icons/mono/cat-addons.svg` | Mod category, mono, currentColor, 24 px grid. |
| `icons/mono/cat-adventure.svg` | Mod category, mono, currentColor, 24 px grid. |
| `icons/mono/cat-armor.svg` | Mod category, mono, currentColor, 24 px grid. |
| `icons/mono/cat-automation.svg` | Mod category, mono, currentColor, 24 px grid. |
| `icons/mono/cat-biomes.svg` | Mod category, mono, currentColor, 24 px grid. |
| `icons/mono/cat-decoration.svg` | Mod category, mono, currentColor, 24 px grid. |
| `icons/mono/cat-dimensions.svg` | Mod category, mono, currentColor, 24 px grid. |
| `icons/mono/cat-energy.svg` | Mod category, mono, currentColor, 24 px grid. |
| `icons/mono/cat-farming.svg` | Mod category, mono, currentColor, 24 px grid. |
| `icons/mono/cat-food.svg` | Mod category, mono, currentColor, 24 px grid. |
| `icons/mono/cat-genetics.svg` | Mod category, mono, currentColor, 24 px grid. |
| `icons/mono/cat-magic.svg` | Mod category, mono, currentColor, 24 px grid. |
| `icons/mono/cat-mobs.svg` | Mod category, mono, currentColor, 24 px grid. |
| `icons/mono/cat-ores.svg` | Mod category, mono, currentColor, 24 px grid. |
| `icons/mono/cat-processing.svg` | Mod category, mono, currentColor, 24 px grid. |
| `icons/mono/cat-redstone.svg` | Mod category, mono, currentColor, 24 px grid. |
| `icons/mono/cat-resource.svg` | Mod category, mono, currentColor, 24 px grid. |
| `icons/mono/cat-storage.svg` | Mod category, mono, currentColor, 24 px grid. |
| `icons/mono/cat-structures.svg` | Mod category, mono, currentColor, 24 px grid. |
| `icons/mono/cat-technology.svg` | Mod category, mono, currentColor, 24 px grid. |
| `icons/mono/cat-transport.svg` | Mod category, mono, currentColor, 24 px grid. |
| `icons/mono/cat-world.svg` | Mod category, mono, currentColor, 24 px grid. |
| `icons/mono/chevron-down.svg` | UI glyph, mono, currentColor, 24 px grid. |
| `icons/mono/chevron-right.svg` | UI glyph, mono, currentColor, 24 px grid. |
| `icons/mono/compare.svg` | Rail link, mono, currentColor, 24 px grid. |
| `icons/mono/configs.svg` | Rail link, mono, currentColor, 24 px grid. |
| `icons/mono/edit.svg` | UI glyph, mono, currentColor, 24 px grid. |
| `icons/mono/effects.svg` | Game content kind, mono, currentColor, 24 px grid. |
| `icons/mono/enchantments.svg` | Game content kind, mono, currentColor, 24 px grid. |
| `icons/mono/export.svg` | Rail link, mono, currentColor, 24 px grid. |
| `icons/mono/external-link.svg` | UI glyph, mono, currentColor, 24 px grid. |
| `icons/mono/first.svg` | UI glyph, mono, currentColor, 24 px grid. |
| `icons/mono/health.svg` | Rail link, mono, currentColor, 24 px grid. |
| `icons/mono/in-the-game.svg` | Rail link, mono, currentColor, 24 px grid. |
| `icons/mono/in-your-pack.svg` | UI glyph, mono, currentColor, 24 px grid. |
| `icons/mono/info.svg` | UI glyph, mono, currentColor, 24 px grid. |
| `icons/mono/instruments.svg` | Game content kind, mono, currentColor, 24 px grid. |
| `icons/mono/items.svg` | Game content kind, mono, currentColor, 24 px grid. |
| `icons/mono/key-bindings.svg` | Rail link, mono, currentColor, 24 px grid. |
| `icons/mono/last.svg` | UI glyph, mono, currentColor, 24 px grid. |
| `icons/mono/link-curseforge.svg` | UI glyph, mono, currentColor, 24 px grid. |
| `icons/mono/link-discord.svg` | UI glyph, mono, currentColor, 24 px grid. |
| `icons/mono/link-modrinth.svg` | UI glyph, mono, currentColor, 24 px grid. |
| `icons/mono/link-source.svg` | UI glyph, mono, currentColor, 24 px grid. |
| `icons/mono/link-website.svg` | UI glyph, mono, currentColor, 24 px grid. |
| `icons/mono/links.svg` | Rail link, mono, currentColor, 24 px grid. |
| `icons/mono/loader-fabric.svg` | Mod loader, mono, currentColor, 24 px grid. |
| `icons/mono/loader-forge.svg` | Mod loader, mono, currentColor, 24 px grid. |
| `icons/mono/loader-neoforge.svg` | Mod loader, mono, currentColor, 24 px grid. |
| `icons/mono/loader-quilt.svg` | Mod loader, mono, currentColor, 24 px grid. |
| `icons/mono/loader-vanilla.svg` | Mod loader, mono, currentColor, 24 px grid. |
| `icons/mono/log-issues.svg` | Rail link, mono, currentColor, 24 px grid. |
| `icons/mono/machines.svg` | Rail link, mono, currentColor, 24 px grid. |
| `icons/mono/mobs-and-entities.svg` | Game content kind, mono, currentColor, 24 px grid. |
| `icons/mono/mod-impact.svg` | Rail link, mono, currentColor, 24 px grid. |
| `icons/mono/mod-items.svg` | Rail link, mono, currentColor, 24 px grid. |
| `icons/mono/mod-overview.svg` | Rail link, mono, currentColor, 24 px grid. |
| `icons/mono/mod-placeholder.svg` | Placeholder, mono, currentColor, 24 px grid. |
| `icons/mono/mojang-says.svg` | Rail link, mono, currentColor, 24 px grid. |
| `icons/mono/music-discs.svg` | Game content kind, mono, currentColor, 24 px grid. |
| `icons/mono/next.svg` | UI glyph, mono, currentColor, 24 px grid. |
| `icons/mono/overlap.svg` | Rail link, mono, currentColor, 24 px grid. |
| `icons/mono/overview.svg` | Rail link, mono, currentColor, 24 px grid. |
| `icons/mono/pack-mods.svg` | Rail link, mono, currentColor, 24 px grid. |
| `icons/mono/pack-placeholder.svg` | Placeholder, mono, currentColor, 24 px grid. |
| `icons/mono/paintings.svg` | Game content kind, mono, currentColor, 24 px grid. |
| `icons/mono/potions.svg` | Game content kind, mono, currentColor, 24 px grid. |
| `icons/mono/power.svg` | UI glyph, mono, currentColor, 24 px grid. |
| `icons/mono/previous.svg` | UI glyph, mono, currentColor, 24 px grid. |
| `icons/mono/progression.svg` | Rail link, mono, currentColor, 24 px grid. |
| `icons/mono/quest-list.svg` | Rail link, mono, currentColor, 24 px grid. |
| `icons/mono/quest-map.svg` | Rail link, mono, currentColor, 24 px grid. |
| `icons/mono/quests.svg` | Rail link, mono, currentColor, 24 px grid. |
| `icons/mono/recipes.svg` | Game content kind, mono, currentColor, 24 px grid. |
| `icons/mono/release-modpacks.svg` | Rail link, mono, currentColor, 24 px grid. |
| `icons/mono/tags.svg` | Rail link (Tags), mono, currentColor, 24 px grid. A tilted tag with a hole. |
| `icons/mono/mapping.svg` | Rail link (Mapping), mono, currentColor, 24 px grid. Start node, dashed route, end node. |
| `icons/mono/loot.svg` | Rail link (Loot), mono, currentColor, 24 px grid. A tied sack, kept apart from the `section-modpack` crate. |
| `icons/mono/release-mods.svg` | Rail link, mono, currentColor, 24 px grid. |
| `icons/mono/remove.svg` | UI glyph, mono, currentColor, 24 px grid. |
| `icons/mono/section-minecraft.svg` | Top section, mono, currentColor, 24 px grid. |
| `icons/mono/section-modpack.svg` | Top section, mono, currentColor, 24 px grid. |
| `icons/mono/section-mods.svg` | Top section, mono, currentColor, 24 px grid. |
| `icons/mono/section-recipes.svg` | Top section, mono, currentColor, 24 px grid. |
| `icons/mono/settings.svg` | Rail link, mono, currentColor, 24 px grid. |
| `icons/mono/status-fail.svg` | UI glyph, mono, currentColor, 24 px grid. |
| `icons/mono/status-info.svg` | UI glyph, mono, currentColor, 24 px grid. |
| `icons/mono/status-pass.svg` | UI glyph, mono, currentColor, 24 px grid. |
| `icons/mono/status-warn.svg` | UI glyph, mono, currentColor, 24 px grid. |
| `icons/mono/structures.svg` | Game content kind, mono, currentColor, 24 px grid. |
| `icons/mono/thing-placeholder.svg` | Placeholder, mono, currentColor, 24 px grid. |
| `icons/mono/tier-check.svg` | Rail link, mono, currentColor, 24 px grid. |
| `icons/mono/trim-materials.svg` | Game content kind, mono, currentColor, 24 px grid. |
| `icons/mono/upgrade-check.svg` | Rail link, mono, currentColor, 24 px grid. |
| `icons/mono/vanilla.svg` | UI glyph, mono, currentColor, 24 px grid. |
| `icons/mono/versions-and-loaders.svg` | Rail link, mono, currentColor, 24 px grid. |
| `icons/mono/what-it-added.svg` | Rail link, mono, currentColor, 24 px grid. |
| `icons/mono/wolf-variants.svg` | Game content kind, mono, currentColor, 24 px grid. |
| `icons/mono/works-with.svg` | Rail link, mono, currentColor, 24 px grid. |
| `icons/tile/advancements-dark.svg` | Game content kind, tile, dark: `on-tier-4` on `tier-4`. |
| `icons/tile/advancements-light.svg` | Game content kind, tile, light: `on-tier-4` on `tier-4`. |
| `icons/tile/armor-trims-dark.svg` | Game content kind, tile, dark: `on-tier-4` on `tier-4`. |
| `icons/tile/armor-trims-light.svg` | Game content kind, tile, light: `on-tier-4` on `tier-4`. |
| `icons/tile/banner-patterns-dark.svg` | Game content kind, tile, dark: `on-tier-6` on `tier-6`. |
| `icons/tile/banner-patterns-light.svg` | Game content kind, tile, light: `on-tier-6` on `tier-6`. |
| `icons/tile/biomes-dark.svg` | Game content kind, tile, dark: `on-tier-3` on `tier-3`. |
| `icons/tile/biomes-light.svg` | Game content kind, tile, light: `on-tier-3` on `tier-3`. |
| `icons/tile/blocks-dark.svg` | Game content kind, tile, dark: `on-tier-0` on `tier-0`. |
| `icons/tile/blocks-light.svg` | Game content kind, tile, light: `on-tier-0` on `tier-0`. |
| `icons/tile/cat-addons-dark.svg` | Mod category, tile, dark: `on-line-control` on `line-control`. |
| `icons/tile/cat-addons-light.svg` | Mod category, tile, light: `on-line-control` on `line-control`. |
| `icons/tile/cat-adventure-dark.svg` | Mod category, tile, dark: `on-tier-5` on `tier-5`. |
| `icons/tile/cat-adventure-light.svg` | Mod category, tile, light: `on-tier-5` on `tier-5`. |
| `icons/tile/cat-armor-dark.svg` | Mod category, tile, dark: `on-fail` on `fail`. |
| `icons/tile/cat-armor-light.svg` | Mod category, tile, light: `on-fail` on `fail`. |
| `icons/tile/cat-automation-dark.svg` | Mod category, tile, dark: `on-tier-1` on `tier-1`. |
| `icons/tile/cat-automation-light.svg` | Mod category, tile, light: `on-tier-1` on `tier-1`. |
| `icons/tile/cat-biomes-dark.svg` | Mod category, tile, dark: `on-tier-3` on `tier-3`. |
| `icons/tile/cat-biomes-light.svg` | Mod category, tile, light: `on-tier-3` on `tier-3`. |
| `icons/tile/cat-decoration-dark.svg` | Mod category, tile, dark: `on-secondary` on `secondary`. |
| `icons/tile/cat-decoration-light.svg` | Mod category, tile, light: `on-secondary` on `secondary`. |
| `icons/tile/cat-dimensions-dark.svg` | Mod category, tile, dark: `on-tier-3` on `tier-3`. |
| `icons/tile/cat-dimensions-light.svg` | Mod category, tile, light: `on-tier-3` on `tier-3`. |
| `icons/tile/cat-energy-dark.svg` | Mod category, tile, dark: `on-tier-1` on `tier-1`. |
| `icons/tile/cat-energy-light.svg` | Mod category, tile, light: `on-tier-1` on `tier-1`. |
| `icons/tile/cat-farming-dark.svg` | Mod category, tile, dark: `on-tier-3` on `tier-3`. |
| `icons/tile/cat-farming-light.svg` | Mod category, tile, light: `on-tier-3` on `tier-3`. |
| `icons/tile/cat-food-dark.svg` | Mod category, tile, dark: `on-tier-2` on `tier-2`. |
| `icons/tile/cat-food-light.svg` | Mod category, tile, light: `on-tier-2` on `tier-2`. |
| `icons/tile/cat-genetics-dark.svg` | Mod category, tile, dark: `on-tier-3` on `tier-3`. |
| `icons/tile/cat-genetics-light.svg` | Mod category, tile, light: `on-tier-3` on `tier-3`. |
| `icons/tile/cat-magic-dark.svg` | Mod category, tile, dark: `on-tier-6` on `tier-6`. |
| `icons/tile/cat-magic-light.svg` | Mod category, tile, light: `on-tier-6` on `tier-6`. |
| `icons/tile/cat-mobs-dark.svg` | Mod category, tile, dark: `on-tier-2` on `tier-2`. |
| `icons/tile/cat-mobs-light.svg` | Mod category, tile, light: `on-tier-2` on `tier-2`. |
| `icons/tile/cat-ores-dark.svg` | Mod category, tile, dark: `on-tier-4` on `tier-4`. |
| `icons/tile/cat-ores-light.svg` | Mod category, tile, light: `on-tier-4` on `tier-4`. |
| `icons/tile/cat-processing-dark.svg` | Mod category, tile, dark: `on-tier-1` on `tier-1`. |
| `icons/tile/cat-processing-light.svg` | Mod category, tile, light: `on-tier-1` on `tier-1`. |
| `icons/tile/cat-redstone-dark.svg` | Mod category, tile, dark: `on-fail` on `fail`. |
| `icons/tile/cat-redstone-light.svg` | Mod category, tile, light: `on-fail` on `fail`. |
| `icons/tile/cat-resource-dark.svg` | Mod category, tile, dark: `on-tier-4` on `tier-4`. |
| `icons/tile/cat-resource-light.svg` | Mod category, tile, light: `on-tier-4` on `tier-4`. |
| `icons/tile/cat-storage-dark.svg` | Mod category, tile, dark: `on-pass` on `pass`. |
| `icons/tile/cat-storage-light.svg` | Mod category, tile, light: `on-pass` on `pass`. |
| `icons/tile/cat-structures-dark.svg` | Mod category, tile, dark: `on-tier-3` on `tier-3`. |
| `icons/tile/cat-structures-light.svg` | Mod category, tile, light: `on-tier-3` on `tier-3`. |
| `icons/tile/cat-technology-dark.svg` | Mod category, tile, dark: `on-tier-1` on `tier-1`. |
| `icons/tile/cat-technology-light.svg` | Mod category, tile, light: `on-tier-1` on `tier-1`. |
| `icons/tile/cat-transport-dark.svg` | Mod category, tile, dark: `on-tier-1` on `tier-1`. |
| `icons/tile/cat-transport-light.svg` | Mod category, tile, light: `on-tier-1` on `tier-1`. |
| `icons/tile/cat-world-dark.svg` | Mod category, tile, dark: `on-tier-3` on `tier-3`. |
| `icons/tile/cat-world-light.svg` | Mod category, tile, light: `on-tier-3` on `tier-3`. |
| `icons/tile/effects-dark.svg` | Game content kind, tile, dark: `on-tier-4` on `tier-4`. |
| `icons/tile/effects-light.svg` | Game content kind, tile, light: `on-tier-4` on `tier-4`. |
| `icons/tile/enchantments-dark.svg` | Game content kind, tile, dark: `on-tier-6` on `tier-6`. |
| `icons/tile/enchantments-light.svg` | Game content kind, tile, light: `on-tier-6` on `tier-6`. |
| `icons/tile/instruments-dark.svg` | Game content kind, tile, dark: `on-tier-2` on `tier-2`. |
| `icons/tile/instruments-light.svg` | Game content kind, tile, light: `on-tier-2` on `tier-2`. |
| `icons/tile/items-dark.svg` | Game content kind, tile, dark: `on-tier-1` on `tier-1`. |
| `icons/tile/items-light.svg` | Game content kind, tile, light: `on-tier-1` on `tier-1`. |
| `icons/tile/loader-fabric-dark.svg` | Mod loader, tile, dark: `on-tier-5` on `tier-5`. |
| `icons/tile/loader-fabric-light.svg` | Mod loader, tile, light: `on-tier-5` on `tier-5`. |
| `icons/tile/loader-forge-dark.svg` | Mod loader, tile, dark: `on-tier-2` on `tier-2`. |
| `icons/tile/loader-forge-light.svg` | Mod loader, tile, light: `on-tier-2` on `tier-2`. |
| `icons/tile/loader-neoforge-dark.svg` | Mod loader, tile, dark: `on-tier-1` on `tier-1`. |
| `icons/tile/loader-neoforge-light.svg` | Mod loader, tile, light: `on-tier-1` on `tier-1`. |
| `icons/tile/loader-quilt-dark.svg` | Mod loader, tile, dark: `on-tier-6` on `tier-6`. |
| `icons/tile/loader-quilt-light.svg` | Mod loader, tile, light: `on-tier-6` on `tier-6`. |
| `icons/tile/loader-vanilla-dark.svg` | Mod loader, tile, dark: `on-tier-0` on `tier-0`. |
| `icons/tile/loader-vanilla-light.svg` | Mod loader, tile, light: `on-tier-0` on `tier-0`. |
| `icons/tile/mobs-and-entities-dark.svg` | Game content kind, tile, dark: `on-tier-2` on `tier-2`. |
| `icons/tile/mobs-and-entities-light.svg` | Game content kind, tile, light: `on-tier-2` on `tier-2`. |
| `icons/tile/mod-placeholder-dark.svg` | Placeholder, tile, dark: `ink-muted` on `surface-300`. |
| `icons/tile/mod-placeholder-light.svg` | Placeholder, tile, light: `ink-muted` on `surface-300`. |
| `icons/tile/music-discs-dark.svg` | Game content kind, tile, dark: `on-tier-5` on `tier-5`. |
| `icons/tile/music-discs-light.svg` | Game content kind, tile, light: `on-tier-5` on `tier-5`. |
| `icons/tile/pack-placeholder-dark.svg` | Placeholder, tile, dark: `ink-muted` on `surface-300`. |
| `icons/tile/pack-placeholder-light.svg` | Placeholder, tile, light: `ink-muted` on `surface-300`. |
| `icons/tile/paintings-dark.svg` | Game content kind, tile, dark: `on-tier-1` on `tier-1`. |
| `icons/tile/paintings-light.svg` | Game content kind, tile, light: `on-tier-1` on `tier-1`. |
| `icons/tile/potions-dark.svg` | Game content kind, tile, dark: `on-tier-5` on `tier-5`. |
| `icons/tile/potions-light.svg` | Game content kind, tile, light: `on-tier-5` on `tier-5`. |
| `icons/tile/recipes-dark.svg` | Game content kind, tile, dark: `on-tier-1` on `tier-1`. |
| `icons/tile/recipes-light.svg` | Game content kind, tile, light: `on-tier-1` on `tier-1`. |
| `icons/tile/section-minecraft-dark.svg` | Top section, tile, dark: `on-tier-3` on `tier-3`. |
| `icons/tile/section-minecraft-light.svg` | Top section, tile, light: `on-tier-3` on `tier-3`. |
| `icons/tile/section-modpack-dark.svg` | Top section, tile, dark: `on-primary` on `primary`. |
| `icons/tile/section-modpack-light.svg` | Top section, tile, light: `on-primary` on `primary`. |
| `icons/tile/section-mods-dark.svg` | Top section, tile, dark: `on-tier-6` on `tier-6`. |
| `icons/tile/section-mods-light.svg` | Top section, tile, light: `on-tier-6` on `tier-6`. |
| `icons/tile/section-recipes-dark.svg` | Top section, tile, dark: `on-tier-1` on `tier-1`. |
| `icons/tile/section-recipes-light.svg` | Top section, tile, light: `on-tier-1` on `tier-1`. |
| `icons/tile/structures-dark.svg` | Game content kind, tile, dark: `on-tier-0` on `tier-0`. |
| `icons/tile/structures-light.svg` | Game content kind, tile, light: `on-tier-0` on `tier-0`. |
| `icons/tile/thing-placeholder-dark.svg` | Placeholder, tile, dark: `ink-muted` on `surface-300`. |
| `icons/tile/thing-placeholder-light.svg` | Placeholder, tile, light: `ink-muted` on `surface-300`. |
| `icons/tile/trim-materials-dark.svg` | Game content kind, tile, dark: `on-tier-2` on `tier-2`. |
| `icons/tile/trim-materials-light.svg` | Game content kind, tile, light: `on-tier-2` on `tier-2`. |
| `icons/tile/wolf-variants-dark.svg` | Game content kind, tile, dark: `on-tier-1` on `tier-1`. |
| `icons/tile/wolf-variants-light.svg` | Game content kind, tile, light: `on-tier-1` on `tier-1`. |
