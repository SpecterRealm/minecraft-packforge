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
 * A sieve's loot table: a block and a mesh go in, and everything that can come out is listed with its chance, as one
 * recipe for each drop would not show. The blocks are paged by the caller; the meshes for a block stand beside it.
 */
final class SieveView {
    private static final List<String> MESHES = List.of("string_mesh", "flint_mesh", "iron_mesh", "golden_mesh",
        "diamond_mesh", "netherite_mesh");
    private static final int COLUMNS = 3, CELL = 45, DROPS_Y = 22;

    /** What was clicked: an item to look up, or nothing where the click only changed this view. */
    record Click(ItemStack open) {}

    private Item mesh;
    private int page, pages = 1;

    /** Forgets the mesh and page picked, for the next item looked at. */
    void reset() {
        mesh = null;
        page = 0;
    }

    static String block(Recipes.Use recipe) {
        return recipe.slots().get(0).stream().map(s -> BuiltInRegistries.ITEM.getKey(s.getItem()).toString())
            .sorted().toList().toString();
    }

    private static Item mesh(Recipes.Use recipe) {
        var fits = recipe.slots().get(1);
        return fits.isEmpty() ? null : fits.get(0).getItem();
    }

    /** One block's meshes, weakest first. */
    private static Map<Item, List<Recipes.Use>> meshes(List<Recipes.Use> all, String block) {
        Map<Item, List<Recipes.Use>> out = new LinkedHashMap<>();
        all.stream().filter(r -> mesh(r) != null && block(r).equals(block))
            .sorted(Comparator.comparingInt((Recipes.Use r) -> {
                int at = MESHES.indexOf(BuiltInRegistries.ITEM.getKey(mesh(r)).getPath());
                return at < 0 ? MESHES.size() : at;
            })).forEach(r -> out.computeIfAbsent(mesh(r), m -> new ArrayList<>()).add(r));
        return out;
    }

    /** The mesh picked; before that, the one looked at, or the first that gives the item looked at. */
    private Item shown(Map<Item, List<Recipes.Use>> meshes, Item chosen) {
        if (meshes.containsKey(mesh)) return mesh;
        if (meshes.containsKey(chosen)) return chosen;
        return meshes.entrySet().stream().filter(e -> e.getValue().stream().anyMatch(r -> r.result().is(chosen)))
            .map(Map.Entry::getKey).findFirst().orElse(meshes.keySet().iterator().next());
    }

    private static List<Recipes.Use> drops(List<Recipes.Use> of) {
        return of.stream().sorted(Comparator.comparingDouble((Recipes.Use r) -> -r.average())
            .thenComparing(Recipes.Use::id)).toList();
    }

    private static ItemStack turnOf(List<ItemStack> fits) {
        return fits.isEmpty() ? ItemStack.EMPTY : fits.get((int) (System.currentTimeMillis() / 1000 % fits.size()));
    }

    /** One try reads as a chance, more as the number a block gives on average. */
    private static String odds(Recipes.Use drop) {
        String note = drop.shape();
        if (note.endsWith(" chance")) return note.replace(" chance", "").replace(".0%", "%");
        return "x" + Math.round(drop.average() * 100) / 100.0;
    }

    void render(GuiGraphics graphics, Font font, List<Recipes.Use> all, String block, Item chosen, int left, int top,
                int rows, int mouseX, int mouseY, List<Component> tip) {
        var meshes = meshes(all, block);
        if (meshes.isEmpty()) return;
        Item picked = shown(meshes, chosen);
        ItemStack in = turnOf(meshes.get(picked).get(0).slots().get(0));
        CrateScreen.slot(graphics, left, top);
        graphics.renderItem(in, left + 1, top + 1);
        if (over(mouseX, mouseY, left, top)) tip.addAll(Tips.item(in));
        int i = 0;
        for (var entry : meshes.entrySet()) {
            int x = left + 21 + i++ * 19;
            ItemStack stack = new ItemStack(entry.getKey());
            CrateScreen.slot(graphics, x, top);
            if (entry.getKey() == picked) graphics.fill(x + 1, top + 1, x + 17, top + 17, 0xFFB676F0);
            // green: this mesh gives the item looked at
            else if (entry.getValue().stream().anyMatch(r -> r.result().is(chosen))) {
                graphics.fill(x + 1, top + 1, x + 17, top + 17, 0xFF55AA55);
            }
            graphics.renderItem(stack, x + 1, top + 1);
            if (over(mouseX, mouseY, x, top)) tip.addAll(Tips.item(stack));
        }
        var drops = drops(meshes.get(picked));
        int room = rows * COLUMNS;
        pages = Math.max(1, (drops.size() + room - 1) / room);
        page = Math.floorMod(page, pages);
        for (int at = page * room; at < Math.min(drops.size(), (page + 1) * room); at++) {
            var drop = drops.get(at);
            int x = left + at % COLUMNS * CELL, y = top + DROPS_Y + (at - page * room) / COLUMNS * 18;
            CrateScreen.slot(graphics, x, y);
            if (drop.result().is(chosen)) graphics.fill(x + 1, y + 1, x + 17, y + 17, 0xFFB676F0);
            graphics.renderItem(drop.result(), x + 1, y + 1);
            graphics.drawString(font, font.plainSubstrByWidth(odds(drop), CELL - 19), x + 19, y + 5, 0x202020, false);
            if (mouseX >= x && mouseX < x + CELL && mouseY >= y && mouseY < y + 18) {
                tip.addAll(Tips.item(drop.result()));
                tip.add(Component.literal(drop.shape()).withColor(0xAAAAAA));
            }
        }
        if (pages > 1) {
            graphics.drawString(font, "More: " + (page + 1) + " of " + pages, left, top + DROPS_Y + rows * 18 + 2,
                0x8034C4, false);
        }
    }

    /** Null where the click was on nothing here. */
    Click clicked(List<Recipes.Use> all, String block, Item chosen, int left, int top, int rows, double mouseX,
                  double mouseY, int button) {
        var meshes = meshes(all, block);
        if (meshes.isEmpty()) return null;
        Item picked = shown(meshes, chosen);
        if (over(mouseX, mouseY, left, top)) return new Click(turnOf(meshes.get(picked).get(0).slots().get(0)));
        int i = 0;
        for (Item item : meshes.keySet()) {
            if (!over(mouseX, mouseY, left + 21 + i++ * 19, top)) continue;
            // a left click puts the mesh in, a right click looks it up
            if (button == 1) return new Click(new ItemStack(item));
            mesh = item;
            page = 0;
            return new Click(ItemStack.EMPTY);
        }
        var drops = drops(meshes.get(picked));
        int room = rows * COLUMNS;
        for (int at = page * room; at < Math.min(drops.size(), (page + 1) * room); at++) {
            int x = left + at % COLUMNS * CELL, y = top + DROPS_Y + (at - page * room) / COLUMNS * 18;
            if (mouseX >= x && mouseX < x + CELL && mouseY >= y && mouseY < y + 18) {
                return new Click(drops.get(at).result());
            }
        }
        int more = top + DROPS_Y + rows * 18;
        if (pages > 1 && mouseY >= more && mouseY < more + 12 && mouseX >= left && mouseX < left + 134) {
            page++;
            return new Click(ItemStack.EMPTY);
        }
        return null;
    }

    void scroll(int by) { page += by; }

    private static boolean over(double mouseX, double mouseY, int x, int y) {
        return mouseX >= x && mouseX < x + 18 && mouseY >= y && mouseY < y + 18;
    }
}
