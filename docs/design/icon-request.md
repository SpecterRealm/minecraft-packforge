# Icon request for Claude Design

Paste everything below the line into Claude Design, and attach the current brand package (`brand/`), especially `BRAND-NOTE.md`, `tokens/tokens.json`, `app-icons/app-glyph-dark.svg` and `screens/Logo-dark.png`.

---

Pack Forge is a web tool for building Minecraft modpacks. You made its brand package (attached): tokens, IBM Plex type, the tier-step app glyph and the lockups. The site now needs an icon set so every page looks like part of that package. At the moment the gaps are filled with plain letter tiles, for example a purple "M" for Mods and a green "M" for Minecraft, and those look out of place.

Please design the icon set below, in the same visual language as the app glyph (`app-glyph-dark.svg`): flat geometric shapes, small corner radii (1px at 32px), no gradients, no outlines-with-fills mix, chunky enough to feel at home next to Minecraft's blocky look without being pixel art.

## Rules for every icon

- Colours come from `tokens.json` only. Each icon comes in two forms:
  - **mono**: a single shape in `currentColor`, so it can take `ink`, `ink-muted` or `primary` from the page.
  - **tile**: the mono shape in `on-*` colour on a rounded square (radius 6 at 32px) filled with one token colour. These replace the letter tiles. Pick the fill per icon family as noted below, and give every tile a light and a dark version.
- Must read clearly at 16px, 20px and 32px. Draw on a 24px grid with 2px minimum strokes and gaps; check the 16px render.
- One visual weight across the whole set: put a row of 10 icons side by side and none should look heavier or lighter.
- Do not copy or imitate other companies' logos or Mojang's art: no creeper face, no grass block, no CurseForge, Modrinth, NeoForge, Forge, Fabric or Quilt marks. Where those are named below, draw a neutral glyph for the idea instead.
- Delivery: one SVG per icon per form (`icons/mono/<name>.svg`, `icons/tile/<name>-dark.svg`, `icons/tile/<name>-light.svg`), plus a single contact sheet PNG of all of them in both themes at 16, 20 and 32px, plus new rows for the file table in `BRAND-NOTE.md`.

## 1. Top sections (tile fill: one per section)

These sit at the top of each section's left rail, next to the section name.

| Name | What it stands for | Tile fill |
|---|---|---|
| `section-minecraft` | Plain Minecraft: its releases, loaders and built-in content | `tier-3` (moss) |
| `section-mods` | The library of every mod the tool knows | `tier-6` (ether) |
| `section-modpack` | The user's own modpack (used when a pack has no logo of its own) | `primary` |
| `section-recipes` | The recipe editor | `tier-1` (copper ore) |

## 2. Rail links (mono)

Each link in the left rails gets a small mono icon before its label.

Modpack rail: `overview`, `progression` (rising steps, a cousin of the app glyph), `tier-check`, `machines`, `compare`, `quests`, `quest-map`, `quest-list`, `pack-mods`, `overlap` (two shapes overlapping), `mod-impact`, `configs`, `key-bindings`, `health`, `log-issues`, `upgrade-check`, `export`.

Minecraft rail: `versions-and-loaders`, `in-the-game`.

Mod page rail: `mod-overview`, `mod-items`, `works-with`, `settings`, `links`.

Release page rail: `mojang-says` (release notes), `what-it-added`, `release-mods`, `release-modpacks`.

## 3. Kinds of game content (tile fill: tier colours, so the set looks like a family)

Used in the Minecraft rail ("In the game") and as the fallback picture on a thing's tile when it has no texture.

`mobs-and-entities`, `items`, `blocks`, `biomes`, `structures`, `enchantments`, `effects`, `potions`, `armor-trims`, `trim-materials`, `paintings`, `music-discs`, `banner-patterns`, `instruments`, `wolf-variants`, `recipes`, `advancements`.

## 4. Mod loaders (tile)

Used on the "Ways to play" cards and the loader badges in the versions table. Today they are letter tiles (V, NF, Fo, Fa, Q). Neutral glyphs, not the projects' logos.

| Name | Idea to draw | Tile fill |
|---|---|---|
| `loader-vanilla` | the plain game, nothing added | `tier-0` |
| `loader-neoforge` | a newer anvil-and-hammer idea, distinct from Forge | `tier-1` |
| `loader-forge` | anvil | `tier-2` |
| `loader-fabric` | woven cloth or thread | `tier-5` |
| `loader-quilt` | a quilted square patch | `tier-6` |

## 5. Mod categories (tile)

On mod cards and in the Mods filters. One icon per category; similar categories share a tile colour.

Technology, Automation, Energy, Processing, Player Transport (all `tier-1`); Farming, Genetics (`tier-3`); Magic (`tier-6`); Armor, Tools and Weapons (`fail`); Storage (`pass`); Resource, Ores (`tier-4`); World, Biomes, Dimensions, Structures (`tier-3`); Mobs (`tier-2`); Food (`tier-2`); Decoration (`secondary`); Redstone (`fail`); Adventure and RPG (`tier-5`); Add-ons, API and library (`line-control`).

Names: `cat-technology`, `cat-automation`, `cat-energy`, `cat-processing`, `cat-transport`, `cat-farming`, `cat-genetics`, `cat-magic`, `cat-armor`, `cat-storage`, `cat-resource`, `cat-ores`, `cat-world`, `cat-biomes`, `cat-dimensions`, `cat-structures`, `cat-mobs`, `cat-food`, `cat-decoration`, `cat-redstone`, `cat-adventure`, `cat-addons`.

## 6. Placeholders (tile)

| Name | Where |
|---|---|
| `mod-placeholder` | A mod card or mod page when the mod has no logo. Must not look like an error. |
| `pack-placeholder` | A modpack with no logo. |
| `thing-placeholder` | An item, block or mob tile with no texture. |

## 7. Small UI glyphs (mono)

These replace text symbols the site uses today, so they line up with the type.

| Name | Replaces |
|---|---|
| `status-pass`, `status-warn`, `status-fail`, `status-info` | The circle-check, triangle, square-cross and diamond named in the brand note; please draw them if they do not exist yet. |
| `in-your-pack` | ★ "in your pack" |
| `vanilla` | ⛏ "comes from plain Minecraft" |
| `external-link` | ↗ on links that leave the site |
| `back` | ← back links |
| `next`, `previous` | → and ← in pagers |
| `first`, `last` | «  and » in pagers |
| `edit` | ✎ |
| `remove` | ✕ |
| `power` | ⚡ power and energy use |
| `info` | ⓘ |
| `link-curseforge`, `link-modrinth`, `link-website`, `link-source`, `link-discord` | Neutral glyphs for a mod's links: a download page, a second download page, a globe, code brackets, a chat bubble. Not those services' logos. |
| `chevron-down`, `chevron-right` | ▾ ▸ on menus and folding sections |

## What to send back

1. The SVGs in the folders above.
2. The contact sheet PNG (both themes, three sizes).
3. Any new tokens you needed, added to `tokens.json` with a usage note, and the updated `BRAND-NOTE.md` file table.
4. A short note on anything you could not make legible at 16px, with the size you would use instead.
