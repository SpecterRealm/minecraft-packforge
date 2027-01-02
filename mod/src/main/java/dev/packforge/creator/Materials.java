package dev.packforge.creator;

import net.minecraft.core.HolderLookup;
import net.minecraft.core.registries.Registries;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.tags.TagKey;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.crafting.Ingredient;
import net.minecraft.world.item.crafting.Recipe;
import net.minecraft.world.item.crafting.RecipeHolder;
import net.minecraft.world.item.crafting.RecipeManager;
import net.minecraft.world.item.crafting.RecipeType;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.Comparator;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.regex.Pattern;

/** Takes items apart, recipe by recipe, down to raw materials, and names the machines used on the way. */
public final class Materials {
    /** A builder starts from these; their own recipes are not followed. */
    private static final List<TagKey<Item>> RAW = Arrays.stream(new String[] {
            "c:ingots", "c:gems", "c:raw_materials", "c:ores", "c:dusts", "c:cobblestones", "c:stones", "c:sands",
            "c:gravels", "c:strings", "c:leathers", "minecraft:logs"})
        .map(name -> TagKey.create(Registries.ITEM, ResourceLocation.parse(name))).toList();
    private static final Pattern NOT_BUILDING = Pattern.compile("salvag|recycl|reclaim|uncraft|unpack|crush|macerat");
    private static final int DEPTH = 12;

    private final Map<Item, List<Recipe<?>>> makes = new HashMap<>();
    private final Map<Item, Integer> spare = new HashMap<>();
    private final List<ItemStack> raw = new ArrayList<>();
    private final List<ItemStack> stations = new ArrayList<>();
    private final HolderLookup.Provider registries;

    private Materials(RecipeManager recipes, HolderLookup.Provider registries) {
        this.registries = registries;
        recipes.getRecipes().stream()
            .filter(h -> !NOT_BUILDING.matcher(h.id().toString()).find())
            .sorted(Comparator.<RecipeHolder<?>>comparingInt(h -> h.value().getType() == RecipeType.CRAFTING ? 0
                : h.value().getType() == RecipeType.SMELTING ? 1 : 2).thenComparing(h -> h.id().toString()))
            .forEach(h -> {
                ItemStack result = result(h.value());
                if (!result.isEmpty()) makes.computeIfAbsent(result.getItem(), i -> new ArrayList<>()).add(h.value());
            });
    }

    public static List<ItemStack> raw(List<ItemStack> asked, RecipeManager recipes, HolderLookup.Provider registries) {
        Materials materials = new Materials(recipes, registries);
        asked.forEach(s -> materials.take(s, s.getCount(), new HashSet<>()));
        materials.stations.forEach(s -> Kits.add(materials.raw, s, 1));
        return materials.raw;
    }

    private ItemStack result(Recipe<?> recipe) {
        try {
            return recipe.getResultItem(registries);
        } catch (RuntimeException e) {
            return ItemStack.EMPTY; // some mods work a result out only while the machine runs
        }
    }

    private void take(ItemStack item, int count, Set<Item> making) {
        int used = Math.min(count, spare.getOrDefault(item.getItem(), 0));
        if (used > 0) spare.merge(item.getItem(), -used, Integer::sum);
        count -= used;
        if (count == 0) return;
        Recipe<?> recipe = making.size() >= DEPTH || RAW.stream().anyMatch(item::is) ? null : pick(item, making);
        if (recipe == null) {
            Kits.add(raw, item, count);
            return;
        }
        int made = Math.max(1, result(recipe).getCount());
        int times = (count + made - 1) / made;
        spare.merge(item.getItem(), times * made - count, Integer::sum);
        ItemStack station = recipe.getToastSymbol();
        if (!station.isEmpty() && stations.stream().noneMatch(s -> ItemStack.isSameItem(s, station))) {
            stations.add(station.copyWithCount(1));
        }
        making.add(item.getItem());
        for (Ingredient ingredient : recipe.getIngredients()) {
            ItemStack choice = choose(ingredient);
            if (choice.isEmpty()) continue;
            // a tool that stays after crafting is needed once
            if (choice.hasCraftingRemainingItem() && choice.getMaxStackSize() == 1) {
                if (raw.stream().noneMatch(s -> ItemStack.isSameItem(s, choice))) take(choice, 1, making);
            } else {
                take(choice, times * choice.getCount(), making);
            }
        }
        making.remove(item.getItem());
    }

    private static ItemStack choose(Ingredient ingredient) {
        ItemStack[] choices = ingredient.getItems();
        if (choices.length == 0) return ItemStack.EMPTY;
        return Arrays.stream(choices)
            .filter(s -> net.minecraft.core.registries.BuiltInRegistries.ITEM.getKey(s.getItem())
                .getNamespace().equals("minecraft"))
            .findFirst().orElse(choices[0]);
    }

    /** The first recipe that does not lead back to something being made; null for none. */
    private Recipe<?> pick(ItemStack want, Set<Item> making) {
        for (Recipe<?> recipe : makes.getOrDefault(want.getItem(), List.of())) {
            List<Ingredient> used = recipe.getIngredients().stream().filter(i -> !i.isEmpty()).toList();
            if (used.isEmpty() || unpacks(recipe, used)) continue;
            boolean loops = used.stream().anyMatch(i -> {
                ItemStack choice = choose(i);
                return choice.is(want.getItem()) || making.contains(choice.getItem());
            });
            if (!loops) return recipe;
        }
        return null;
    }

    /** A recipe that only takes a block apart or packs nuggets. */
    private boolean unpacks(Recipe<?> recipe, List<Ingredient> used) {
        ItemStack first = choose(used.get(0));
        if (!used.stream().allMatch(i -> ItemStack.isSameItem(choose(i), first))) return false;
        int made = result(recipe).getCount();
        return (used.size() == 1 && made == 9) || (used.size() == 9 && made == 1);
    }
}
