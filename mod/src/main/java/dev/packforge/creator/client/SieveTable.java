package dev.packforge.creator.client;

import dev.packforge.creator.Recipes;
import net.minecraft.client.gui.Font;
import net.minecraft.client.gui.GuiGraphics;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.network.chat.Component;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;

import java.util.ArrayList;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * A block's whole loot table: everything that can come out of it down the side, the meshes across, and in each cell how
 * much that mesh gives. Green marks each drop's best mesh, and a blue outline the column of the mesh that is best for
 * most drops.
 */
final class SieveTable {
    static final int WIDTH = ItemsTab.WIDTH, HEIGHT = ItemsTab.HEIGHT - 18;
    private static final List<String> MESHES = List.of("string_mesh", "flint_mesh", "iron_mesh", "golden_mesh",
        "diamond_mesh", "netherite_mesh");
    private static final int NAMES = 170, CELL = 42, HEADS_Y = 26, ROWS_Y = 46, ROW = 18, ROWS = 12;

    /** One drop: what each mesh gives of it, on average, and the words for each. */
    private record Row(ItemStack drop, Map<Item, Double> average, Map<Item, String> said) {
        double best() { return average.values().stream().mapToDouble(d -> d).max().orElse(0); }
    }

    private static final int BAR = WIDTH - 12, TRACK = ROWS * ROW, BLUE = 0xFF2F6FD0;

    private Item sorted;
    /** The drop at the top of what is in view, and the furthest it can go. */
    private int first, most;
    private boolean dragging;

    /** Forgets the sorting and page, for the next item looked at. */
    void reset() {
        sorted = null;
        first = 0;
        dragging = false;
    }

    void scroll(int by) { first = Math.max(0, Math.min(most, first + by)); }

    /** Follows the mouse while it holds the scroll bar. */
    boolean dragged(int top, double mouseY) {
        if (!dragging) return false;
        int thumb = thumb();
        double at = (mouseY - top - ROWS_Y - thumb / 2.0) / Math.max(1, TRACK - thumb);
        first = (int) Math.round(Math.max(0, Math.min(1, at)) * most);
        return true;
    }

    void released() { dragging = false; }

    private int thumb() { return Math.max(12, TRACK * ROWS / (ROWS + most)); }

    /** A name over one line or two, centered on a row. */
    private static void name(GuiGraphics graphics, Font font, ItemStack stack, int x, int y, int width) {
        var lines = font.split(stack.getHoverName(), width);
        int shown = Math.min(2, lines.size());
        for (int i = 0; i < shown; i++) {
            graphics.drawString(font, lines.get(i), x, y + (shown == 1 ? 5 : i * 9), 0x202020, false);
        }
    }

    static String block(Recipes.Use recipe) {
        return recipe.slots().get(0).stream().map(s -> BuiltInRegistries.ITEM.getKey(s.getItem()).toString())
            .sorted().toList().toString();
    }

    private static Item mesh(Recipes.Use recipe) {
        var fits = recipe.slots().get(1);
        return fits.isEmpty() ? null : fits.get(0).getItem();
    }

    private static int strength(Item mesh) {
        int at = MESHES.indexOf(BuiltInRegistries.ITEM.getKey(mesh).getPath());
        return at < 0 ? MESHES.size() : at;
    }

    private static List<Recipes.Use> of(List<Recipes.Use> all, String block) {
        return all.stream().filter(r -> mesh(r) != null && block(r).equals(block)).toList();
    }

    private static List<Item> meshes(List<Recipes.Use> of) {
        return of.stream().map(SieveTable::mesh).distinct().sorted(Comparator.comparingInt(SieveTable::strength))
            .limit((WIDTH - 12 - NAMES) / CELL).toList();
    }

    private List<Row> rows(List<Recipes.Use> of) {
        Map<String, Row> out = new LinkedHashMap<>();
        for (var recipe : of) {
            Row row = out.computeIfAbsent(BuiltInRegistries.ITEM.getKey(recipe.result().getItem()).toString(),
                key -> new Row(recipe.result(), new LinkedHashMap<>(), new LinkedHashMap<>()));
            row.average().merge(mesh(recipe), recipe.average(), Double::sum);
            row.said().merge(mesh(recipe), recipe.shape(), (a, b) -> a + " and " + b);
        }
        // by name, and by what one mesh gives once that mesh is clicked
        Comparator<Row> order = Comparator.comparing(r -> r.drop().getHoverName().getString(), String.CASE_INSENSITIVE_ORDER);
        if (sorted != null) {
            order = Comparator.comparingDouble((Row r) -> -r.average().getOrDefault(sorted, 0.0)).thenComparing(order);
        }
        return out.values().stream().sorted(order).toList();
    }

    /** Where no recipe of the block has more than one try, its numbers are chances; otherwise they are counts. */
    private static boolean chances(List<Recipes.Use> of) {
        return of.stream().allMatch(r -> r.shape().endsWith(" chance"));
    }

    private static String number(double average, boolean chance) {
        double shown = chance ? average * 100 : average;
        String text = shown >= 10 ? String.valueOf(Math.round(shown))
            : String.valueOf(Math.round(shown * (chance ? 10 : 100)) / (chance ? 10.0 : 100.0));
        if (text.endsWith(".0")) text = text.substring(0, text.length() - 2);
        return chance ? text + "%" : text;
    }

    private static Item lane(List<Row> rows, List<Item> meshes) {
        return meshes.stream().max(Comparator.comparingLong(m -> rows.stream()
            .filter(r -> r.average().getOrDefault(m, 0.0) >= r.best()).count())).orElse(null);
    }

    static ItemStack turnOf(List<ItemStack> fits) {
        return fits.isEmpty() ? ItemStack.EMPTY : fits.get((int) (System.currentTimeMillis() / 1000 % fits.size()));
    }

    /** Scrolls so that the item looked at is in view. */
    void find(List<Recipes.Use> all, String block, Item item) {
        var rows = rows(of(all, block));
        for (int i = 0; i < rows.size(); i++) {
            if (rows.get(i).drop().is(item)) first = Math.max(0, Math.min(i, rows.size() - ROWS));
        }
    }

    void render(GuiGraphics graphics, Font font, List<Recipes.Use> all, String block, Item chosen, int left, int top,
                int mouseX, int mouseY, List<Component> tip) {
        var of = of(all, block);
        if (of.isEmpty()) return;
        var meshes = meshes(of);
        var rows = rows(of);
        boolean chance = chances(of);
        Item lane = lane(rows, meshes);
        most = Math.max(0, rows.size() - ROWS);
        first = Math.min(first, most);
        int end = Math.min(rows.size(), first + ROWS);

        int x = left + 6, heads = top + HEADS_Y;
        ItemStack in = turnOf(of.get(0).slots().get(0));
        CrateScreen.slot(graphics, x, heads);
        graphics.renderItem(in, x + 1, heads + 1);
        name(graphics, font, in, x + 21, heads, NAMES - 23);
        if (mouseX >= x && mouseX < x + NAMES && mouseY >= heads && mouseY < heads + 18) tip.addAll(Tips.item(in));
        for (int i = 0; i < meshes.size(); i++) {
            int sx = x + NAMES + i * CELL + (CELL - 18) / 2;
            CrateScreen.slot(graphics, sx, heads);
            if (meshes.get(i) == sorted) graphics.fill(sx + 1, heads + 1, sx + 17, heads + 17, 0xFFB676F0);
            graphics.renderItem(new ItemStack(meshes.get(i)), sx + 1, heads + 1);
            if (mouseX >= sx && mouseX < sx + 18 && mouseY >= heads && mouseY < heads + 18) {
                tip.addAll(Tips.item(new ItemStack(meshes.get(i))));
                if (meshes.get(i) == lane) tip.add(Component.literal("Best for the most drops").withColor(0x5599FF));
                tip.add(Component.literal("Click to sort by it").withColor(0x999999));
            }
        }
        for (int at = first; at < end; at++) {
            Row row = rows.get(at);
            int y = top + ROWS_Y + (at - first) * ROW;
            if (row.drop().is(chosen)) graphics.fill(x, y, x + NAMES - 2, y + 17, 0xFFB676F0);
            else if (at % 2 == 1) graphics.fill(x, y, x + NAMES + meshes.size() * CELL, y + 17, 0x18000000);
            graphics.renderItem(row.drop(), x + 1, y);
            name(graphics, font, row.drop(), x + 19, y, NAMES - 21);
            if (mouseX >= x && mouseX < x + NAMES && mouseY >= y && mouseY < y + ROW) tip.addAll(Tips.item(row.drop()));
            for (int i = 0; i < meshes.size(); i++) {
                int sx = x + NAMES + i * CELL;
                Double average = row.average().get(meshes.get(i));
                if (average != null && average >= row.best()) graphics.fill(sx + 1, y, sx + CELL - 1, y + 17, 0xFF8FCB8F);
                String text = average == null ? "-" : number(average, chance);
                graphics.drawString(font, text, sx + (CELL - font.width(text)) / 2, y + 4,
                    average == null ? 0x909090 : 0x202020, false);
                if (average != null && mouseX >= sx && mouseX < sx + CELL && mouseY >= y && mouseY < y + ROW) {
                    tip.add(row.drop().getHoverName());
                    tip.add(new ItemStack(meshes.get(i)).getHoverName().copy().withColor(0xAAAAAA));
                    tip.add(Component.literal(row.said().get(meshes.get(i))).withColor(0xAAAAAA));
                }
            }
        }
        int column = meshes.indexOf(lane);
        if (column >= 0) {
            int cx = x + NAMES + column * CELL, from = heads - 3, to = top + ROWS_Y + (end - first) * ROW + 1;
            graphics.fill(cx - 1, from, cx + CELL + 1, from + 2, BLUE);
            graphics.fill(cx - 1, to - 1, cx + CELL + 1, to + 1, BLUE);
            graphics.fill(cx - 1, from, cx + 1, to, BLUE);
            graphics.fill(cx + CELL - 1, from, cx + CELL + 1, to, BLUE);
        }
        if (most > 0) {
            int bar = left + BAR, from = top + ROWS_Y + (TRACK - thumb()) * first / most;
            graphics.fill(bar, top + ROWS_Y, bar + 6, top + ROWS_Y + TRACK, 0xFF555555);
            graphics.fill(bar, from, bar + 6, from + thumb(), 0xFF8034C4);
        }
        int foot = top + ROWS_Y + ROWS * ROW + 3;
        graphics.drawString(font, chance ? "Chance per go" : "Average per block", x, foot, 0x404040, false);
        graphics.drawString(font, "Green: best mesh", x + NAMES, foot, 0x2E7D32, false);
        graphics.drawString(font, "Blue: best for most", x + NAMES + 108, foot, 0x2F6FD0, false);
    }

    /** An item clicked to look up; empty where the click changed the table or hit nothing. */
    ItemStack clicked(List<Recipes.Use> all, String block, int left, int top, double mouseX, double mouseY, int button) {
        var of = of(all, block);
        if (of.isEmpty()) return ItemStack.EMPTY;
        var meshes = meshes(of);
        var rows = rows(of);
        int x = left + 6, heads = top + HEADS_Y;
        if (mouseY >= heads && mouseY < heads + 18) {
            if (mouseX >= x && mouseX < x + NAMES - 2) return turnOf(of.get(0).slots().get(0));
            int i = (int) Math.floor((mouseX - x - NAMES) / CELL);
            if (i < 0 || i >= meshes.size()) return ItemStack.EMPTY;
            if (button == 1) return new ItemStack(meshes.get(i));
            sorted = sorted == meshes.get(i) ? null : meshes.get(i);
            first = 0;
            return ItemStack.EMPTY;
        }
        if (mouseY >= top + ROWS_Y && mouseY < top + ROWS_Y + TRACK) {
            if (most > 0 && mouseX >= left + BAR - 1) {
                dragging = true;
                dragged(top, mouseY);
                return ItemStack.EMPTY;
            }
            int at = first + (int) ((mouseY - top - ROWS_Y) / ROW);
            return mouseX >= x && mouseX < x + NAMES && at < rows.size() ? rows.get(at).drop() : ItemStack.EMPTY;
        }
        return ItemStack.EMPTY;
    }
}
