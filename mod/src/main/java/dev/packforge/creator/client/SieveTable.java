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
 * much that mesh gives. Green marks each drop's best mesh, and a blue frame the mesh that is best for most drops.
 */
final class SieveTable {
    static final int WIDTH = 356, HEIGHT = 222;
    private static final List<String> MESHES = List.of("string_mesh", "flint_mesh", "iron_mesh", "golden_mesh",
        "diamond_mesh", "netherite_mesh");
    private static final int NAMES = 132, CELL = 36, HEADS_Y = 24, ROWS_Y = 44, ROW = 18, ROWS = 9;

    /** One drop: what each mesh gives of it, on average, and the words for each. */
    private record Row(ItemStack drop, Map<Item, Double> average, Map<Item, String> said) {
        double best() { return average.values().stream().mapToDouble(d -> d).max().orElse(0); }
    }

    private Item sorted;
    private int page, pages = 1;

    /** Forgets the sorting and page, for the next item looked at. */
    void reset() {
        sorted = null;
        page = 0;
    }

    void scroll(int by) { page += by; }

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
            .limit((WIDTH - 8 - NAMES) / CELL).toList();
    }

    private List<Row> rows(List<Recipes.Use> of) {
        Map<String, Row> out = new LinkedHashMap<>();
        for (var recipe : of) {
            Row row = out.computeIfAbsent(BuiltInRegistries.ITEM.getKey(recipe.result().getItem()).toString(),
                key -> new Row(recipe.result(), new LinkedHashMap<>(), new LinkedHashMap<>()));
            row.average().merge(mesh(recipe), recipe.average(), Double::sum);
            row.said().merge(mesh(recipe), recipe.shape(), (a, b) -> a + " and " + b);
        }
        Comparator<Row> order = Comparator.comparingDouble((Row r) -> -r.best());
        if (sorted != null) {
            order = Comparator.comparingDouble((Row r) -> -r.average().getOrDefault(sorted, 0.0)).thenComparing(order);
        }
        return out.values().stream().sorted(order.thenComparing(r -> r.drop().getHoverName().getString())).toList();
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

    /** Turns to the page that holds the item, so that the one looked at is in view. */
    void find(List<Recipes.Use> all, String block, Item item) {
        var rows = rows(of(all, block));
        for (int i = 0; i < rows.size(); i++) {
            if (rows.get(i).drop().is(item)) page = i / ROWS;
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
        pages = Math.max(1, (rows.size() + ROWS - 1) / ROWS);
        page = Math.floorMod(page, pages);

        int x = left + 4, heads = top + HEADS_Y;
        ItemStack in = turnOf(of.get(0).slots().get(0));
        CrateScreen.slot(graphics, x, heads);
        graphics.renderItem(in, x + 1, heads + 1);
        graphics.drawString(font, font.plainSubstrByWidth(in.getHoverName().getString(), NAMES - 22), x + 21, heads + 5,
            0x202020, false);
        if (mouseX >= x && mouseX < x + NAMES && mouseY >= heads && mouseY < heads + 18) tip.addAll(Tips.item(in));
        for (int i = 0; i < meshes.size(); i++) {
            int sx = x + NAMES + i * CELL + (CELL - 18) / 2;
            if (meshes.get(i) == lane) graphics.fill(sx - 2, heads - 2, sx + 20, heads + 20, 0xFF2F6FD0);
            CrateScreen.slot(graphics, sx, heads);
            if (meshes.get(i) == sorted) graphics.fill(sx + 1, heads + 1, sx + 17, heads + 17, 0xFFB676F0);
            graphics.renderItem(new ItemStack(meshes.get(i)), sx + 1, heads + 1);
            if (mouseX >= sx && mouseX < sx + 18 && mouseY >= heads && mouseY < heads + 18) {
                tip.addAll(Tips.item(new ItemStack(meshes.get(i))));
                if (meshes.get(i) == lane) tip.add(Component.literal("Best for the most drops").withColor(0x5599FF));
                tip.add(Component.literal("Click to sort by it").withColor(0x999999));
            }
        }
        for (int at = page * ROWS; at < Math.min(rows.size(), (page + 1) * ROWS); at++) {
            Row row = rows.get(at);
            int y = top + ROWS_Y + (at - page * ROWS) * ROW;
            if (row.drop().is(chosen)) graphics.fill(x, y, x + NAMES - 2, y + 17, 0xFFB676F0);
            else if (at % 2 == 1) graphics.fill(x, y, x + NAMES + meshes.size() * CELL, y + 17, 0x18000000);
            graphics.renderItem(row.drop(), x + 1, y);
            graphics.drawString(font, font.plainSubstrByWidth(row.drop().getHoverName().getString(), NAMES - 22), x + 19,
                y + 4, 0x202020, false);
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
        int foot = top + ROWS_Y + ROWS * ROW + 3;
        graphics.drawString(font, chance ? "Chance per go" : "Average per block", x, foot, 0x404040, false);
        graphics.drawString(font, "Green: best mesh", x + NAMES, foot, 0x2E7D32, false);
        if (pages > 1) {
            CrateScreen.flat(graphics, font, left + WIDTH - 84, foot, 80,
                "Page " + (page + 1) + " of " + pages, mouseX, mouseY);
        }
    }

    /** An item clicked to look up; empty where the click changed the table or hit nothing. */
    ItemStack clicked(List<Recipes.Use> all, String block, int left, int top, double mouseX, double mouseY, int button) {
        var of = of(all, block);
        if (of.isEmpty()) return ItemStack.EMPTY;
        var meshes = meshes(of);
        var rows = rows(of);
        int x = left + 4, heads = top + HEADS_Y;
        if (mouseY >= heads && mouseY < heads + 18) {
            if (mouseX >= x && mouseX < x + NAMES - 2) return turnOf(of.get(0).slots().get(0));
            int i = (int) Math.floor((mouseX - x - NAMES) / CELL);
            if (i < 0 || i >= meshes.size()) return ItemStack.EMPTY;
            if (button == 1) return new ItemStack(meshes.get(i));
            sorted = sorted == meshes.get(i) ? null : meshes.get(i);
            page = 0;
            return ItemStack.EMPTY;
        }
        int at = page * ROWS + (int) Math.floor((mouseY - top - ROWS_Y) / ROW);
        if (mouseY >= top + ROWS_Y && mouseY < top + ROWS_Y + ROWS * ROW) {
            return mouseX >= x && mouseX < x + NAMES && at < rows.size() ? rows.get(at).drop() : ItemStack.EMPTY;
        }
        int foot = top + ROWS_Y + ROWS * ROW + 3;
        if (pages > 1 && mouseY >= foot && mouseY < foot + 16 && mouseX >= left + WIDTH - 84) page++;
        return ItemStack.EMPTY;
    }
}
