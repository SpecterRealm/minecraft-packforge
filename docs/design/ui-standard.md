# Pack Forge UI standard

Reuse these patterns on every page so the site feels familiar and people know where to look.
The upgrade check (`loadUpgrade` in `static/index.html`) is the reference page for all of them; the quest list (`qlRender`, `qlTile`) uses the same card list for quests.

## Page layout

- **Title, then one summary line.** Facts about the thing go in one quiet line under the title, not in big cards
  (for example: "This pack: Minecraft 1.21.1 · NeoForge · 339 mods · checked 2026-12-16").
- **One job per tab.** When a page does two kinds of work, split them into top tabs (`mp-tabs`/`mp-tab`). The common
  job is the first tab and opens by default.
- **Lead with the answer.** Show the one result most people want (for example, the most compatible version). Put the
  full set behind a checkbox ("Show every newer version").
- **Sub-tabs for the parts of a result.** Each sub-tab carries its count ("Come along 125").
- **Short pages.** Page long lists instead of making people scroll.

## Card lists

Lists of mods (and later items, quests, chapters) use the Mods page card, `modTile(m, {pills, stats})`:

- the logo, or two letters when there is none;
- the name and Minecraft version;
- pills for category, theme, warnings, and a page-specific pill (such as the mod's role);
- one stats line that the page can replace (such as `have → new` for an update).

Each card opens the thing's own page. Anything that looks clickable is clickable.

Build these lists with `cardList(id, items, tile, {what, key})`. It gives every list:

- **A search box scoped to the list.** The placeholder names what it searches ("Search the 125 mods that come
  along"). Results filter as you type, and the box suggests names (a `datalist`). Every word must match the item's
  name, id, or other text from `key` (role, categories).
- **‹ page x of n ›** above and below the list. Paging wraps: › on the last page goes to the first, and ‹ on the
  first page goes to the last.
- A count, shown as "n of total" while searching.
- Lists sorted A to Z unless the order is the point.

Only the list redraws on search or page, so the search box keeps focus.

## Menu

- The left rail leads with the pack's structure: **Ages, Chapters, Quests**, each with sub-links.
- The pack's mods come next.
- Then a **Reports** label above Health, Upgrade check and Export.

## Forms

- **One form, no wizard steps.** The first field is a drop-down for the kind of thing being made. The fields below it
  follow from that choice and change in place when it changes. Fields already typed, such as the title, are kept.
- A short line under the drop-down says what the picked kind does.
- Keep the dialog small (about 520 px wide). Save adds the entry at the bottom of its list, and Esc or Cancel closes
  the dialog.
- Inputs and drop-downs are dark, with a blue edge when focused. The quest builder's task and reward popup
  (`qbEdRender` in `static/questbuilder.js`) is the reference.
