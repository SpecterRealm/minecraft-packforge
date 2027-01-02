package dev.packforge.creator;

import net.minecraft.core.HolderLookup;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.Items;
import net.minecraft.world.item.alchemy.PotionBrewing;
import net.minecraft.world.item.crafting.CraftingRecipe;
import net.minecraft.world.item.crafting.Ingredient;
import net.minecraft.world.item.crafting.RecipeHolder;
import net.minecraft.world.item.crafting.ShapedRecipe;

import java.util.ArrayList;
import java.util.Collection;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

/**
 * Which items a player can get to from what they start with: by recipes whose machine they can also get, by what
 * broken blocks drop, by what saplings grow into, and by stripping and composting. Mob drops, chests, trades, fluids
 * and anything a mod does in code are not counted, so those go in the start list.
 */
public final class Reach {
    /** One way to get something: everything in each group but one of them is not enough, one from every group is. */
    private record Way(List<List<Item>> needs, Item gives, String how) {}

    private final Map<Item, List<Way>> ways = new HashMap<>();
    private final Set<Item> have = new HashSet<>();
    private final Map<Item, Integer> used = new HashMap<>();
    private final Set<Item> removed;

    public Reach(Collection<RecipeHolder<?>> recipes, HolderLookup.Provider registries, Machines machines,
                 List<Recipes.Use> drops, PotionBrewing brewing, Collection<String> start, Set<Item> removed) {
        this.removed = removed;
        for (RecipeHolder<?> holder : recipes) {
            var recipe = holder.value();
            Reading read = Reading.of(recipe, registries);
            if (read.results().isEmpty()) continue;
            List<List<Item>> needs = new ArrayList<>();
            for (Ingredient ingredient : read.inputs()) {
                if (!ingredient.isEmpty()) needs.add(items(List.of(ingredient.getItems())));
            }
            // a recipe that lists nothing is made by code, which says nothing about what it takes
            if (needs.isEmpty()) continue;
            var by = machines.of(recipe);
            boolean inHand = recipe instanceof CraftingRecipe
                && (recipe instanceof ShapedRecipe s ? s.getWidth() <= 2 && s.getHeight() <= 2 : needs.size() <= 4);
            if (!inHand && !by.isEmpty()) needs.add(items(by));
            String how = Machines.type(recipe);
            for (ItemStack result : read.results()) add(needs, result.getItem(), how);
        }
        for (Recipes.Use row : drops) {
            // what a block drops, once it can be placed or grown; chests and creatures are somewhere, not made
            if (row.id().contains(":blocks/")) {
                add(List.of(items(row.slots().get(0))), row.result().getItem(), "breaking it");
            }
        }
        for (Recipes.Use row : Worked.of(Worked.STRIPPING, brewing, registries)) {
            var axes = Worked.jobs(brewing, registries).stream().filter(j -> j.type().equals(Worked.STRIPPING))
                .findFirst().orElseThrow().machines();
            add(List.of(items(row.slots().get(0)), items(axes)), row.result().getItem(), "stripping");
        }
        for (Recipes.Use row : Fed.compost(brewing)) {
            add(List.of(items(row.slots().get(0)), List.of(Items.COMPOSTER)), Items.BONE_MEAL, "composting");
        }
        for (Item item : BuiltInRegistries.ITEM) {
            ResourceLocation id = BuiltInRegistries.ITEM.getKey(item);
            if (!id.getPath().endsWith("_sapling")) continue;
            String tree = id.getPath().substring(0, id.getPath().length() - "_sapling".length());
            for (String part : List.of("_log", "_leaves")) {
                BuiltInRegistries.ITEM.getOptional(id.withPath(tree + part))
                    .ifPresent(grown -> add(List.of(List.of(item), List.of(Items.DIRT)), grown, "growing a tree"));
            }
        }
        for (String id : start) {
            BuiltInRegistries.ITEM.getOptional(ResourceLocation.parse(id)).ifPresent(have::add);
        }
        spread();
    }

    private static List<Item> items(List<ItemStack> stacks) {
        return stacks.stream().map(ItemStack::getItem).distinct().toList();
    }

    private void add(List<List<Item>> needs, Item gives, String how) {
        if (removed.contains(gives) || gives == Items.AIR) return;
        needs.stream().flatMap(List::stream).forEach(i -> used.merge(i, 1, Integer::sum));
        ways.computeIfAbsent(gives, i -> new ArrayList<>()).add(new Way(needs, gives, how));
    }

    private void spread() {
        boolean more = true;
        while (more) {
            more = false;
            for (var entry : ways.entrySet()) {
                if (have.contains(entry.getKey())) continue;
                if (entry.getValue().stream().anyMatch(this::open)) {
                    have.add(entry.getKey());
                    more = true;
                }
            }
        }
    }

    private boolean open(Way way) {
        return way.needs().stream().allMatch(group -> group.stream().anyMatch(have::contains));
    }

    public boolean can(Item item) { return have.contains(item); }

    /** Why the item cannot be got: each step back to the first thing with no way to it at all; empty where it can. */
    public List<Item> missing(Item item) {
        List<Item> chain = new ArrayList<>();
        Set<Item> seen = new HashSet<>();
        Item at = item;
        while (!have.contains(at) && seen.add(at)) {
            chain.add(at);
            Item next = null;
            int best = Integer.MAX_VALUE;
            Set<Item> open = new HashSet<>();
            // the way with the fewest things still to get; between those, the thing the most else is made of
            for (Way way : ways.getOrDefault(at, List.of())) {
                var lacking = way.needs().stream().filter(g -> g.stream().noneMatch(have::contains)).distinct().toList();
                if (lacking.isEmpty() || lacking.size() > best) continue;
                for (Item i : lacking.get(0)) {
                    if (seen.contains(i) || circle(i, seen)) continue;
                    open.add(i);
                    if (lacking.size() < best || used.getOrDefault(i, 0) > used.getOrDefault(next, 0)) {
                        best = lacking.size();
                        next = i;
                    }
                }
            }
            // one dead end out of several says less than the thing they all make
            if (next == null || open.size() > 1 && !ways.containsKey(next)) break;
            at = next;
        }
        return chain;
    }

    /** Whether every way to the item needs one already asked about, as unpacking a block of it does. */
    private boolean circle(Item item, Set<Item> seen) {
        var found = ways.getOrDefault(item, List.of());
        return !found.isEmpty() && found.stream().allMatch(way -> way.needs().stream()
            .anyMatch(group -> seen.containsAll(group)));
    }
}
