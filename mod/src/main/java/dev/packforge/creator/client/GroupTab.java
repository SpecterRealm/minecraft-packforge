package dev.packforge.creator.client;

import dev.packforge.PackForge;
import dev.packforge.creator.CrateMenu;
import dev.packforge.creator.Groups;
import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.Font;
import net.minecraft.client.gui.GuiGraphics;
import net.minecraft.client.gui.components.AbstractWidget;
import net.minecraft.client.gui.components.Button;
import net.minecraft.client.gui.components.EditBox;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.Items;
import net.neoforged.fml.loading.FMLPaths;

import java.io.IOException;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;

/** Putting items into groups for the item list, and going through the groups there are. */
final class GroupTab {
    private static final int COLUMNS = 15, ROWS = 12, IN_COLUMNS = 8, IN_ROWS = 7, GRID_Y = 36, IN_Y = 95, SPLIT = 286, IN_X = 291,
        WIDTH = ItemsTab.WIDTH;

    private final Groups groups = new Groups(FMLPaths.CONFIGDIR.get());
    private final Font font;
    private final List<ItemStack> all = new ArrayList<>();
    private List<ItemStack> found = List.of();

    private List<AllGroups.Info> known = List.of();
    private final Map<String, List<AllGroups.Info>> grouped = new HashMap<>(); // item id to the groups that have it
    private Map<String, String> shown = Map.of(); // item id to the group made here that shows it
    private Set<String> done = Set.of();

    private AllGroups.Info viewing; // the saved group on the right, or null for a new one
    private final Set<String> items = new LinkedHashSet<>();
    private enum View {
        ALL("all items"), UNGROUPED("not in a group"), THIS("in this group");

        final String label;

        View(String label) { this.label = label; }
    }

    /** What a held mouse button does to each item it passes over. */
    private enum Paint { NONE, ADD, PICK, UNPICK }

    private final Set<String> picked = new LinkedHashSet<>(); // items of the group, marked to remove or split off
    private View view = View.ALL;
    private Paint paint = Paint.NONE;
    private int hidden; // matches left out for being in a group
    private boolean unsaved;
    private String warned = "", message = "";
    private int x, y, top, inTop;

    private final List<AbstractWidget> widgets = new ArrayList<>();
    private final Button choose, fresh, show, completed, save, delete, addAll, pickAll, remove, split, showHere;
    final EditBox name, search;
    final GroupList list;

    GroupTab(Font font) {
        this.font = font;
        BuiltInRegistries.ITEM.stream().filter(i -> i != Items.AIR).forEach(i -> all.add(new ItemStack(i)));
        list = new GroupList(font);
        search = new EditBox(font, 0, 0, WIDTH, 16, Component.literal("Search items"));
        search.setHint(Component.literal("Search items, e.g. stairs"));
        name = new EditBox(font, 0, 0, 144, 16, Component.literal("Group name"));
        name.setHint(Component.literal("Group name"));
        name.setMaxLength(40);
        name.setResponder(text -> {
            if (viewing != null && !text.equals(viewing.name())) unsaved = true;
        });
        choose = Button.builder(Component.empty(), b -> list.show(known, done)).size(144, 18).build();
        fresh = Button.builder(Component.literal("New group"), b -> chosen(null)).size(70, 16).build();
        show = Button.builder(Component.empty(), b -> {
            view = View.values()[(view.ordinal() + 1) % View.values().length];
            filter();
        }).size(272, 18).build();
        completed = Button.builder(Component.empty(), b -> toggleCompleted()).size(70, 16).build();
        save = Button.builder(Component.literal("Save"), b -> save(Set.of())).size(70, 18).build();
        delete = Button.builder(Component.literal("Delete"), b -> delete()).size(70, 18).build();
        addAll = Button.builder(Component.literal("Add all shown"), b -> {
            int before = items.size();
            found.forEach(s -> items.add(AllGroups.id(s)));
            changed("Added " + (items.size() - before) + ", not saved");
        }).size(135, 18).build();
        pickAll = Button.builder(Component.literal("Pick shown"), b -> pickShown()).size(135, 18).build();
        remove = Button.builder(Component.empty(), b -> removePicked()).size(70, 18).build();
        split = Button.builder(Component.literal("Split off"), b -> split()).size(70, 18).build();
        showHere = Button.builder(Component.empty(), b -> showHere()).size(144, 16).build();
        widgets.addAll(List.of(search, show, addAll, choose, name, completed, save, delete, pickAll, remove, split,
            showHere, fresh));
        reload();
        open(null);
    }

    List<AbstractWidget> place(int x, int y) {
        this.x = x;
        this.y = y;
        int[][] at = {{0, 1}, {7, 253}, {7, 272}, {IN_X, 22}, {IN_X, 43}, {IN_X, 62}, {IN_X, 261},
            {IN_X + 74, 261}, {144, 272}, {IN_X, 241}, {IN_X + 74, 241}, {IN_X, 223}, {IN_X + 74, 62}};
        for (int i = 0; i < widgets.size(); i++) {
            widgets.get(i).setX(x + at[i][0]);
            widgets.get(i).setY(y + at[i][1]);
        }
        list.place(x + WIDTH - GroupList.WIDTH - 4, y + 41);
        return widgets;
    }

    void show(boolean visible) {
        widgets.forEach(w -> w.visible = visible);
        if (!visible) list.open = false;
    }

    private boolean ours() { return viewing != null && viewing.source() == AllGroups.Source.MINE; }

    /** Reads the groups again and works out which items have one. */
    private void reload() {
        known = AllGroups.load(groups, all);
        done = groups.done();
        grouped.clear();
        known.forEach(g -> g.items().forEach(i -> grouped.computeIfAbsent(i, k -> new ArrayList<>()).add(g)));
        shown = groups.shown();
        filter();
    }

    void filter() {
        String wanted = search.getValue().strip().toLowerCase(Locale.ROOT);
        found = all.stream()
            .filter(s -> wanted.isEmpty() || CrateMenu.matches(s, wanted))
            .filter(s -> view != View.THIS || items.contains(AllGroups.id(s)))
            .toList();
        hidden = 0;
        if (view == View.UNGROUPED) {
            int matches = found.size();
            found = found.stream().filter(s -> !grouped.containsKey(AllGroups.id(s))).toList();
            hidden = matches - found.size();
        }
        top = 0;
        show.setMessage(Component.literal("Showing: " + view.label));
    }

    /** Puts a saved group on the right, or an empty new one for null. */
    private void open(AllGroups.Info group) {
        viewing = group;
        items.clear();
        picked.clear();
        inTop = 0;
        if (group != null) items.addAll(group.items());
        name.setValue(group == null ? "" : group.name());
        unsaved = false;
        warned = "";
        message = group == null || ours() ? "" : group.source() == AllGroups.Source.PACK ? "Pack: save to change"
            : "Built-in: save to change";
        refresh();
        if (view == View.THIS) filter();
    }

    private void refresh() {
        choose.setMessage(Component.literal(font.plainSubstrByWidth(
            viewing == null ? "Pick a group" : viewing.name(), 124) + " ▼"));
        boolean marked = viewing != null && done.contains(viewing.id());
        completed.setMessage(Component.literal((marked ? "[✔] " : "[  ] ") + "Done"));
        completed.active = viewing != null;
        delete.active = ours();
        remove.active = !picked.isEmpty();
        remove.setMessage(Component.literal(picked.isEmpty() ? "Remove" : "Remove " + picked.size()));
        split.active = !picked.isEmpty() && viewing != null;
        showHere.active = !picked.isEmpty() && viewing != null;
        showHere.setMessage(Component.literal(picked.isEmpty() ? "Show here" : "Show " + picked.size() + " here"));
        delete.setMessage(Component.literal(ours() && !viewing.replaces().isEmpty() ? "Revert" : "Delete"));
    }

    /** Opens a group, or an empty new one for null; asks twice before dropping unsaved changes. */
    private void chosen(AllGroups.Info group) {
        String key = group == null ? "new" : group.id();
        if (unsaved && !warned.equals(key)) {
            warned = key;
            message = "Unsaved! Click again";
            refresh();
            return;
        }
        open(group);
    }

    private void changed(String say) {
        unsaved = true;
        message = say;
        refresh();
    }

    private void pick(String id, boolean on) {
        if (on ? picked.add(id) : picked.remove(id)) refresh();
    }

    /** Picks the shown items that are in the group, or lets them go if all of them are picked already. */
    private void pickShown() {
        List<String> shown = found.stream().map(AllGroups::id).filter(items::contains).toList();
        if (picked.containsAll(shown)) shown.forEach(picked::remove);
        else picked.addAll(shown);
        refresh();
    }

    private void removePicked() {
        int count = picked.size();
        items.removeAll(picked);
        picked.clear();
        changed("Removed " + count + ", not saved");
        if (view == View.THIS) filter();
    }

    /** Moves the picked items out into a new group and saves both. */
    private void split() {
        if (picked.size() >= items.size()) {
            message = "Leave some behind";
            return;
        }
        List<String> moved = new ArrayList<>(picked);
        String base = name.getValue().strip(), fresh = base + " 2";
        for (int n = 3; taken(Groups.slug(fresh)); n++) fresh = base + " " + n;
        items.removeAll(moved);
        picked.clear();
        if (!save(Set.of())) {
            items.addAll(moved);
            return;
        }
        try {
            groups.save(new Groups.Group(Groups.slug(fresh), fresh, new LinkedHashSet<>(moved), ""),
                new LinkedHashSet<>(moved));
            apply();
            reload();
            open(find(Groups.id(Groups.slug(fresh))));
            message = "Split off " + moved.size() + ", rename it";
        } catch (IOException e) {
            PackForge.LOG.warn("[PACKFORGE] could not save group {}", fresh, e);
            message = "Could not split: see the log";
        }
    }

    /** Saves the group and has it show the picked items, whichever other groups have them too. */
    private void showHere() {
        int count = picked.size();
        if (save(new LinkedHashSet<>(picked))) message = count + " shown here";
    }

    /** The group that shows an item, where these files settle it; null where the viewer does. */
    private AllGroups.Info owner(String item) {
        List<AllGroups.Info> in = grouped.getOrDefault(item, List.of());
        return in.stream().filter(g -> g.id().equals(shown.get(item))).findFirst()
            .orElse(in.stream().filter(g -> g.source() == AllGroups.Source.MINE).findFirst().orElse(null));
    }

    private boolean elsewhere(String item) {
        if (viewing == null || !viewing.items().contains(item)) return false;
        AllGroups.Info owner = owner(item);
        return owner != null && !owner.id().equals(viewing.id());
    }

    private boolean taken(String slug) {
        return known.stream().anyMatch(g -> g.id().equals(Groups.id(slug)));
    }

    private void toggleCompleted() {
        try {
            groups.mark(viewing.id(), !done.contains(viewing.id()));
            done = groups.done();
        } catch (IOException e) {
            PackForge.LOG.warn("[PACKFORGE] could not mark group {}", viewing.id(), e);
            message = "Could not save: see the log";
        }
        refresh();
    }

    /** {@code claim} names items this group is to show, besides those added since it was last saved. */
    private boolean save(Set<String> claim) {
        // an edit of another's group is kept as one of ours that replaces it
        String replaces = ours() ? viewing.replaces() : viewing != null ? viewing.id() : "";
        String slug = ours() ? viewing.slug() : Groups.slug(viewing != null ? viewing.id() : name.getValue());
        if (slug.isEmpty() || items.isEmpty() || name.getValue().isBlank()) {
            message = items.isEmpty() && !slug.isEmpty() ? "Add some items first" : "Give it a name first";
            return false;
        }
        if (!ours() && taken(slug)) {
            message = "That name is taken";
            return false;
        }
        try {
            Set<String> added = new LinkedHashSet<>(items);
            if (viewing != null) added.removeAll(viewing.items());
            added.addAll(claim);
            groups.save(new Groups.Group(slug, name.getValue().strip(), items, replaces), added);
            if (viewing != null && !ours() && done.contains(viewing.id())) {
                groups.mark(Groups.id(slug), true);
                groups.mark(viewing.id(), false);
            }
            boolean updated = apply();
            reload();
            open(find(Groups.id(slug)));
            message = updated ? "Saved, JEI updated" : "Saved";
            return true;
        } catch (IOException e) {
            PackForge.LOG.warn("[PACKFORGE] could not save group {}", slug, e);
            message = "Could not save: see the log";
            return false;
        }
    }

    private AllGroups.Info find(String id) {
        return known.stream().filter(g -> g.id().equals(id)).findFirst().orElse(null);
    }

    private void delete() {
        String slug = viewing.slug(), replaced = viewing.replaces();
        try {
            groups.delete(slug);
            boolean updated = apply();
            reload();
            open(find(replaced));
            message = !replaced.isEmpty() ? "Original is back" : updated ? "Deleted, JEI updated" : "Deleted";
        } catch (IOException e) {
            PackForge.LOG.warn("[PACKFORGE] could not delete group {}", slug, e);
            message = "Could not delete: see the log";
        }
    }

    /** Has the grouping mods read what was written. */
    private boolean apply() {
        var resources = Minecraft.getInstance().getResourceManager();
        boolean updated = false;
        for (var adapter : groups.adapters()) updated |= adapter.reload(resources);
        return updated;
    }

    private List<ItemStack> inGroup() {
        return items.stream().map(ResourceLocation::parse)
            .map(i -> BuiltInRegistries.ITEM.getOptional(i).map(ItemStack::new).orElse(new ItemStack(Items.BARRIER)))
            .toList();
    }

    void render(GuiGraphics graphics, int mouseX, int mouseY) {
        CrateScreen.panel(graphics, x, y + 18, SPLIT, ItemsTab.HEIGHT - 18);
        CrateScreen.panel(graphics, x + SPLIT, y + 18, WIDTH - SPLIT, ItemsTab.HEIGHT - 18);
        String count = found.size() + (hidden > 0 ? ", " + hidden + " in groups" : "");
        graphics.drawString(font, "Items", x + 8, y + 24, 0x404040, false);
        graphics.drawString(font, count, x + SPLIT - 8 - font.width(count), y + 24, 0x404040, false);
        graphics.drawString(font, "In group: " + items.size() + (picked.isEmpty() ? "" : ", " + picked.size() + " picked"), x + IN_X + 2, y + 83, 0x404040, false);
        graphics.drawString(font, font.plainSubstrByWidth(message, 142), x + IN_X + 2, y + 282, 0x404040, false);
        ItemStack hovered = ItemStack.EMPTY;
        for (int i = 0; i < COLUMNS * ROWS; i++) {
            int sx = x + 7 + i % COLUMNS * 18, sy = y + GRID_Y - 1 + i / COLUMNS * 18, at = top * COLUMNS + i;
            CrateScreen.slot(graphics, sx, sy);
            if (at >= found.size()) continue;
            ItemStack stack = found.get(at);
            if (picked.contains(AllGroups.id(stack))) graphics.fill(sx + 1, sy + 1, sx + 17, sy + 17, 0xFFE0453A);
            else if (items.contains(AllGroups.id(stack))) graphics.fill(sx + 1, sy + 1, sx + 17, sy + 17, 0xFFB676F0);
            else if (grouped.containsKey(AllGroups.id(stack))) graphics.fill(sx + 1, sy + 1, sx + 17, sy + 17, 0xFFD9A441);
            graphics.renderItem(stack, sx + 1, sy + 1);
            if (over(mouseX, mouseY, sx, sy)) hovered = stack;
        }
        List<ItemStack> in = inGroup();
        for (int i = 0; i < IN_COLUMNS * IN_ROWS; i++) {
            int sx = x + IN_X + i % IN_COLUMNS * 18, sy = y + IN_Y - 1 + i / IN_COLUMNS * 18, at = inTop * IN_COLUMNS + i;
            CrateScreen.slot(graphics, sx, sy);
            if (at >= in.size()) continue;
            if (picked.contains(AllGroups.id(in.get(at)))) {
                graphics.fill(sx + 1, sy + 1, sx + 17, sy + 17, 0xFFE0453A);
            }
            graphics.renderItem(in.get(at), sx + 1, sy + 1);
            if (elsewhere(AllGroups.id(in.get(at)))) { // faded: another group shows it
                graphics.pose().pushPose();
                graphics.pose().translate(0, 0, 200);
                graphics.fill(sx + 1, sy + 1, sx + 17, sy + 17, 0xB08B8B8B);
                graphics.pose().popPose();
            }
            if (over(mouseX, mouseY, sx, sy)) hovered = in.get(at);
        }
        if (!hovered.isEmpty() && !list.open) {
            List<Component> lines = new ArrayList<>();
            lines.addAll(Tips.item(hovered));
            lines.add(Component.literal(AllGroups.id(hovered)).withColor(0x999999));
            List<AllGroups.Info> in_ = grouped.getOrDefault(AllGroups.id(hovered), List.of());
            in_.forEach(g -> lines.add(Component.literal("In: " + g.name()).withColor(0xD9A441)));
            AllGroups.Info owner = in_.size() > 1 ? owner(AllGroups.id(hovered)) : null;
            if (owner != null) lines.add(Component.literal("Shown in: " + owner.name()).withColor(0xB676F0));
            graphics.renderComponentTooltip(font, lines, mouseX, mouseY);
        }
    }

    private static boolean over(double mouseX, double mouseY, int x, int y) {
        return mouseX >= x && mouseX < x + 18 && mouseY >= y && mouseY < y + 18;
    }

    /** A click while the drop-down is open. */
    void listClicked(double mouseX, double mouseY) {
        AllGroups.Info choice = list.clicked(mouseX, mouseY);
        if (choice != null) chosen(choice);
    }

    /** The item under the mouse on either grid, or null. */
    private String under(double mouseX, double mouseY) {
        int column = (int) Math.floor((mouseX - x - 7) / 18), row = (int) Math.floor((mouseY - y - GRID_Y + 1) / 18);
        if (column >= 0 && column < COLUMNS && row >= 0 && row < ROWS) {
            int at = (top + row) * COLUMNS + column;
            return at < found.size() ? AllGroups.id(found.get(at)) : null;
        }
        column = (int) Math.floor((mouseX - x - IN_X) / 18);
        row = (int) Math.floor((mouseY - y - IN_Y + 1) / 18);
        if (column >= 0 && column < IN_COLUMNS && row >= 0 && row < IN_ROWS) {
            int at = (inTop + row) * IN_COLUMNS + column;
            return at < items.size() ? new ArrayList<>(items).get(at) : null;
        }
        return null;
    }

    /** A click adds an item that is not in the group, and picks or lets go of one that is. */
    boolean clicked(double mouseX, double mouseY) {
        String id = under(mouseX, mouseY);
        if (id == null) return false;
        paint = !items.contains(id) ? Paint.ADD : picked.contains(id) ? Paint.UNPICK : Paint.PICK;
        paint(id);
        return true;
    }

    /** Holding the button does the same to every item passed over. */
    boolean dragged(double mouseX, double mouseY) {
        if (paint == Paint.NONE) return false;
        String id = under(mouseX, mouseY);
        if (id != null) paint(id);
        return true;
    }

    void released() { paint = Paint.NONE; }

    private void paint(String id) {
        if (paint == Paint.ADD) {
            if (items.add(id)) changed("Not saved yet");
        } else if (items.contains(id)) {
            pick(id, paint == Paint.PICK);
        }
    }

    void scroll(double mouseX, double amount) {
        int step = -(int) Math.signum(amount);
        if (mouseX < x + SPLIT) {
            top = Math.max(0, Math.min(top + step, (found.size() + COLUMNS - 1) / COLUMNS - ROWS));
        } else {
            inTop = Math.max(0, Math.min(inTop + step, (items.size() + IN_COLUMNS - 1) / IN_COLUMNS - IN_ROWS));
        }
    }
}
