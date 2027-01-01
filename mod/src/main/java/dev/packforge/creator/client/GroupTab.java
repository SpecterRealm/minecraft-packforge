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
import net.minecraft.server.packs.resources.ResourceManager;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.Items;
import net.neoforged.fml.ModList;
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
    private static final int COLUMNS = 9, ROWS = 8, IN_COLUMNS = 7, IN_ROWS = 6, GRID_Y = 72, IN_Y = 95;

    private final Groups groups = new Groups(FMLPaths.CONFIGDIR.get());
    private final Font font;
    private final List<ItemStack> all = new ArrayList<>();
    private List<ItemStack> found = List.of();

    private List<AllGroups.Info> known = List.of();
    private final Map<String, String> grouped = new HashMap<>(); // item id to the name of a group that has it
    private Set<String> done = Set.of();

    private AllGroups.Info viewing; // the saved group on the right, or null for a new one
    private final Set<String> items = new LinkedHashSet<>();
    private boolean unsaved, ungroupedOnly;
    private String warned = "", message = "";
    private int x, y, top, inTop;

    private final List<AbstractWidget> widgets = new ArrayList<>();
    private final Button choose, show, completed, save, delete, addAll;
    final EditBox name, search;
    final GroupList list;

    GroupTab(Font font) {
        this.font = font;
        BuiltInRegistries.ITEM.stream().filter(i -> i != Items.AIR).forEach(i -> all.add(new ItemStack(i)));
        list = new GroupList(font);
        search = new EditBox(font, 0, 0, 162, 16, Component.literal("Search items"));
        search.setHint(Component.literal("Search items, e.g. stairs"));
        name = new EditBox(font, 0, 0, 130, 16, Component.literal("Group name"));
        name.setHint(Component.literal("Group name"));
        name.setMaxLength(40);
        name.setResponder(text -> {
            if (editable() && viewing != null && !text.equals(viewing.name())) unsaved = true;
        });
        choose = Button.builder(Component.empty(), b -> list.show(known, done)).size(130, 18).build();
        show = Button.builder(Component.empty(), b -> {
            ungroupedOnly = !ungroupedOnly;
            filter();
        }).size(162, 18).build();
        completed = Button.builder(Component.empty(), b -> toggleCompleted()).size(130, 16).build();
        save = Button.builder(Component.literal("Save"), b -> save()).size(64, 18).build();
        delete = Button.builder(Component.literal("Delete"), b -> delete()).size(64, 18).build();
        addAll = Button.builder(Component.literal("Add all shown"), b -> {
            found.forEach(s -> items.add(AllGroups.id(s)));
            changed("Added " + found.size() + ". Not saved yet.");
        }).size(162, 18).build();
        widgets.addAll(List.of(search, show, addAll, choose, name, completed, save, delete));
        reload();
        open(null);
    }

    List<AbstractWidget> place(int x, int y) {
        this.x = x;
        this.y = y;
        int[][] at = {{8, 22}, {8, 40}, {8, 218}, {178, 22}, {178, 43}, {178, 62}, {178, 207}, {244, 207}};
        for (int i = 0; i < widgets.size(); i++) {
            widgets.get(i).setX(x + at[i][0]);
            widgets.get(i).setY(y + at[i][1]);
        }
        list.place(x, y, 316, 240);
        return widgets;
    }

    void show(boolean visible) {
        widgets.forEach(w -> w.visible = visible);
        if (!visible) list.open = false;
    }

    private boolean editable() { return viewing == null || viewing.source() == AllGroups.Source.MINE; }

    /** Reads the groups again and works out which items have one. */
    private void reload() {
        known = AllGroups.load(groups, all);
        done = groups.done();
        grouped.clear();
        known.forEach(g -> g.items().forEach(i -> grouped.putIfAbsent(i, g.name())));
        filter();
    }

    void filter() {
        String wanted = search.getValue().strip().toLowerCase(Locale.ROOT);
        found = all.stream()
            .filter(s -> wanted.isEmpty() || CrateMenu.matches(s, wanted))
            .filter(s -> !ungroupedOnly || !grouped.containsKey(AllGroups.id(s)))
            .toList();
        top = 0;
        show.setMessage(Component.literal(ungroupedOnly ? "Showing: not in a group" : "Showing: all items"));
    }

    /** Puts a saved group on the right, or an empty new one for null. */
    private void open(AllGroups.Info group) {
        viewing = group;
        items.clear();
        inTop = 0;
        if (group != null) items.addAll(group.items());
        name.setEditable(editable());
        name.setValue(group == null ? "" : group.name());
        unsaved = false;
        warned = "";
        message = editable() ? "" : group.source() == AllGroups.Source.PACK ? "Pack group: view only"
            : "Built-in: view only";
        refresh();
    }

    private void refresh() {
        choose.setMessage(Component.literal(font.plainSubstrByWidth(
            viewing == null ? "New group" : viewing.name(), 110) + " ▼"));
        boolean marked = viewing != null && done.contains(viewing.id());
        completed.setMessage(Component.literal((marked ? "[✔] " : "[  ] ") + "Completed"));
        completed.active = viewing != null;
        save.active = editable();
        delete.active = viewing != null && editable();
        addAll.active = editable();
    }

    private void picked(Object choice) {
        AllGroups.Info group = choice instanceof AllGroups.Info info ? info : null;
        String key = group == null ? "new" : group.id();
        if (unsaved && !warned.equals(key)) {
            warned = key;
            message = "Unsaved! Pick again";
            return;
        }
        open(group);
    }

    private void changed(String say) {
        unsaved = true;
        message = say;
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

    private void save() {
        String slug = viewing != null ? viewing.slug() : Groups.slug(name.getValue());
        if (slug.isEmpty() || items.isEmpty() || name.getValue().isBlank()) {
            message = items.isEmpty() && !slug.isEmpty() ? "Add some items first" : "Give it a name first";
            return;
        }
        if (viewing == null && known.stream().anyMatch(g -> g.id().equals(Groups.id(slug)))) {
            message = "That name is taken";
            return;
        }
        try {
            groups.save(new Groups.Group(slug, name.getValue().strip(), items));
            boolean updated = apply();
            reload();
            open(known.stream().filter(g -> g.id().equals(Groups.id(slug))).findFirst().orElse(null));
            message = updated ? "Saved, JEI updated" : "Saved";
        } catch (IOException e) {
            PackForge.LOG.warn("[PACKFORGE] could not save group {}", slug, e);
            message = "Could not save: see the log";
        }
    }

    private void delete() {
        String slug = viewing.slug();
        try {
            groups.delete(slug);
            boolean updated = apply();
            reload();
            open(null);
            message = updated ? "Deleted, JEI updated" : "Deleted";
        } catch (IOException e) {
            PackForge.LOG.warn("[PACKFORGE] could not delete group {}", slug, e);
            message = "Could not delete: see the log";
        }
    }

    /** Has Collapsible Groups read its files again. */
    private static boolean apply() {
        if (!ModList.get().isLoaded("collapsible_groups")) return false;
        try {
            // reload reads the files again and tells JEI; its shorter "load" keeps the ones already read
            Class.forName("com.starskyxiii.collapsible_groups.group.GroupRepository")
                .getMethod("reload", ResourceManager.class)
                .invoke(null, Minecraft.getInstance().getResourceManager());
            return true;
        } catch (ReflectiveOperationException e) {
            PackForge.LOG.warn("[PACKFORGE] could not reload Collapsible Groups", e);
            return false;
        }
    }

    private List<ItemStack> inGroup() {
        return items.stream().map(ResourceLocation::parse)
            .map(i -> BuiltInRegistries.ITEM.getOptional(i).map(ItemStack::new).orElse(new ItemStack(Items.BARRIER)))
            .toList();
    }

    void render(GuiGraphics graphics, int mouseX, int mouseY) {
        CrateScreen.panel(graphics, x, y + 18, 174, 222);
        CrateScreen.panel(graphics, x + 174, y + 18, 142, 222);
        graphics.drawString(font, found.size() + " items, click to add", x + 8, y + 61, 0x404040, false);
        graphics.drawString(font, "In group: " + items.size(), x + 180, y + 83, 0x404040, false);
        graphics.drawString(font, font.plainSubstrByWidth(message, 132), x + 180, y + 228, 0x404040, false);
        ItemStack hovered = ItemStack.EMPTY;
        for (int i = 0; i < COLUMNS * ROWS; i++) {
            int sx = x + 7 + i % COLUMNS * 18, sy = y + GRID_Y - 1 + i / COLUMNS * 18, at = top * COLUMNS + i;
            CrateScreen.slot(graphics, sx, sy);
            if (at >= found.size()) continue;
            ItemStack stack = found.get(at);
            if (items.contains(AllGroups.id(stack))) graphics.fill(sx + 1, sy + 1, sx + 17, sy + 17, 0xFFB676F0);
            else if (grouped.containsKey(AllGroups.id(stack))) graphics.fill(sx + 1, sy + 1, sx + 17, sy + 17, 0xFFD9A441);
            graphics.renderItem(stack, sx + 1, sy + 1);
            if (over(mouseX, mouseY, sx, sy)) hovered = stack;
        }
        List<ItemStack> in = inGroup();
        for (int i = 0; i < IN_COLUMNS * IN_ROWS; i++) {
            int sx = x + 181 + i % IN_COLUMNS * 18, sy = y + IN_Y - 1 + i / IN_COLUMNS * 18, at = inTop * IN_COLUMNS + i;
            CrateScreen.slot(graphics, sx, sy);
            if (at >= in.size()) continue;
            graphics.renderItem(in.get(at), sx + 1, sy + 1);
            if (over(mouseX, mouseY, sx, sy)) hovered = in.get(at);
        }
        if (!hovered.isEmpty() && !list.open) {
            List<Component> lines = new ArrayList<>();
            lines.add(hovered.getHoverName());
            lines.add(Component.literal(AllGroups.id(hovered)).withColor(0x999999));
            String in_ = grouped.get(AllGroups.id(hovered));
            if (in_ != null) lines.add(Component.literal("In group: " + in_).withColor(0xD9A441));
            graphics.renderComponentTooltip(font, lines, mouseX, mouseY);
        }
    }

    private static boolean over(double mouseX, double mouseY, int x, int y) {
        return mouseX >= x && mouseX < x + 18 && mouseY >= y && mouseY < y + 18;
    }

    /** A click while the drop-down is open. */
    void listClicked(double mouseX, double mouseY) {
        Object choice = list.clicked(mouseX, mouseY);
        if (choice != null) picked(choice);
    }

    boolean clicked(double mouseX, double mouseY) {
        int column = (int) Math.floor((mouseX - x - 7) / 18), row = (int) Math.floor((mouseY - y - GRID_Y + 1) / 18);
        if (column >= 0 && column < COLUMNS && row >= 0 && row < ROWS) {
            int at = (top + row) * COLUMNS + column;
            if (at < found.size() && editable()) {
                String id = AllGroups.id(found.get(at));
                if (!items.remove(id)) items.add(id);
                changed("Not saved yet");
            }
            return true;
        }
        column = (int) Math.floor((mouseX - x - 181) / 18);
        row = (int) Math.floor((mouseY - y - IN_Y + 1) / 18);
        if (column >= 0 && column < IN_COLUMNS && row >= 0 && row < IN_ROWS) {
            int at = (inTop + row) * IN_COLUMNS + column;
            if (at < items.size() && editable()) {
                items.remove(new ArrayList<>(items).get(at));
                changed("Not saved yet");
            }
            return true;
        }
        return false;
    }

    void scroll(double mouseX, double amount) {
        int step = -(int) Math.signum(amount);
        if (mouseX < x + 174) {
            top = Math.max(0, Math.min(top + step, (found.size() + COLUMNS - 1) / COLUMNS - ROWS));
        } else {
            inTop = Math.max(0, Math.min(inTop + step, (items.size() + IN_COLUMNS - 1) / IN_COLUMNS - IN_ROWS));
        }
    }
}
