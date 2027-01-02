package dev.packforge.creator;

import com.google.gson.JsonObject;
import com.mojang.serialization.JsonOps;
import net.minecraft.core.HolderLookup;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.crafting.Ingredient;
import net.minecraft.world.item.crafting.Recipe;

import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.WeakHashMap;

/**
 * What goes into a recipe and what comes out. The game's methods say so for most; a mod that leaves them empty is read
 * from the recipe as its data pack file writes it, which needs nothing of the mod's own code. {@code note} says what the
 * layout cannot, such as a chance; empty where there is nothing to add. {@code average} is how many a go gives, all
 * goes counted, and zero where the recipe gives its result as written.
 */
public record Reading(List<Ingredient> inputs, ItemStack result, String note, double average) {
    /** Ex Deorum's sieves: a block and a mesh in, by chance one thing out. */
    public static final Set<String> SIEVED = Set.of("exdeorum:sieve", "exdeorum:compressed_sieve");
    private static final Map<Recipe<?>, Reading> READ = new WeakHashMap<>();

    public static synchronized Reading of(Recipe<?> recipe, HolderLookup.Provider registries) {
        if (!SIEVED.contains(Machines.type(recipe))) {
            return new Reading(recipe.getIngredients(), recipe.getResultItem(registries), "", 0);
        }
        return READ.computeIfAbsent(recipe, r -> sieve(r, registries));
    }

    private static Reading sieve(Recipe<?> recipe, HolderLookup.Provider registries) {
        var ops = registries.createSerializationContext(JsonOps.INSTANCE);
        var written = Recipe.CODEC.encodeStart(ops, recipe).result().orElse(null);
        if (written == null) return new Reading(List.of(), ItemStack.EMPTY, "", 0);
        JsonObject json = written.getAsJsonObject();
        var block = Ingredient.CODEC.parse(ops, json.get("ingredient")).result();
        var mesh = Ingredient.CODEC.parse(ops, json.get("mesh")).result();
        var result = ItemStack.CODEC.parse(ops, json.get("result")).result().orElse(ItemStack.EMPTY);
        if (block.isEmpty() || mesh.isEmpty()) return new Reading(List.of(), ItemStack.EMPTY, "", 0);
        return new Reading(List.of(block.get(), mesh.get()), result, amount(json), average(json));
    }

    private static double average(JsonObject json) {
        var amount = json.get("result_amount");
        if (amount == null) return 1;
        if (amount.isJsonPrimitive()) return amount.getAsDouble();
        JsonObject provider = amount.getAsJsonObject();
        if (provider.has("n")) return provider.get("n").getAsDouble() * provider.get("p").getAsDouble();
        if (provider.has("min")) return (provider.get("min").getAsDouble() + provider.get("max").getAsDouble()) / 2;
        return provider.has("value") ? provider.get("value").getAsDouble() : 0;
    }

    /** The number provider of a drop, in words. */
    private static String amount(JsonObject json) {
        var amount = json.get("result_amount");
        if (amount == null) return "";
        if (amount.isJsonPrimitive()) return amount.getAsInt() + " each time";
        JsonObject provider = amount.getAsJsonObject();
        String type = provider.has("type") ? provider.get("type").getAsString() : "";
        if (type.endsWith("binomial")) {
            int tries = provider.get("n").getAsInt();
            String chance = Math.round(provider.get("p").getAsDouble() * 1000) / 10.0 + "%";
            return tries == 1 ? chance + " chance" : tries + " tries at " + chance;
        }
        if (type.endsWith("uniform")) {
            return provider.get("min").getAsInt() + " to " + provider.get("max").getAsInt() + " each time";
        }
        if (type.endsWith("constant")) return provider.get("value").getAsInt() + " each time";
        return "A varying amount";
    }
}
