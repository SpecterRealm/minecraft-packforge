# Icon request 3 for Claude Design: Reports

Paste everything below the line into Claude Design, and attach the brand package (`brand/`), especially
`BRAND-NOTE.md`, `tokens/tokens.json`, `icons/contact-sheet.png` and a few mono icons (`icons/mono/health.svg`,
`icons/mono/tier-check.svg`, `icons/mono/tags.svg`).

---

Pack Forge has a new top-level section, **Reports**: lists of what is missing in a pack (items with no tags, no
category or no picture; mods with no category, no tags of their own or no library data). Each row links to the page
where it is fixed. It borrows the `health` icon for now.

Please add, drawn exactly like the rest of the set (24 px grid, flat filled shapes, small corner radii, bars at least
2 px, no gradients, ink coverage 15 to 43%, no copies of any company's logo or Mojang's art):

| Name | What it is | Ideas |
|---|---|---|
| `section-reports` | Section tile for the Reports rail head (`-dark` and `-light`, like `section-recipes`) | a clipboard with a checklist; or a page with a magnifier |
| `reports` | Mono rail/nav icon | the same idea as the tile, simplified for 16 px |
| `report-items` | A report about items | the `items` icon with a small question mark |
| `report-mods` | A report about mods | the `pack-mods` icon with a small question mark |

## Delivery

- `icons/mono/{reports,report-items,report-mods}.svg` (`currentColor`, 24 px viewBox).
- `icons/tile/section-reports-dark.svg`, `icons/tile/section-reports-light.svg`.
- An updated contact sheet and new rows for `BRAND-NOTE.md`.
