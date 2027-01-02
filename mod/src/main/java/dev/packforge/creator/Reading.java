package dev.packforge.creator;

import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.mojang.serialization.JsonOps;
import net.minecraft.core.HolderLookup;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.core.component.DataComponents;
import net.minecraft.core.registries.Registries;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.RegistryOps;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.tags.TagKey;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.Items;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.crafting.Ingredient;
import net.minecraft.world.item.crafting.Recipe;
import net.minecraft.world.level.block.Blocks;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.WeakHashMap;

/**
 * What goes into a recipe and what comes out. The game's methods say so for most; a mod that leaves them empty is read
 * from the recipe as its data pack file writes it, which needs nothing of the mod's own code. {@code note} says what the
 * layout cannot, such as a chance; empty where there is nothing to add. {@code average} is how many a go gives, all
 * goes counted, and zero where the recipe gives its result as written. {@code results} is everything that comes out,
 * {@code result} the first of them.
 */
public record Reading(List<Ingredient> inputs, ItemStack result, String note, double average,
                      List<ItemStack> results) {
    Reading(List<Ingredient> inputs, ItemStack result, String note, double average) {
        this(inputs, result, note, average, result.isEmpty() ? List.of() : List.of(result));
    }

    /** Ex Deorum's sieves: a block and a mesh in, by chance one thing out. */
    public static final Set<String> SIEVED = Set.of("exdeorum:sieve", "exdeorum:compressed_sieve");
    /**
     * Ex Deorum's other tools and machines: what goes in, at most one thing beside it, and one thing out. A fluid
     * stands as its bucket under the fluid's name.
     */
    public static final Set<String> CONVERTED = Set.of("exdeorum:hammer", "exdeorum:compressed_hammer",
        "exdeorum:crook", "exdeorum:barrel_compost", "exdeorum:barrel_mixing", "exdeorum:barrel_fluid_mixing",
        "exdeorum:barrel_fluid_transformation", "exdeorum:water_crucible", "exdeorum:lava_crucible",
        "exdeorum:crucible_heat_source", "silentgear:salvaging", Brewing.TYPE, Anvil.TYPE,
        Fed.COMPOST, Fed.FUEL, Enchanting.TYPE, "silentgear:tool_action", Trades.TYPE, Loot.TYPE, Worked.GRINDSTONE,
        Worked.LOOM, Worked.CARTOGRAPHY, Worked.STRIPPING, Worked.WAXING, Worked.SCRAPING);
    public static final String RECLAIMING = "create_reclamation:reclaiming";
    /** Kinds that take one thing and give several, each by its own chance: Create's machines and the Reclaimer. */
    public static final Set<String> BY_CHANCE = Set.of(RECLAIMING, "create:crushing", "create:milling",
        "create:splashing", "create:haunting", "create:cutting", "create:pressing");
    private static final Map<Recipe<?>, Reading> READ = new WeakHashMap<>();

    public static synchronized Reading of(Recipe<?> recipe, HolderLookup.Provider registries) {
        String type = Machines.type(recipe);
        if (!SIEVED.contains(type) && !CONVERTED.contains(type) && !BY_CHANCE.contains(type)) {
            return new Reading(recipe.getIngredients(), recipe.getResultItem(registries), "", 0);
        }
        return READ.computeIfAbsent(recipe, r -> written(r, registries));
    }

    private static Reading written(Recipe<?> recipe, HolderLookup.Provider registries) {
        var ops = registries.createSerializationContext(JsonOps.INSTANCE);
        var written = Recipe.CODEC.encodeStart(ops, recipe).result().orElse(null);
        var nothing = new Reading(List.of(), ItemStack.EMPTY, "", 0);
        if (written == null) return nothing;
        JsonObject json = written.getAsJsonObject();
        var result = json.has("result")
            ? ItemStack.CODEC.parse(ops, json.get("result")).result().orElse(ItemStack.EMPTY) : ItemStack.EMPTY;
        var block = json.has("ingredient")
            ? Ingredient.CODEC.parse(ops, json.get("ingredient")).result().orElse(null) : null;
        String type = Machines.type(recipe);
        if (BY_CHANCE.contains(type)) {
            var from = recipe.getIngredients();
            return from.isEmpty() ? nothing : chances(json, from.get(0), ops);
        }
        if (SIEVED.contains(type)) {
            var mesh = Ingredient.CODEC.parse(ops, json.get("mesh")).result();
            if (block == null || mesh.isEmpty()) return nothing;
            return new Reading(List.of(block, mesh.get()), result, amount(json), average(json));
        }
        return switch (type) {
            case "silentgear:salvaging" -> block == null ? nothing : salvaged(json, block, ops);
            case "exdeorum:crook" -> crook(json, result);
            case "silentgear:tool_action" -> worked(json, block, result, ops);
            // a barrel is full, and gives its dirt, at a volume of 1000
            case "exdeorum:barrel_compost" -> one(block, new ItemStack(Items.DIRT),
                per(json.get("volume").getAsInt(), "dirt"));
            case "exdeorum:water_crucible", "exdeorum:lava_crucible" -> one(block, bucket(json.get("fluid")),
                per(number(json.getAsJsonObject("fluid"), "amount"), "bucket"));
            case "exdeorum:crucible_heat_source" -> heat(json);
            case "exdeorum:barrel_mixing" -> block == null ? nothing
                : new Reading(List.of(block, Ingredient.of(bucket(json.get("fluid")))), result,
                    "1\nA full barrel of " + bucket(json.get("fluid")).getHoverName().getString(), 1);
            case "exdeorum:barrel_fluid_mixing" -> mixed(json, result);
            case "exdeorum:barrel_fluid_transformation" -> changed(json);
            default -> one(block, result, amount(json), average(json));
        };
    }

    private static Reading one(Ingredient in, ItemStack out, String note) {
        return one(in, out, note, 1);
    }

    private static Reading one(Ingredient in, ItemStack out, String note, double average) {
        return new Reading(in == null ? List.of() : List.of(in), in == null ? ItemStack.EMPTY : out, note, average);
    }

    private static int number(JsonObject json, String key) {
        return json.has(key) ? json.get(key).getAsInt() : 1000;
    }

    /** How many of a thing it takes to fill up. */
    private static String per(int volume, String of) {
        return (int) Math.ceil(1000.0 / Math.max(1, volume)) + " per " + of;
    }

    private static ItemStack named(Item item, Component name) {
        ItemStack stack = new ItemStack(item);
        stack.set(DataComponents.CUSTOM_NAME, name.copy().withStyle(style -> style.withItalic(false)));
        return stack;
    }

    /** A fluid, written as its id or as an object that holds it, as its bucket. */
    private static ItemStack bucket(JsonElement written) {
        String id = written.isJsonPrimitive() ? written.getAsString() : written.getAsJsonObject().has("fluid")
            ? written.getAsJsonObject().get("fluid").getAsString() : written.getAsJsonObject().get("id").getAsString();
        var fluid = BuiltInRegistries.FLUID.get(ResourceLocation.parse(id));
        Item bucket = fluid.getBucket() == Items.AIR ? Items.BUCKET : fluid.getBucket();
        return named(bucket, fluid.getFluidType().getDescription());
    }

    /**
     * Silent Gear's salvager gives several things back. For its own gear the recipe lists none, as they are whatever
     * parts that piece was built with; a book under that name stands for them.
     */
    private static Reading salvaged(JsonObject json, Ingredient in, RegistryOps<JsonElement> ops) {
        List<ItemStack> back = new ArrayList<>();
        if (json.has("results")) {
            for (var one : json.getAsJsonArray("results")) {
                ItemStack.CODEC.parse(ops, one).result().ifPresent(back::add);
            }
        }
        boolean worn = back.isEmpty();
        if (worn) back.add(named(Items.KNOWLEDGE_BOOK, Component.literal("The parts it was made of")));
        else worn = Arrays.stream(in.getItems()).anyMatch(ItemStack::isDamageableItem);
        return new Reading(List.of(in), back.get(0), worn ? "A worn one may give back less" : "", 1, List.copyOf(back));
    }

    /**
     * Each thing that comes out, with how many there are on average: one written several times, or by chance, is added
     * up. A result is an item stack with a chance, or holds one under {@code item}; fluids are left out.
     */
    private static Reading chances(JsonObject json, Ingredient in, RegistryOps<JsonElement> ops) {
        Map<String, ItemStack> stacks = new java.util.LinkedHashMap<>();
        Map<String, Double> average = new java.util.LinkedHashMap<>();
        if (json.has("results")) {
            for (var one : json.getAsJsonArray("results")) {
                JsonObject entry = one.getAsJsonObject();
                JsonObject stack = entry.has("item") ? entry.getAsJsonObject("item") : entry;
                if (!stack.has("id") || stack.has("amount")) continue;
                var id = ResourceLocation.parse(stack.get("id").getAsString());
                var item = BuiltInRegistries.ITEM.getOptional(id).orElse(Items.AIR);
                if (item == Items.AIR) continue;
                int count = stack.has("count") ? stack.get("count").getAsInt() : 1;
                double chance = entry.has("chance") ? entry.get("chance").getAsDouble() : 1;
                stacks.putIfAbsent(id.toString(), new ItemStack(item));
                average.merge(id.toString(), count * chance, Double::sum);
            }
        }
        if (stacks.isEmpty()) return new Reading(List.of(), ItemStack.EMPTY, "", 0);
        var format = new java.text.DecimalFormat("0.##");
        List<ItemStack> out = new ArrayList<>();
        StringBuilder note = new StringBuilder();
        stacks.forEach((id, stack) -> {
            stack.setCount(Math.max(1, (int) Math.floor(average.get(id) + 1e-6)));
            out.add(stack);
            note.append(note.isEmpty() ? "" : "\n").append(format.format(average.get(id))).append(' ')
                .append(stack.getHoverName().getString());
        });
        return new Reading(List.of(in), out.get(0), note.toString(), average.values().iterator().next(),
            List.copyOf(out));
    }

    /** Silent Gear's work with a tool in hand: a thing on the ground or an anvil, hit until it changes. */
    private static Reading worked(JsonObject json, Ingredient in, ItemStack result, RegistryOps<JsonElement> ops) {
        var tool = Ingredient.CODEC.parse(ops, json.get("tool")).result();
        if (in == null || tool.isEmpty()) return new Reading(List.of(), ItemStack.EMPTY, "", 0);
        int wear = json.has("damage_to_tool") ? json.get("damage_to_tool").getAsInt() : 0;
        return new Reading(List.of(in, tool.get()), result,
            result.getCount() + "\nWears the tool by " + wear, result.getCount());
    }

    private static Reading crook(JsonObject json, ItemStack result) {
        JsonObject where = json.getAsJsonObject("block_predicate");
        Ingredient in = where.has("block_tag")
            ? Ingredient.of(TagKey.create(Registries.ITEM, ResourceLocation.parse(where.get("block_tag").getAsString())))
            : Ingredient.of(BuiltInRegistries.BLOCK.get(ResourceLocation.parse(where.get("block").getAsString())));
        double chance = json.has("chance") ? json.get("chance").getAsDouble() : 1;
        String note = (Math.round(chance * 1000) / 10.0 + "% chance").replace(".0%", "%");
        if (where.has("state")) note += "\nOnly when fully infested";
        return new Reading(List.of(in), result, note, chance);
    }

    /** What warms a lava crucible, and by how much: listed as what helps make lava. */
    private static Reading heat(JsonObject json) {
        JsonObject where = json.getAsJsonObject("block_predicate");
        ItemStack source;
        if (where.has("block_tag")) {
            var tag = Ingredient.of(TagKey.create(Registries.ITEM,
                ResourceLocation.parse(where.get("block_tag").getAsString())));
            return one(tag, new ItemStack(Items.LAVA_BUCKET), "Heat " + json.get("heat_value").getAsInt());
        }
        var id = ResourceLocation.parse(where.get("block").getAsString());
        var block = BuiltInRegistries.BLOCK.get(id);
        // a torch on a wall is the torch already listed
        if (id.getPath().endsWith("wall_torch")) return new Reading(List.of(), ItemStack.EMPTY, "", 0);
        if (block.asItem() != Items.AIR) {
            source = new ItemStack(block.asItem());
        } else if (block == Blocks.LAVA) {
            source = named(Items.LAVA_BUCKET, block.getName());
        } else if (block == Blocks.FIRE || block == Blocks.SOUL_FIRE) {
            source = named(Items.FLINT_AND_STEEL, block.getName());
        } else {
            return new Reading(List.of(), ItemStack.EMPTY, "", 0);
        }
        return one(Ingredient.of(source), named(Items.LAVA_BUCKET, Blocks.LAVA.getName()),
            "Heat " + json.get("heat_value").getAsInt() + "\nStands under the crucible; more heat melts faster");
    }

    private static Reading mixed(JsonObject json, ItemStack result) {
        ItemStack base = bucket(json.get("base_fluid")), above = bucket(json.get("additive_fluid"));
        boolean used = json.has("consumes_additive") && json.get("consumes_additive").getAsBoolean();
        return new Reading(List.of(Ingredient.of(base), Ingredient.of(above)), result,
            "1\n" + base.getHoverName().getString() + " in the barrel, " + above.getHoverName().getString() + " above it"
                + (used ? ", which is used up" : ", which stays"), 1);
    }

    private static Reading changed(JsonObject json) {
        ItemStack base = bucket(json.get("base_fluid")), out = bucket(json.get("result_fluid"));
        var under = BuiltInRegistries.BLOCK.get(
            ResourceLocation.parse(json.getAsJsonObject("catalyst").get("block").getAsString()));
        String note = "1\n" + under.getName().getString() + " under the barrel";
        if (json.has("byproducts")) {
            List<String> extra = new ArrayList<>();
            for (var by : json.getAsJsonArray("byproducts")) {
                var value = by.getAsJsonObject().get("value");
                if (value.isJsonPrimitive()) {
                    extra.add(BuiltInRegistries.BLOCK.get(ResourceLocation.parse(value.getAsString())).getName().getString());
                }
            }
            if (!extra.isEmpty()) note += ", which may also grow " + String.join(" or ", extra);
        }
        return new Reading(List.of(Ingredient.of(base), Ingredient.of(under)), out, note, 1);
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
