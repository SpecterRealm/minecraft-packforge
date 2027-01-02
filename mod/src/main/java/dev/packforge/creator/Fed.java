package dev.packforge.creator;

import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.network.chat.Component;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.Items;
import net.minecraft.world.item.alchemy.PotionBrewing;
import net.minecraft.world.item.crafting.RecipeType;
import net.neoforged.neoforge.registries.datamaps.builtin.NeoForgeDataMaps;

import java.text.DecimalFormat;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Map;
import java.util.TreeMap;
import java.util.WeakHashMap;

/**
 * What the composter and a furnace's fire take. Neither is a recipe, so this asks every item; the ones that do the same
 * share a row.
 */
public final class Fed {
    public static final String COMPOST = "minecraft:composting", FUEL = "minecraft:fuel";
    // keyed on the brewing rules only because they too are made anew when the game's data is loaded again
    private static final Map<PotionBrewing, List<Recipes.Use>> COMPOSTED = new WeakHashMap<>(),
        BURNT = new WeakHashMap<>();

    private Fed() {}

    public static synchronized List<Recipes.Use> compost(PotionBrewing loaded) {
        return COMPOSTED.computeIfAbsent(loaded, k -> {
            Map<Integer, List<ItemStack>> by = new TreeMap<>();
            for (var item : BuiltInRegistries.ITEM) {
                var takes = BuiltInRegistries.ITEM.wrapAsHolder(item).getData(NeoForgeDataMaps.COMPOSTABLES);
                if (takes != null) add(by, Math.round(takes.chance() * 100), new ItemStack(item));
            }
            List<Recipes.Use> out = new ArrayList<>();
            by.forEach((chance, items) -> out.add(use(COMPOST, chance, items, Items.COMPOSTER,
                new ItemStack(Items.BONE_MEAL), chance + "% chance\nTo raise the pile a layer; a full one gives bone meal")));
            return out;
        });
    }

    public static synchronized List<Recipes.Use> fuel(PotionBrewing loaded) {
        return BURNT.computeIfAbsent(loaded, k -> {
            Map<Integer, List<ItemStack>> by = new TreeMap<>();
            for (var item : BuiltInRegistries.ITEM) {
                ItemStack stack = new ItemStack(item);
                int ticks = stack.isEmpty() ? 0 : stack.getBurnTime(RecipeType.SMELTING);
                if (ticks > 0) add(by, ticks, stack);
            }
            List<Recipes.Use> out = new ArrayList<>();
            by.forEach((ticks, items) -> {
                // a furnace takes 200 ticks, ten seconds, for each item
                String smelts = new DecimalFormat("0.##").format(ticks / 200.0);
                out.add(use(FUEL, ticks, items, Items.FURNACE,
                    Brewing.named(new ItemStack(Items.KNOWLEDGE_BOOK), Component.literal("Heat")),
                    smelts + (ticks == 200 ? " item" : " items")
                        + "\nSmelted by each one, in " + new DecimalFormat("0.##").format(ticks / 20.0) + " seconds"));
            });
            return out;
        });
    }

    /** The kinds, as the list of what makes things has them. */
    public static List<Machines.Job> jobs(PotionBrewing loaded) {
        return List.of(
            new Machines.Job(COMPOST, List.of(new ItemStack(Items.COMPOSTER)), List.of(new ItemStack(Items.BONE_MEAL))),
            new Machines.Job(FUEL, List.of(new ItemStack(Items.FURNACE), new ItemStack(Items.BLAST_FURNACE),
                new ItemStack(Items.SMOKER)), fuel(loaded).stream().flatMap(r -> r.slots().get(0).stream()).toList()));
    }

    private static void add(Map<Integer, List<ItemStack>> by, int value, ItemStack stack) {
        by.computeIfAbsent(value, v -> new ArrayList<>()).add(stack);
    }

    private static Recipes.Use use(String type, int value, List<ItemStack> in, net.minecraft.world.item.Item machine,
                                   ItemStack result, String note) {
        List<List<ItemStack>> slots = new ArrayList<>(Collections.nCopies(Recipes.SLOTS, List.of()));
        slots.set(0, List.copyOf(in));
        // the number is padded so that rows in the order of their names are in the order of their worth
        return new Recipes.Use(type + "/" + String.format("%07d", value), type, type.substring(type.indexOf(':') + 1),
            note, new ItemStack(machine), result, slots, false, 1, List.of(result));
    }
}
