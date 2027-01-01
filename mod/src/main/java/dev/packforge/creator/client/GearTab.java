package dev.packforge.creator.client;

import dev.packforge.creator.CrateMenu;
import dev.packforge.creator.CratePackets;
import dev.packforge.creator.Gear;
import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.Font;
import net.minecraft.client.gui.GuiGraphics;
import net.minecraft.client.gui.components.Button;
import net.minecraft.client.gui.components.EditBox;
import net.minecraft.client.gui.screens.inventory.InventoryScreen;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.network.chat.Component;
import net.minecraft.world.item.ItemStack;
import net.neoforged.neoforge.network.PacketDistributor;

import java.util.ArrayList;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Set;

/** Trying gear: pick a place, choose from what fits it, and read what it does beside what is there now. */
final class GearTab {
    private static final int COLUMNS = 6, ROWS = 11, LEFT = 96, MIDDLE = 216, WIDTH = 356, GRID_Y = 26;
    private static final int[] SLOT_Y = {26, 44, 62, 80, 104, 122};
    private static Gear.Place place = Gear.Place.HEAD;

    private final CrateMenu menu;
    private final Font font;
    private List<ItemStack> offered = List.of(), found = List.of();
    private int x, y, top;
    final EditBox search;
    private final Button takeOff;

    GearTab(CrateMenu menu, Font font) {
        this.menu = menu;
        this.font = font;
        search = new EditBox(font, 0, 0, WIDTH, 16, Component.literal("Search gear"));
        search.setHint(Component.literal("Search gear"));
        search.setResponder(text -> filter());
        takeOff = Button.builder(Component.literal("Take off"), b -> equip("")).size(80, 18)
            .tooltip(net.minecraft.client.gui.components.Tooltip.create(
                Component.literal("Moves what is there into your inventory"))).build();
    }

    List<net.minecraft.client.gui.components.AbstractWidget> place(int x, int y) {
        this.x = x;
        this.y = y;
        search.setX(x);
        search.setY(y + 1);
        takeOff.setX(x + 8);
        takeOff.setY(y + 212);
        choose(place);
        return List.of(search, takeOff);
    }

    void show(boolean visible) {
        search.visible = visible;
        takeOff.visible = visible;
    }

    void choose(Gear.Place next) {
        place = next;
        offered = Gear.offered(place, Minecraft.getInstance().player);
        filter();
    }

    private void filter() {
        String wanted = search.getValue().strip().toLowerCase(Locale.ROOT);
        found = offered.stream().filter(s -> wanted.isEmpty() || CrateMenu.matches(s, wanted)).toList();
        top = 0;
    }

    private ItemStack worn(Gear.Place at) {
        var player = Minecraft.getInstance().player;
        return switch (at) {
            case HAND -> player.getInventory().getSelected();
            case OFF_HAND -> menu.getSlot(CrateMenu.OFF_HAND).getItem();
            default -> menu.getSlot(CrateMenu.WORN + at.ordinal()).getItem();
        };
    }

    private void equip(String item) {
        PacketDistributor.sendToServer(new CratePackets.Equip(menu.containerId, place.ordinal(), item));
    }

    void render(GuiGraphics graphics, int mouseX, int mouseY) {
        takeOff.active = !worn(place).isEmpty();
        CrateScreen.panel(graphics, x, y + 18, LEFT, 222);
        CrateScreen.panel(graphics, x + LEFT, y + 18, MIDDLE - LEFT, 222);
        CrateScreen.panel(graphics, x + MIDDLE, y + 18, WIDTH - MIDDLE, 222);
        for (Gear.Place at : Gear.Place.values()) {
            int sx = x + 7, sy = y + SLOT_Y[at.ordinal()];
            CrateScreen.slot(graphics, sx, sy);
            if (at == place) graphics.fill(sx + 1, sy + 1, sx + 17, sy + 17, 0xFFB676F0);
            graphics.renderItem(worn(at), sx + 1, sy + 1);
        }
        InventoryScreen.renderEntityInInventoryFollowsMouse(graphics, x + 28, y + 26, x + 92, y + 140, 40, 0.0625f,
            mouseX, mouseY, Minecraft.getInstance().player);
        graphics.drawString(font, place.label, x + 8, y + 150, 0x404040, false);
        graphics.drawString(font, found.size() + " to pick", x + 8, y + 162, 0x666666, false);

        ItemStack hovered = ItemStack.EMPTY;
        for (int i = 0; i < COLUMNS * ROWS; i++) {
            int sx = x + LEFT + 5 + i % COLUMNS * 18, sy = y + GRID_Y - 2 + i / COLUMNS * 18, at = top * COLUMNS + i;
            CrateScreen.slot(graphics, sx, sy);
            if (at >= found.size()) continue;
            ItemStack stack = found.get(at);
            if (stack.is(worn(place).getItem())) graphics.fill(sx + 1, sy + 1, sx + 17, sy + 17, 0xFFB676F0);
            graphics.renderItem(stack, sx + 1, sy + 1);
            if (over(mouseX, mouseY, sx, sy)) hovered = stack;
        }
        for (Gear.Place at : Gear.Place.values()) {
            if (over(mouseX, mouseY, x + 7, y + SLOT_Y[at.ordinal()]) && !worn(at).isEmpty()) {
                graphics.renderTooltip(font, worn(at), mouseX, mouseY);
            }
        }
        compare(graphics, hovered);
    }

    /** What is there now, and with the mouse on a choice, what would change. */
    private void compare(GuiGraphics graphics, ItemStack hovered) {
        ItemStack now = worn(place), shown = hovered.isEmpty() ? now : hovered;
        int left = x + MIDDLE + 8, right = x + WIDTH - 8, line = y + 26;
        if (shown.isEmpty()) {
            graphics.drawString(font, "Nothing here", left, line, 0x404040, false);
            return;
        }
        for (var part : font.split(shown.getHoverName(), right - left)) {
            graphics.drawString(font, part, left, line, 0x202020, false);
            line += 10;
        }
        String mod = BuiltInRegistries.ITEM.getKey(shown.getItem()).getNamespace();
        graphics.drawString(font, font.plainSubstrByWidth(mod, right - left), left, line, 0x6A2A9E, false);
        line += 16;
        var with = Gear.stats(shown, place.slot);
        var without = hovered.isEmpty() ? with : Gear.stats(now, place.slot);
        Set<String> names = new LinkedHashSet<>(with.keySet());
        names.addAll(without.keySet());
        for (String name : names) {
            double value = with.getOrDefault(name, 0.0), change = value - without.getOrDefault(name, 0.0);
            graphics.drawString(font, font.plainSubstrByWidth(name, right - left), left, line, 0x404040, false);
            line += 10;
            graphics.drawString(font, number(value), left + 8, line, 0x202020, false);
            if (Math.abs(change) > 0.001) {
                graphics.drawString(font, (change > 0 ? "+" : "") + number(change),
                    left + 16 + font.width(number(value)), line, change > 0 ? 0x1E7A1E : 0xB02A20, false);
            }
            line += 12;
        }
        if (names.isEmpty()) graphics.drawString(font, "No stats here", left, line, 0x666666, false);
    }

    private static String number(double value) {
        String out = String.format(Locale.ROOT, "%.2f", value);
        return out.contains(".") ? out.replaceAll("0+$", "").replaceAll("\\.$", "") : out;
    }

    private static boolean over(double mouseX, double mouseY, int x, int y) {
        return mouseX >= x && mouseX < x + 18 && mouseY >= y && mouseY < y + 18;
    }

    boolean clicked(double mouseX, double mouseY) {
        for (Gear.Place at : Gear.Place.values()) {
            if (over(mouseX, mouseY, x + 7, y + SLOT_Y[at.ordinal()])) {
                choose(at);
                return true;
            }
        }
        int column = (int) Math.floor((mouseX - x - LEFT - 5) / 18), row = (int) Math.floor((mouseY - y - GRID_Y + 2) / 18);
        if (column < 0 || column >= COLUMNS || row < 0 || row >= ROWS) return false;
        int at = (top + row) * COLUMNS + column;
        if (at < found.size()) equip(BuiltInRegistries.ITEM.getKey(found.get(at).getItem()).toString());
        return true;
    }

    void scroll(double amount) {
        int last = Math.max(0, (found.size() + COLUMNS - 1) / COLUMNS - ROWS);
        top = Math.max(0, Math.min(top - (int) Math.signum(amount), last));
    }
}
