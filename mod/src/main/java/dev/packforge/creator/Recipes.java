package dev.packforge.creator;

import net.minecraft.core.HolderLookup;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.crafting.CraftingRecipe;
import net.minecraft.world.item.crafting.Ingredient;
import net.minecraft.world.item.crafting.RecipeHolder;
import net.minecraft.world.item.crafting.ShapedRecipe;
import net.minecraft.world.item.crafting.SmithingRecipe;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collection;
import java.util.Comparator;
import java.util.List;
import java.util.Set;
import java.util.function.Predicate;

/**
 * The recipes that make an item and those that use it, as far as a recipe says what goes in: brewing, loot, trades and
 * recipes a mod works out in code are not among them.
 */
public record Recipes(List<Use> makes, List<Use> uses) {
    /**
     * {@code slots} is the layout, three to a row, each with the items that fit it; {@code machine} is what the game
     * shows the recipe as made in. {@code breaks}: with the removed items gone, a slot has nothing left that fits it.
     */
    public record Use(String id, String type, String kind, String shape, ItemStack machine, ItemStack result,
                      List<List<ItemStack>> slots, boolean breaks, double average, List<ItemStack> results) {}

    public static final int SLOTS = 9;

    /** These, and more that no recipe lists. */
    public Recipes with(List<Use> moreMakes, List<Use> moreUses) {
        List<Use> made = new ArrayList<>(makes), used = new ArrayList<>(uses);
        made.addAll(moreMakes);
        used.addAll(moreUses);
        return new Recipes(made, used);
    }

    public static Recipes of(Item item, Collection<RecipeHolder<?>> all, HolderLookup.Provider registries,
                             Set<Item> removed) {
        ItemStack stack = new ItemStack(item);
        List<Use> makes = new ArrayList<>(), uses = new ArrayList<>();
        for (RecipeHolder<?> holder : all) {
            var recipe = holder.value();
            boolean made = Reading.of(recipe, registries).results().stream().anyMatch(r -> r.is(item));
            boolean used = uses(recipe, stack, registries);
            if (!made && !used) continue;
            Use use = use(holder, registries, used && breaks(recipe, item, removed, registries));
            if (made) makes.add(use);
            if (used) uses.add(use);
        }
        uses.sort(Comparator.comparing((Use u) -> !u.breaks()).thenComparing(Use::id));
        makes.sort(Comparator.comparing(Use::id));
        return new Recipes(makes, uses);
    }

    private static Use use(RecipeHolder<?> holder, HolderLookup.Provider registries, boolean breaks) {
        var recipe = holder.value();
        Reading read = Reading.of(recipe, registries);
        var kind = BuiltInRegistries.RECIPE_TYPE.getKey(recipe.getType());
        String shape = recipe instanceof ShapedRecipe ? "Shaped"
            : recipe instanceof CraftingRecipe ? "Shapeless" : read.note();
        return new Use(holder.id().toString(), Machines.type(recipe),
            kind == null ? "" : kind.getPath().replace('_', ' '), shape, recipe.getToastSymbol(), read.result(),
            layout(recipe, read), breaks, read.average(), read.results());
    }

    /** Every recipe of these kinds that makes something: what a machine of theirs can make. */
    public static List<Use> ofKinds(Set<String> types, Collection<RecipeHolder<?>> all,
                                    HolderLookup.Provider registries) {
        List<Use> out = new ArrayList<>();
        if (types.isEmpty()) return out;
        for (RecipeHolder<?> holder : all) {
            if (!types.contains(Machines.type(holder.value()))) continue;
            if (!Reading.of(holder.value(), registries).result().isEmpty()) out.add(use(holder, registries, false));
        }
        out.sort(Comparator.comparing(Use::id));
        return out;
    }

    /** A smithing recipe lists no ingredients; it only answers whether an item fits a slot. */
    private static List<Predicate<ItemStack>> smithing(SmithingRecipe recipe) {
        return List.of(recipe::isTemplateIngredient, recipe::isBaseIngredient, recipe::isAdditionIngredient);
    }

    static boolean uses(net.minecraft.world.item.crafting.Recipe<?> recipe, ItemStack stack,
                        HolderLookup.Provider registries) {
        if (recipe instanceof SmithingRecipe smithing) return smithing(smithing).stream().anyMatch(s -> s.test(stack));
        return Reading.of(recipe, registries).inputs().stream().anyMatch(i -> !i.isEmpty() && i.test(stack));
    }

    /** Whether some slot that takes the item takes nothing else that is left. */
    static boolean breaks(net.minecraft.world.item.crafting.Recipe<?> recipe, Item item, Set<Item> removed,
                          HolderLookup.Provider registries) {
        ItemStack stack = new ItemStack(item);
        if (recipe instanceof SmithingRecipe smithing) {
            return smithing(smithing).stream().filter(s -> s.test(stack)).anyMatch(slot -> BuiltInRegistries.ITEM
                .stream().noneMatch(i -> i != item && !removed.contains(i) && slot.test(new ItemStack(i))));
        }
        for (Ingredient ingredient : Reading.of(recipe, registries).inputs()) {
            if (!ingredient.isEmpty() && ingredient.test(stack) && Arrays.stream(ingredient.getItems())
                    .allMatch(o -> o.is(item) || removed.contains(o.getItem()))) {
                return true;
            }
        }
        return false;
    }

    private static List<List<ItemStack>> layout(net.minecraft.world.item.crafting.Recipe<?> recipe, Reading read) {
        List<List<ItemStack>> out = new ArrayList<>(java.util.Collections.nCopies(SLOTS, List.of()));
        if (recipe instanceof SmithingRecipe smithing) {
            var slots = smithing(smithing);
            for (int i = 0; i < slots.size(); i++) {
                var slot = slots.get(i);
                out.set(i, BuiltInRegistries.ITEM.stream().map(ItemStack::new).filter(slot).toList());
            }
            return out;
        }
        var ingredients = read.inputs();
        int width = recipe instanceof ShapedRecipe shaped ? shaped.getWidth() : 3;
        for (int i = 0; i < ingredients.size(); i++) {
            int at = i / width * 3 + i % width;
            if (at < SLOTS) out.set(at, List.of(ingredients.get(i).getItems()));
        }
        return out;
    }
}
