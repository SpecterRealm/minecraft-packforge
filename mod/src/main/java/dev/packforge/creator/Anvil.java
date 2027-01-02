package dev.packforge.creator;

import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.network.chat.Component;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.Items;
import net.minecraft.world.item.alchemy.PotionBrewing;

import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.WeakHashMap;

/**
 * What the anvil does. Its work is code, not recipes, so this asks every item with wear what mends it and adds the
 * things an anvil does with any of them. A mod that changes an anvil's result while the game runs is not seen.
 */
public final class Anvil {
    public static final String TYPE = "minecraft:anvil";
    // keyed on the brewing rules only because they too are made anew when the game's data is loaded again
    private static final Map<PotionBrewing, List<Recipes.Use>> READ = new WeakHashMap<>();

    private Anvil() {}

    public static synchronized List<Recipes.Use> all(PotionBrewing loaded) {
        return READ.computeIfAbsent(loaded, k -> read());
    }

    private static List<ItemStack> worn() {
        return BuiltInRegistries.ITEM.stream().map(ItemStack::new).filter(ItemStack::isDamageableItem).toList();
    }

    /** The kind, as the list of what makes things has it. */
    public static Machines.Job job(PotionBrewing loaded) {
        return new Machines.Job(TYPE, List.of(new ItemStack(Items.ANVIL), new ItemStack(Items.CHIPPED_ANVIL),
            new ItemStack(Items.DAMAGED_ANVIL)), worn());
    }

    private static List<Recipes.Use> read() {
        List<ItemStack> worn = worn();
        Map<List<Item>, List<ItemStack>> mended = new LinkedHashMap<>();
        for (ItemStack stack : worn) {
            List<Item> by = BuiltInRegistries.ITEM.stream()
                .filter(m -> stack.getItem().isValidRepairItem(stack, new ItemStack(m))).toList();
            if (!by.isEmpty()) mended.computeIfAbsent(by, k -> new ArrayList<>()).add(stack);
        }
        List<Recipes.Use> out = new ArrayList<>();
        String levels = "\nCosts experience levels";
        mended.forEach((by, items) -> out.add(use("mend/" + BuiltInRegistries.ITEM.getKey(by.get(0)), items,
            by.stream().map(ItemStack::new).toList(), "A quarter mended",
            "1\nEach one added mends a quarter of the wear" + levels)));
        out.add(use("same", worn, List.of(stand("Another the same")), "Both lots of wear left",
            "1\nAnd a little more, with the enchantments of both" + levels));
        out.add(use("book", worn, List.of(new ItemStack(Items.ENCHANTED_BOOK)), "The book's enchantments",
            "1\nThose that suit the item" + levels));
        out.add(use("name", List.of(stand("Any item")), List.of(), "A new name", "1\nTyped at the anvil" + levels));
        return out;
    }

    private static ItemStack stand(String name) {
        return Brewing.named(new ItemStack(Items.KNOWLEDGE_BOOK), Component.literal(name));
    }

    private static Recipes.Use use(String id, List<ItemStack> in, List<ItemStack> add, String made, String note) {
        List<List<ItemStack>> slots = new ArrayList<>(Collections.nCopies(Recipes.SLOTS, List.of()));
        slots.set(0, List.copyOf(in));
        slots.set(1, List.copyOf(add));
        ItemStack result = stand(made);
        return new Recipes.Use("anvil/" + id, TYPE, "anvil", note, new ItemStack(Items.ANVIL), result, slots, false, 1,
            List.of(result));
    }
}
