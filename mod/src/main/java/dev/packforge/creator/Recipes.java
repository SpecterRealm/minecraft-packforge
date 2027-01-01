package dev.packforge.creator;

import net.minecraft.core.HolderLookup;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.crafting.Ingredient;
import net.minecraft.world.item.crafting.RecipeHolder;
import net.minecraft.world.item.crafting.SmithingRecipe;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collection;
import java.util.List;
import java.util.Set;
import java.util.function.Predicate;

/**
 * The recipes that make an item and those that use it, as far as a recipe says what goes in: brewing, loot, trades and
 * recipes a mod works out in code are not among them.
 */
public record Recipes(List<Use> makes, List<Use> uses) {
    /** {@code breaks}: with the removed items gone, a slot of this recipe has nothing left that fits it. */
    public record Use(String id, String kind, ItemStack result, List<ItemStack> from, boolean breaks) {}

    public static Recipes of(Item item, Collection<RecipeHolder<?>> all, HolderLookup.Provider registries,
                             Set<Item> removed) {
        ItemStack stack = new ItemStack(item);
        List<Use> makes = new ArrayList<>(), uses = new ArrayList<>();
        for (RecipeHolder<?> holder : all) {
            var recipe = holder.value();
            ItemStack result = recipe.getResultItem(registries);
            boolean used = false, breaks = false;
            List<ItemStack> from = new ArrayList<>();
            if (recipe instanceof SmithingRecipe smithing) {
                // a smithing recipe lists no ingredients; it only answers whether an item fits a slot
                List<Predicate<ItemStack>> slots = List.of(smithing::isTemplateIngredient, smithing::isBaseIngredient,
                    smithing::isAdditionIngredient);
                for (var slot : slots) {
                    Item other = BuiltInRegistries.ITEM.stream().filter(i -> slot.test(new ItemStack(i)))
                        .findFirst().orElse(null);
                    if (other != null) from.add(new ItemStack(other));
                    if (!slot.test(stack)) continue;
                    used = true;
                    breaks |= BuiltInRegistries.ITEM.stream()
                        .noneMatch(i -> i != item && !removed.contains(i) && slot.test(new ItemStack(i)));
                }
            } else {
                for (Ingredient ingredient : recipe.getIngredients()) {
                    if (ingredient.isEmpty() || ingredient.getItems().length == 0) continue;
                    from.add(ingredient.getItems()[0]);
                    if (!ingredient.test(stack)) continue;
                    used = true;
                    breaks |= Arrays.stream(ingredient.getItems())
                        .allMatch(o -> o.is(item) || removed.contains(o.getItem()));
                }
            }
            boolean made = !result.isEmpty() && result.is(item);
            if (!made && !used) continue;
            var kind = BuiltInRegistries.RECIPE_TYPE.getKey(recipe.getType());
            Use use = new Use(holder.id().toString(), kind == null ? "" : kind.getPath().replace('_', ' '), result,
                from, breaks);
            if (made) makes.add(use);
            if (used) uses.add(use);
        }
        uses.sort(java.util.Comparator.comparing((Use u) -> !u.breaks()).thenComparing(Use::id));
        makes.sort(java.util.Comparator.comparing(Use::id));
        return new Recipes(makes, uses);
    }
}
