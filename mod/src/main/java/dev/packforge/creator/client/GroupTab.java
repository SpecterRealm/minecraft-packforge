package dev.packforge.creator.client;

import dev.packforge.PackForge;
import dev.packforge.creator.CrateMenu;
import dev.packforge.creator.Groups;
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
import net.neoforged.fml.ModList;
import net.neoforged.fml.loading.FMLPaths;

import java.io.IOException;
import java.util.ArrayList;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Optional;
import java.util.Set;

/** Putting items into groups for the item list: search, click to add or take out, name it, save. */
final class GroupTab {
    private static final int COLUMNS = 9, ROWS = 10, IN_COLUMNS = 7, IN_ROWS = 6;

    private final Groups groups = new Groups(FMLPaths.CONFIGDIR.get());
    private final Font font;
    private final List<ItemStack> all = new ArrayList<>();
    private List<ItemStack> found = List.of();
    private List<com.google.gson.JsonObject> others = List.of();
    private final Set<String> items = new LinkedHashSet<>();
    private List<Groups.Group> saved = List.of();
    private String editing = ""; // slug of the saved group being changed, or empty for a new one
    private String message = "";
    private int x, y, top, inTop;

    private final List<AbstractWidget> widgets = new ArrayList<>();
    private final Button choose, delete;
    final EditBox name;

    GroupTab(Font font) {
        this.font = font;
        BuiltInRegistries.ITEM.stream().filter(i -> i != Items.AIR).forEach(i -> all.add(new ItemStack(i)));
        name = new EditBox(font, 0, 0, 130, 16, Component.literal("Group name"));
        name.setHint(Component.literal("Group name"));
        name.setMaxLength(40);
        choose = Button.builder(Component.literal("New group"), b -> cycle()).size(130, 18).build();
        delete = Button.builder(Component.literal("Delete"), b -> delete()).size(64, 18).build();
        widgets.add(choose);
        widgets.add(name);
        widgets.add(Button.builder(Component.literal("Save"), b -> save()).size(64, 18).build());
        widgets.add(delete);
        widgets.add(Button.builder(Component.literal("Add all shown"), b -> {
            found.forEach(s -> items.add(id(s)));
            message = "Added " + found.size() + ". Not saved yet.";
        }).size(162, 18).build());
        reload();
    }

    List<AbstractWidget> place(int x, int y) {
        this.x = x;
        this.y = y;
        int[][] at = {{178, 24}, {178, 46}, {178, 192}, {244, 192}, {8, 218}};
        for (int i = 0; i < widgets.size(); i++) {
            widgets.get(i).setX(x + at[i][0]);
            widgets.get(i).setY(y + at[i][1]);
        }
        return widgets;
    }

    void show(boolean visible) {
        widgets.forEach(w -> w.visible = visible);
        delete.active = !editing.isEmpty();
    }

    void search(String text) {
        String wanted = text.strip().toLowerCase(java.util.Locale.ROOT);
        found = wanted.isEmpty() ? all : all.stream().filter(s -> CrateMenu.matches(s, wanted)).toList();
        top = 0;
    }

    private void reload() {
        saved = groups.mine();
        others = groups.others();
    }

    private void cycle() {
        reload();
        int now = -1;
        for (int i = 0; i < saved.size(); i++) {
            if (saved.get(i).slug().equals(editing)) now = i;
        }
        items.clear();
        inTop = 0;
        if (now + 1 < saved.size()) {
            Groups.Group next = saved.get(now + 1);
            editing = next.slug();
            name.setValue(next.name());
            items.addAll(next.items());
            choose.setMessage(Component.literal(font.plainSubstrByWidth("Editing: " + next.name(), 122)));
        } else {
            editing = "";
            name.setValue("");
            choose.setMessage(Component.literal("New group"));
        }
        message = "";
        delete.active = !editing.isEmpty();
    }

    private void save() {
        String slug = editing.isEmpty() ? Groups.slug(name.getValue()) : editing;
        if (slug.isEmpty() || items.isEmpty()) {
            message = slug.isEmpty() ? "Give it a name first" : "Add some items first";
            return;
        }
        if (editing.isEmpty() && saved.stream().anyMatch(g -> g.slug().equals(slug))) {
            message = "That name is taken";
            return;
        }
        try {
            groups.save(new Groups.Group(slug, name.getValue().strip(), items));
            editing = slug;
            reload();
            choose.setMessage(Component.literal(font.plainSubstrByWidth("Editing: " + name.getValue(), 122)));
            delete.active = true;
            message = apply() ? "Saved, JEI updated" : "Saved";
        } catch (IOException e) {
            PackForge.LOG.warn("[PACKFORGE] could not save group {}", slug, e);
            message = "Could not save: see the log";
        }
    }

    private void delete() {
        try {
            groups.delete(editing);
            editing = "";
            items.clear();
            name.setValue("");
            choose.setMessage(Component.literal("New group"));
            delete.active = false;
            reload();
            message = apply() ? "Deleted, JEI updated" : "Deleted";
        } catch (IOException e) {
            PackForge.LOG.warn("[PACKFORGE] could not delete group {}", editing, e);
            message = "Could not delete: see the log";
        }
    }

    /** Has Collapsible Groups read its files again. */
    private static boolean apply() {
        if (!ModList.get().isLoaded("collapsible_groups")) return false;
        try {
            // reload reads the files again and tells JEI; its shorter "load" keeps the ones already read
            Class.forName("com.starskyxiii.collapsible_groups.group.GroupRepository")
                .getMethod("reload", net.minecraft.server.packs.resources.ResourceManager.class)
                .invoke(null, net.minecraft.client.Minecraft.getInstance().getResourceManager());
            return true;
        } catch (ReflectiveOperationException e) {
            PackForge.LOG.warn("[PACKFORGE] could not reload Collapsible Groups", e);
            return false;
        }
    }

    private static String id(ItemStack stack) { return BuiltInRegistries.ITEM.getKey(stack.getItem()).toString(); }

    private Optional<String> elsewhere(ItemStack stack) {
        return others.stream().filter(g -> Groups.takes(g.get("filter"), stack)).findFirst().map(g -> {
            var name = g.getAsJsonObject("name");
            return name != null && name.has("fallback") ? name.get("fallback").getAsString() : g.get("id").getAsString();
        });
    }

    private List<ItemStack> inGroup() {
        return items.stream().map(ResourceLocation::parse)
            .map(i -> BuiltInRegistries.ITEM.getOptional(i).map(ItemStack::new).orElse(new ItemStack(Items.BARRIER)))
            .toList();
    }

    void render(GuiGraphics graphics, int mouseX, int mouseY) {
        CrateScreen.panel(graphics, x, y + 18, 174, 222);
        CrateScreen.panel(graphics, x + 174, y + 18, 142, 222);
        graphics.drawString(font, found.size() + " items, click to add", x + 8, y + 23, 0x404040, false);
        graphics.drawString(font, "In group: " + items.size(), x + 180, y + 68, 0x404040, false);
        graphics.drawString(font, font.plainSubstrByWidth(message, 132), x + 180, y + 218, 0x404040, false);
        ItemStack hovered = ItemStack.EMPTY;
        for (int i = 0; i < COLUMNS * ROWS; i++) {
            int sx = x + 7 + i % COLUMNS * 18, sy = y + 34 + i / COLUMNS * 18, at = top * COLUMNS + i;
            CrateScreen.slot(graphics, sx, sy);
            if (at >= found.size()) continue;
            ItemStack stack = found.get(at);
            if (items.contains(id(stack))) graphics.fill(sx + 1, sy + 1, sx + 17, sy + 17, 0xFFB676F0);
            else if (elsewhere(stack).isPresent()) graphics.fill(sx + 1, sy + 1, sx + 17, sy + 17, 0xFFD9A441);
            graphics.renderItem(stack, sx + 1, sy + 1);
            if (over(mouseX, mouseY, sx, sy)) hovered = stack;
        }
        List<ItemStack> in = inGroup();
        for (int i = 0; i < IN_COLUMNS * IN_ROWS; i++) {
            int sx = x + 181 + i % IN_COLUMNS * 18, sy = y + 79 + i / IN_COLUMNS * 18, at = inTop * IN_COLUMNS + i;
            CrateScreen.slot(graphics, sx, sy);
            if (at >= in.size()) continue;
            graphics.renderItem(in.get(at), sx + 1, sy + 1);
            if (over(mouseX, mouseY, sx, sy)) hovered = in.get(at);
        }
        if (!hovered.isEmpty()) {
            List<Component> lines = new ArrayList<>();
            lines.add(hovered.getHoverName());
            lines.add(Component.literal(id(hovered)).withColor(0x999999));
            elsewhere(hovered).ifPresent(g -> lines.add(Component.literal("Already in: " + g).withColor(0xD9A441)));
            graphics.renderComponentTooltip(font, lines, mouseX, mouseY);
        }
    }

    private static boolean over(double mouseX, double mouseY, int x, int y) {
        return mouseX >= x && mouseX < x + 18 && mouseY >= y && mouseY < y + 18;
    }

    boolean clicked(double mouseX, double mouseY) {
        int column = (int) Math.floor((mouseX - x - 7) / 18), row = (int) Math.floor((mouseY - y - 34) / 18);
        if (column >= 0 && column < COLUMNS && row >= 0 && row < ROWS) {
            int at = (top + row) * COLUMNS + column;
            if (at < found.size()) {
                String id = id(found.get(at));
                if (!items.remove(id)) items.add(id);
                message = "Not saved yet";
            }
            return true;
        }
        column = (int) Math.floor((mouseX - x - 181) / 18);
        row = (int) Math.floor((mouseY - y - 79) / 18);
        if (column >= 0 && column < IN_COLUMNS && row >= 0 && row < IN_ROWS) {
            int at = (inTop + row) * IN_COLUMNS + column;
            if (at < items.size()) {
                items.remove(new ArrayList<>(items).get(at));
                message = "Not saved yet";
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
