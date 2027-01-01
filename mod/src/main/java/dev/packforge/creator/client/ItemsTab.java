package dev.packforge.creator.client;

import dev.packforge.creator.CrateMenu;
import dev.packforge.creator.Gear;
import dev.packforge.creator.Recipes;
import dev.packforge.creator.Removals;
import dev.packforge.creator.Uses;
import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.Font;
import net.minecraft.client.gui.GuiGraphics;
import net.minecraft.client.gui.components.EditBox;
import net.minecraft.core.component.DataComponents;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.world.item.BlockItem;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.Items;
import net.neoforged.fml.loading.FMLPaths;

import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.Set;
import java.util.stream.Collectors;

/**
 * Looking items up: which to list on the left, the list a page at a time, and for the chosen one what it is, what
 * makes and uses it, and whether the pack is to lose it.
 */
final class ItemsTab {
    private static final int COLUMNS = 6, ROWS = 10, LEFT = 90, MIDDLE = 208, WIDTH = 356, ICONS = 7;
    private static final int GRID_Y = 24, PAGER_Y = 214, USES_ROWS = 2;
    private static ItemStack chosen = ItemStack.EMPTY;
    private static boolean flaggedOnly;
    private static String mod = "";

    private final Font font;
    private final Removals removals = new Removals(FMLPaths.CONFIGDIR.get());
    private final List<ItemStack> all = BuiltInRegistries.ITEM.stream().filter(i -> i != Items.AIR)
        .map(ItemStack::new).toList();
    private final List<String> mods = all.stream().map(s -> id(s).getNamespace()).distinct().sorted().toList();
    private List<ItemStack> found = all;
    private Recipes recipes = new Recipes(List.of(), List.of());
    private Uses uses = new Uses(List.of(), List.of(), List.of());
    private int x, y, page, usesTop, madeY, usesY;
    private boolean picking;
    final EditBox search;

    ItemsTab(Font font) {
        this.font = font;
        search = new EditBox(font, 0, 0, WIDTH, 16, Component.literal("Search items"));
        search.setHint(Component.literal("Search items"));
        search.setResponder(text -> filter());
    }

    EditBox place(int x, int y) {
        this.x = x;
        this.y = y;
        search.setX(x);
        search.setY(y + 1);
        filter();
        look(chosen);
        return search;
    }

    void show(boolean visible) {
        search.visible = visible;
        picking = false;
    }

    private static ResourceLocation id(ItemStack stack) { return BuiltInRegistries.ITEM.getKey(stack.getItem()); }

    private void filter() {
        String wanted = search.getValue().strip().toLowerCase(Locale.ROOT);
        found = all.stream()
            .filter(s -> !flaggedOnly || removals.flagged(id(s).toString()))
            .filter(s -> mod.isEmpty() || id(s).getNamespace().equals(mod))
            .filter(s -> wanted.isEmpty() || CrateMenu.matches(s, wanted))
            .toList();
        page = 0;
    }

    private int pages() { return Math.max(1, (found.size() + COLUMNS * ROWS - 1) / (COLUMNS * ROWS)); }

    private void turn(int by) { page = Math.floorMod(page + by, pages()); }

    /** Makes this the item in view and reads its recipes. */
    private void look(ItemStack stack) {
        chosen = stack;
        usesTop = 0;
        if (stack.isEmpty()) return;
        var level = Minecraft.getInstance().level;
        Set<Item> removed = removals.all().keySet().stream()
            .map(key -> BuiltInRegistries.ITEM.get(ResourceLocation.parse(key))).collect(Collectors.toSet());
        recipes = Recipes.of(stack.getItem(), level.getRecipeManager().getRecipes(), level.registryAccess(), removed);
        uses = Uses.of(stack);
    }

    void render(GuiGraphics graphics, int mouseX, int mouseY) {
        CrateScreen.panel(graphics, x, y + 18, LEFT, 222);
        CrateScreen.panel(graphics, x + LEFT, y + 18, MIDDLE - LEFT, 222);
        CrateScreen.panel(graphics, x + MIDDLE, y + 18, WIDTH - MIDDLE, 222);
        List<Component> tip = new ArrayList<>();

        CrateScreen.flat(graphics, font, x + 6, y + 24, LEFT - 12, (flaggedOnly ? "" : "> ") + "All items", mouseX, mouseY);
        CrateScreen.flat(graphics, font, x + 6, y + 42, LEFT - 12,
            (flaggedOnly ? "> " : "") + "Flagged " + removals.all().size(), mouseX, mouseY);
        CrateScreen.flat(graphics, font, x + 6, y + 68, LEFT - 12, mod.isEmpty() ? "Every mod" : mod, mouseX, mouseY);
        graphics.drawString(font, found.size() + (found.size() == 1 ? " item" : " items"), x + 8, y + 90, 0x666666, false);
        if (picking) {
            int line = y + 110;
            for (var part : font.split(Component.literal("Click the item to use instead of "
                    + chosen.getHoverName().getString()), LEFT - 14)) {
                graphics.drawString(font, part, x + 8, line, 0x8034C4, false);
                line += 10;
            }
        }

        for (int i = 0; i < COLUMNS * ROWS; i++) {
            int sx = x + LEFT + 5 + i % COLUMNS * 18, sy = y + GRID_Y + i / COLUMNS * 18, at = page * COLUMNS * ROWS + i;
            CrateScreen.slot(graphics, sx, sy);
            if (at >= found.size()) continue;
            ItemStack stack = found.get(at);
            if (stack.is(chosen.getItem())) graphics.fill(sx + 1, sy + 1, sx + 17, sy + 17, 0xFFB676F0);
            else if (removals.flagged(id(stack).toString())) graphics.fill(sx + 1, sy + 1, sx + 17, sy + 17, 0xFFC0504A);
            graphics.renderItem(stack, sx + 1, sy + 1);
            if (over(mouseX, mouseY, sx, sy)) tip.add(stack.getHoverName());
        }
        int left = x + LEFT + 5, right = x + MIDDLE - 5;
        CrateScreen.flat(graphics, font, left, y + PAGER_Y, 20, "<", mouseX, mouseY);
        CrateScreen.flat(graphics, font, right - 20, y + PAGER_Y, 20, ">", mouseX, mouseY);
        String text = (page + 1) + " of " + pages();
        graphics.drawString(font, text, (left + right - font.width(text)) / 2, y + PAGER_Y + 4, 0x404040, false);

        details(graphics, mouseX, mouseY, tip);
        if (!tip.isEmpty()) {
            graphics.renderTooltip(font, tip.stream().flatMap(c -> font.split(c, 190).stream()).toList(), mouseX, mouseY);
        }
    }

    private void details(GuiGraphics graphics, int mouseX, int mouseY, List<Component> tip) {
        int left = x + MIDDLE + 7, right = x + WIDTH - 7, line = y + 24;
        if (chosen.isEmpty()) {
            graphics.drawString(font, "Click an item", left, line, 0x404040, false);
            return;
        }
        line = text(graphics, chosen.getHoverName().getString(), left, right, line, 0x202020);
        line = text(graphics, id(chosen).toString(), left, right, line, 0x6A2A9E) + 2;
        for (String fact : facts()) line = text(graphics, fact, left, right, line, 0x404040);

        madeY = line + 3;
        int ways = recipes.makes().size();
        graphics.drawString(font, ways == 0 ? "No recipe makes it" : "Made " + (ways == 1 ? "one way" : ways + " ways"),
            left, madeY, 0x202020, false);
        if (ways > 0) {
            var first = recipes.makes().get(0);
            for (int i = 0; i < Math.min(ICONS, first.from().size()); i++) {
                graphics.renderItem(first.from().get(i), left + i * 18, madeY + 10);
            }
            if (mouseX >= left && mouseX < right && mouseY >= madeY && mouseY < madeY + 27) {
                for (var way : recipes.makes().stream().limit(6).toList()) {
                    tip.add(Component.literal(way.kind() + ": " + way.from().stream()
                        .map(s -> s.getHoverName().getString()).distinct().collect(Collectors.joining(", "))));
                }
                if (ways > 6) tip.add(Component.literal("and " + (ways - 6) + " more"));
            }
        }

        usesY = madeY + (ways > 0 ? 30 : 13);
        var used = recipes.uses();
        long breaking = used.stream().filter(Recipes.Use::breaks).count();
        graphics.drawString(font, used.isEmpty() ? "No recipe uses it" : "Used in " + used.size()
            + (used.size() == 1 ? " recipe" : " recipes"), left, usesY, 0x202020, false);
        int rows = (used.size() + ICONS - 1) / ICONS;
        usesTop = Math.max(0, Math.min(usesTop, rows - USES_ROWS));
        for (int i = 0; i < ICONS * USES_ROWS && usesTop * ICONS + i < used.size(); i++) {
            var use = used.get(usesTop * ICONS + i);
            int sx = left + i % ICONS * 18, sy = usesY + 10 + i / ICONS * 18;
            if (use.breaks()) graphics.fill(sx - 1, sy - 1, sx + 17, sy + 17, 0xFFE09A94);
            graphics.renderItem(use.result(), sx, sy);
            if (over(mouseX, mouseY, sx - 1, sy - 1)) {
                tip.add(use.result().isEmpty() ? Component.literal(use.id()) : use.result().getHoverName().copy());
                tip.add(Component.literal(use.kind()).withColor(0x999999));
                tip.add(Component.literal(use.breaks() ? "Nothing else fits: it would break"
                    : "Something else fits: it still works").withColor(use.breaks() ? 0xFF6055 : 0x55FF55));
            }
        }
        if (rows > USES_ROWS) {
            String more = (usesTop + 1) + "/" + (rows - USES_ROWS + 1);
            graphics.drawString(font, more, right - font.width(more), usesY, 0x666666, false);
        }

        String key = id(chosen).toString();
        if (!removals.flagged(key)) {
            CrateScreen.flat(graphics, font, left, y + 218, right - left, "Flag for removal", mouseX, mouseY);
            return;
        }
        String instead = removals.substitute(key);
        String after = breaking == 0 ? "Flagged: no recipe breaks" : "Flagged: breaks " + breaking;
        graphics.drawString(font, after, left, y + 188, 0x8A1C12, false);
        CrateScreen.flat(graphics, font, left, y + 199, right - left, instead.isEmpty() ? "Choose a substitute"
            : "Use " + new ItemStack(BuiltInRegistries.ITEM.get(ResourceLocation.parse(instead))).getHoverName()
                .getString(), mouseX, mouseY);
        CrateScreen.flat(graphics, font, left, y + 218, right - left, "Keep this item", mouseX, mouseY);
    }

    /** What the item is and does, in a few lines. */
    private List<String> facts() {
        List<String> out = new ArrayList<>();
        var slot = Minecraft.getInstance().player.getEquipmentSlotForItem(chosen);
        Gear.stats(chosen, slot).forEach((stat, value) -> {
            if (out.size() < 4 && !stat.equals("Enchantability") && !stat.endsWith(" x")) {
                out.add(GearTab.SHORT.getOrDefault(stat, stat) + " " + GearTab.number(value));
            }
        });
        if (!uses.digs().isEmpty()) {
            out.add("Digs " + String.join(", ", uses.digs()) + (uses.tiers().isEmpty() ? "" : ", " + uses.tier() + " tier"));
        }
        var food = chosen.get(DataComponents.FOOD);
        if (food != null) out.add("Food: " + food.nutrition() + " hunger");
        int burn = chosen.getBurnTime(null);
        if (burn > 0) out.add("Fuel: smelts " + GearTab.number(burn / 200.0));
        if (chosen.getItem() instanceof BlockItem) out.add("Places a block");
        if (chosen.getMaxStackSize() > 1) out.add("Stacks to " + chosen.getMaxStackSize());
        return out.stream().limit(5).toList();
    }

    private int text(GuiGraphics graphics, String text, int left, int right, int line, int color) {
        graphics.drawString(font, font.plainSubstrByWidth(text, right - left), left, line, color, false);
        return line + 10;
    }

    private static boolean over(double mouseX, double mouseY, int x, int y) {
        return mouseX >= x && mouseX < x + 18 && mouseY >= y && mouseY < y + 18;
    }

    private static boolean button(double mouseX, double mouseY, int x, int y, int width) {
        return mouseX >= x && mouseX < x + width && mouseY >= y && mouseY < y + 16;
    }

    boolean clicked(double mouseX, double mouseY) {
        if (button(mouseX, mouseY, x + 6, y + 24, LEFT - 12) || button(mouseX, mouseY, x + 6, y + 42, LEFT - 12)) {
            flaggedOnly = mouseY >= y + 42;
            filter();
            return true;
        }
        if (button(mouseX, mouseY, x + 6, y + 68, LEFT - 12)) {
            int next = mods.indexOf(mod) + 1;
            mod = next < mods.size() ? mods.get(next) : "";
            filter();
            return true;
        }
        int left = x + LEFT + 5, right = x + MIDDLE - 5;
        if (button(mouseX, mouseY, left, y + PAGER_Y, 20)) { turn(-1); return true; }
        if (button(mouseX, mouseY, right - 20, y + PAGER_Y, 20)) { turn(1); return true; }
        int column = (int) Math.floor((mouseX - left) / 18), row = (int) Math.floor((mouseY - y - GRID_Y) / 18);
        if (column >= 0 && column < COLUMNS && row >= 0 && row < ROWS) {
            int at = page * COLUMNS * ROWS + row * COLUMNS + column;
            if (at >= found.size()) return true;
            ItemStack picked = found.get(at);
            if (picking && !picked.is(chosen.getItem())) {
                removals.flag(id(chosen).toString(), id(picked).toString());
                look(chosen);
            } else if (!picking) {
                look(picked);
            }
            picking = false;
            return true;
        }
        if (chosen.isEmpty() || mouseX < x + MIDDLE + 7 || mouseX >= x + WIDTH - 7) return false;
        String key = id(chosen).toString();
        if (mouseY >= y + 218 && mouseY < y + 234) {
            if (removals.flagged(key)) removals.keep(key);
            else removals.flag(key, "");
        } else if (removals.flagged(key) && mouseY >= y + 199 && mouseY < y + 215) {
            picking = true;
            return true;
        } else {
            return false;
        }
        picking = false;
        look(chosen);
        if (flaggedOnly) filter();
        return true;
    }

    void scroll(double mouseX, double amount) {
        int step = -(int) Math.signum(amount);
        if (step == 0) return;
        if (mouseX >= x + MIDDLE) usesTop += step;
        else if (mouseX >= x + LEFT) turn(step);
    }
}
