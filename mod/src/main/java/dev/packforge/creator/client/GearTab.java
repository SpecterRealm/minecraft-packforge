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
import net.minecraft.core.Holder;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.core.registries.Registries;
import net.minecraft.network.chat.Component;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.enchantment.Enchantment;
import net.neoforged.neoforge.network.PacketDistributor;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.Comparator;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;

/**
 * Trying gear: pick a place, then choose from what fits it or change its enchantments, and read what the item or the
 * whole player has with it.
 */
final class GearTab {
    private static final int COLUMNS = 6, ROWS = 10, LEFT = 96, MIDDLE = 216, WIDTH = 356, GRID_Y = 44, LINE = 12;
    private static final int LINES = 15;
    private static final int[] SLOT_Y = {26, 44, 62, 80, 104, 122};
    private static Gear.Place place = Gear.Place.HEAD;
    private static boolean modifiers, whole;

    private final CrateMenu menu;
    private final Font font;
    private List<ItemStack> offered = List.of(), found = List.of();
    private int x, y, top;
    private List<Holder.Reference<Enchantment>> fits = List.of();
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

    /** The enchantments the item in the place takes, with those already on it even if it would not. */
    private List<Holder.Reference<Enchantment>> enchantments() {
        ItemStack stack = worn(place);
        if (stack.isEmpty()) return List.of();
        String wanted = search.getValue().strip().toLowerCase(Locale.ROOT);
        var on = Gear.enchantments(stack);
        return Minecraft.getInstance().level.registryAccess().registryOrThrow(Registries.ENCHANTMENT).holders()
            .filter(e -> stack.supportsEnchantment(e) || on.getLevel(e) > 0)
            .filter(e -> wanted.isEmpty()
                || e.value().description().getString().toLowerCase(Locale.ROOT).contains(wanted))
            .sorted(Comparator.comparing(e -> e.value().description().getString()))
            .toList();
    }

    private List<ItemStack> all() {
        return Arrays.stream(Gear.Place.values()).map(this::worn).toList();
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

        tab(graphics, x + LEFT + 5, 54, "Items", !modifiers, mouseX, mouseY);
        tab(graphics, x + LEFT + 61, 54, "Modifiers", modifiers, mouseX, mouseY);
        tab(graphics, x + MIDDLE + 5, 64, "This item", !whole, mouseX, mouseY);
        tab(graphics, x + MIDDLE + 71, 64, "Player", whole, mouseX, mouseY);

        ItemStack hovered = ItemStack.EMPTY;
        if (modifiers) {
            list(graphics, mouseX, mouseY);
        } else {
            for (int i = 0; i < COLUMNS * ROWS; i++) {
                int sx = x + LEFT + 5 + i % COLUMNS * 18, sy = y + GRID_Y - 2 + i / COLUMNS * 18, at = top * COLUMNS + i;
                CrateScreen.slot(graphics, sx, sy);
                if (at >= found.size()) continue;
                ItemStack stack = found.get(at);
                if (stack.is(worn(place).getItem())) graphics.fill(sx + 1, sy + 1, sx + 17, sy + 17, 0xFFB676F0);
                graphics.renderItem(stack, sx + 1, sy + 1);
                if (over(mouseX, mouseY, sx, sy)) hovered = stack;
            }
        }
        for (Gear.Place at : Gear.Place.values()) {
            if (over(mouseX, mouseY, x + 7, y + SLOT_Y[at.ordinal()]) && !worn(at).isEmpty()) {
                graphics.renderTooltip(font, worn(at), mouseX, mouseY);
            }
        }
        if (whole) player(graphics, hovered);
        else compare(graphics, hovered);
    }

    /** Half of a two-way switch, drawn like the menu: the one in view is light with a purple edge. */
    private void tab(GuiGraphics graphics, int left, int width, String text, boolean here, int mouseX, int mouseY) {
        int up = y + 23;
        boolean over = mouseX >= left && mouseX < left + width && mouseY >= up && mouseY < up + 15;
        graphics.fill(left, up, left + width, up + 15, 0xFF000000);
        graphics.fill(left + 1, up + 1, left + width - 1, up + 14, here ? 0xFFE4E4E4 : over ? 0xFF6A6A6A : 0xFF4A4A4A);
        if (here) graphics.fill(left + 1, up + 12, left + width - 1, up + 14, 0xFF8034C4);
        graphics.drawString(font, text, left + (width - font.width(text)) / 2, up + 3, here ? 0x202020 : 0xC0C0C0, false);
    }

    private void list(GuiGraphics graphics, int mouseX, int mouseY) {
        fits = enchantments();
        top = Math.max(0, Math.min(top, fits.size() - LINES));
        int left = x + LEFT + 5, right = x + MIDDLE - 5;
        var on = Gear.enchantments(worn(place));
        if (fits.isEmpty()) {
            graphics.drawString(font, worn(place).isEmpty() ? "Nothing here" : "None for this", left + 2,
                y + GRID_Y, 0x404040, false);
            return;
        }
        for (int i = 0; i < LINES && top + i < fits.size(); i++) {
            var each = fits.get(top + i);
            int line = y + GRID_Y - 2 + i * LINE, level = on.getLevel(each);
            boolean over = mouseX >= left && mouseX < right && mouseY >= line && mouseY < line + LINE;
            boolean clash = level == 0 && on.keySet().stream().anyMatch(o -> !Enchantment.areCompatible(o, each));
            graphics.fill(left, line, right, line + LINE - 1, over ? 0xFF8034C4 : level > 0 ? 0xFFB676F0 : 0xFFAAAAAA);
            String state = level > 0 ? level + "/" + each.value().getMaxLevel() : "";
            graphics.drawString(font, font.plainSubstrByWidth(each.value().description().getString(),
                right - left - 8 - font.width(state)), left + 2, line + 2,
                over ? 0xFFFFFF : clash ? 0x666666 : 0x202020, false);
            graphics.drawString(font, state, right - 2 - font.width(state), line + 2, over ? 0xFFFFFF : 0x202020, false);
            if (over) {
                List<Component> lines = new ArrayList<>(List.of(each.value().description(),
                    Component.literal("Click for the next level, right-click for the one below").withColor(0x999999)));
                if (clash) lines.add(Component.literal("Does not go with what is on it").withColor(0xD9A441));
                graphics.renderComponentTooltip(font, lines, mouseX, mouseY);
            }
        }
    }

    /** What is there now, and with the mouse on a choice, what would change. */
    private void compare(GuiGraphics graphics, ItemStack hovered) {
        ItemStack now = worn(place), shown = hovered.isEmpty() ? now : hovered;
        int left = x + MIDDLE + 8, right = x + WIDTH - 8, line = y + GRID_Y;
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
        line += 14;
        var with = Gear.stats(shown, place.slot);
        var without = hovered.isEmpty() ? with : Gear.stats(now, place.slot);
        line = rows(graphics, with, without, line);
        for (var entry : Gear.enchantments(shown).entrySet()) {
            if (line > y + 228) break;
            graphics.drawString(font, font.plainSubstrByWidth(
                Enchantment.getFullname(entry.getKey(), entry.getIntValue()).getString(), right - left),
                left, line, 0x6A2A9E, false);
            line += 10;
        }
    }

    /** Everything worn and held together, and with the mouse on a choice, what it would change. */
    private void player(GuiGraphics graphics, ItemStack hovered) {
        List<ItemStack> now = all(), then = new ArrayList<>(now);
        if (!hovered.isEmpty()) then.set(place.ordinal(), hovered);
        int left = x + MIDDLE + 8, right = x + WIDTH - 8;
        int line = rows(graphics, Gear.totals(then), Gear.totals(now), y + GRID_Y) + 4;
        Set<String> names = new LinkedHashSet<>();
        for (ItemStack stack : then) {
            for (var entry : Gear.enchantments(stack).entrySet()) {
                names.add(Enchantment.getFullname(entry.getKey(), entry.getIntValue()).getString());
            }
        }
        for (String name : names) {
            if (line > y + 228) break;
            graphics.drawString(font, font.plainSubstrByWidth(name, right - left), left, line, 0x6A2A9E, false);
            line += 10;
        }
    }

    /** One line a stat: the name, the change if any, and the value. Returns where the next line goes. */
    private int rows(GuiGraphics graphics, Map<String, Double> with, Map<String, Double> without, int line) {
        int left = x + MIDDLE + 8, right = x + WIDTH - 8;
        Set<String> names = new LinkedHashSet<>(with.keySet());
        names.addAll(without.keySet());
        for (String name : names) {
            if (line > y + 228) break;
            double value = with.getOrDefault(name, 0.0), change = value - without.getOrDefault(name, 0.0);
            String text = number(value), delta = Math.abs(change) < 0.005 ? ""
                : (change > 0 ? "+" : "") + number(change);
            // a harder hit on the player is the one number where less is better
            boolean better = name.startsWith("A hit") ? change < 0 : change > 0;
            int edge = right - font.width(text);
            graphics.drawString(font, text, edge, line, 0x202020, false);
            if (!delta.isEmpty()) {
                edge -= font.width(delta) + 4;
                graphics.drawString(font, delta, edge, line, better ? 0x1E7A1E : 0xB02A20, false);
            }
            graphics.drawString(font, font.plainSubstrByWidth(name, edge - left - 3), left, line, 0x404040, false);
            line += 11;
        }
        return line;
    }

    private static String number(double value) {
        String out = String.format(Locale.ROOT, "%.2f", value);
        return out.contains(".") ? out.replaceAll("0+$", "").replaceAll("\\.$", "") : out;
    }

    private static boolean over(double mouseX, double mouseY, int x, int y) {
        return mouseX >= x && mouseX < x + 18 && mouseY >= y && mouseY < y + 18;
    }

    boolean clicked(double mouseX, double mouseY, int button) {
        for (Gear.Place at : Gear.Place.values()) {
            if (over(mouseX, mouseY, x + 7, y + SLOT_Y[at.ordinal()])) {
                choose(at);
                return true;
            }
        }
        if (mouseY >= y + 23 && mouseY < y + 38 && mouseX >= x + LEFT + 5) {
            if (mouseX < x + MIDDLE) {
                modifiers = mouseX >= x + LEFT + 61;
                top = 0;
            } else {
                whole = mouseX >= x + MIDDLE + 71;
            }
            return true;
        }
        if (modifiers) {
            if (mouseX < x + LEFT + 5 || mouseX >= x + MIDDLE - 5) return false;
            int at = (int) Math.floor((mouseY - y - GRID_Y + 2) / LINE);
            if (at < 0 || at >= LINES || top + at >= fits.size()) return false;
            var picked = fits.get(top + at);
            int most = picked.value().getMaxLevel(), now = Gear.enchantments(worn(place)).getLevel(picked);
            PacketDistributor.sendToServer(new CratePackets.Enchant(menu.containerId, place.ordinal(),
                picked.key().location(), Math.floorMod(now + (button == 1 ? -1 : 1), most + 1)));
            return true;
        }
        int column = (int) Math.floor((mouseX - x - LEFT - 5) / 18), row = (int) Math.floor((mouseY - y - GRID_Y + 2) / 18);
        if (column < 0 || column >= COLUMNS || row < 0 || row >= ROWS) return false;
        int at = (top + row) * COLUMNS + column;
        if (at < found.size()) equip(BuiltInRegistries.ITEM.getKey(found.get(at).getItem()).toString());
        return true;
    }

    void scroll(double amount) {
        int last = modifiers ? fits.size() - LINES : (found.size() + COLUMNS - 1) / COLUMNS - ROWS;
        top = Math.max(0, Math.min(top - (int) Math.signum(amount), Math.max(0, last)));
    }
}
