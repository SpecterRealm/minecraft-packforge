# Icon request 2 for Claude Design: the Recipe editor rail

Paste everything below the line into Claude Design, and attach the current brand package (`brand/`), especially
`BRAND-NOTE.md`, `tokens/tokens.json`, `icons/contact-sheet.png` and a few of the mono icons it already made
(`icons/mono/recipes.svg`, `icons/mono/quest-map.svg`, `icons/mono/items.svg`).

---

You made the Pack Forge icon set (attached, with its contact sheet). It is now in the app: section tiles on the rail
heads and mono icons on the rail links. Three rail links in the Recipe editor section have no icon yet, so they sit
next to "Recipe builder" (which uses your `recipes` crafting-grid icon) looking unfinished.

Please add these three to the set, drawn exactly like the rest: same 24 px grid, flat filled shapes, small corner
radii, bars at least 2 px (most 2.4 to 2.8), no gradients, no outline-plus-fill, ink coverage in the set's 15 to 43%
range, and no copies of any company's logo or of Mojang's art.

| Name | What the page is | Ideas (pick what reads best at 16 px) |
|---|---|---|
| `tags` | Item tags: named groups of items that recipes accept as "any of these" (for example every kind of plank). The page lists each tag and the items in it. | a tag/label shape with a hole; or a `#` on a small card, since tags are written `#c:planks` |
| `mapping` | A worklist of items nobody has said how to get yet, most useful first; the author fixes each by saying where it comes from. | a route between two points with an unknown middle; or a checklist with a question mark |
| `loot` | Where items drop: mobs, blocks, chests, fishing. | an open chest; or a small sack; keep it distinct from `section-modpack` (the crate) |

Mono only: these are rail links, so no tiles are needed. If a tile is easy, add `-dark` and `-light` tiles with the
`tier-1` fill, the same as `section-recipes`.

## Delivery

- `icons/mono/tags.svg`, `icons/mono/mapping.svg`, `icons/mono/loot.svg` (`currentColor`, 24 px viewBox).
- An updated contact sheet with the three in the rail-links row, in both themes at 16, 20 and 32 px.
- New rows for the icon tables and the file table in `BRAND-NOTE.md`.
