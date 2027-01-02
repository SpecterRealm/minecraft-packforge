package dev.packforge.creator;

import com.google.gson.GsonBuilder;
import com.google.gson.JsonParser;
import dev.packforge.PackForge;
import net.minecraft.core.HolderLookup;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.world.item.CreativeModeTabs;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.crafting.Recipe;
import net.minecraft.world.item.crafting.RecipeHolder;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Collection;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.TreeMap;
import java.util.stream.Collectors;
import java.util.regex.Pattern;

/**
 * Which blocks run which kind of recipe. A recipe only says its kind, so the game's own kinds are listed here, and for
 * a mod's kind the pack can name the machines itself, in {@code config/packforge/machines.json}.
 */
public final class Machines {
    private static final Map<String, List<String>> GAME = Map.of(
        "minecraft:crafting", List.of("minecraft:crafting_table", "minecraft:crafter"),
        "minecraft:smelting", List.of("minecraft:furnace"),
        "minecraft:blasting", List.of("minecraft:blast_furnace"),
        "minecraft:smoking", List.of("minecraft:smoker"),
        "minecraft:campfire_cooking", List.of("minecraft:campfire", "minecraft:soul_campfire"),
        "minecraft:stonecutting", List.of("minecraft:stonecutter"),
        "minecraft:smithing", List.of("minecraft:smithing_table"));

    /** The same for the mods the packs ship, as a pattern of item ids: a wood more or less is still a sieve. */
    private static final Map<String, String> MODS = Map.ofEntries(
        Map.entry("exdeorum:sieve", "exdeorum:(?!.*compressed).*_sieve"),
        Map.entry("exdeorum:compressed_sieve", "exdeorum:.*_compressed_sieve"),
        Map.entry("exdeorum:hammer", "exdeorum:(?!compressed_)(?!mechanical_).*_hammer"),
        Map.entry("exdeorum:compressed_hammer", "exdeorum:compressed_.*_hammer"),
        Map.entry("exdeorum:crook", "exdeorum:(.*_)?crook"),
        Map.entry("exdeorum:barrel_compost", "exdeorum:.*_barrel"),
        Map.entry("exdeorum:barrel_fluid_transformation", "exdeorum:.*_barrel"),
        // the crimson and warped woods do not burn, so theirs melt rock, as the porcelain one does
        Map.entry("exdeorum:water_crucible", "exdeorum:(?!porcelain_|crimson_|warped_|unfired_).*_crucible"),
        Map.entry("exdeorum:lava_crucible", "exdeorum:(porcelain|crimson|warped)_crucible"),
        Map.entry("exdeorum:crucible_heat_source", "exdeorum:(porcelain|crimson|warped)_crucible"),
        Map.entry("exdeorum:barrel_mixing", "exdeorum:.*_barrel"),
        Map.entry("exdeorum:barrel_fluid_mixing", "exdeorum:.*_barrel"),
        Map.entry("silentgear:alloy_making/metal", "silentgear:alloy_forge"),
        Map.entry("silentgear:alloy_making/gem", "silentgear:alloy_forge"),
        Map.entry("silentgear:pressing", "silentgear:metal_press"),
        Map.entry("silentgear:salvaging", "silentgear:salvager"),
        Map.entry("create_reclamation:reclaiming", "create_reclamation:.*_reclaimer"),
        Map.entry("create:crushing", "create:crushing_wheel"),
        Map.entry("create:milling", "create:millstone"),
        Map.entry("create:splashing", "create:encased_fan"),
        Map.entry("create:haunting", "create:encased_fan"),
        Map.entry("create:cutting", "create:mechanical_saw"),
        Map.entry("create:pressing", "create:mechanical_press"),
        Map.entry("create:compacting", "create:mechanical_press"),
        Map.entry("create:deploying", "create:deployer"),
        Map.entry("create:item_application", "create:deployer"),
        Map.entry("create:emptying", "create:item_drain"),
        Map.entry("create:filling", "create:spout"),
        Map.entry("create:mechanical_crafting", "create:mechanical_crafter"),
        Map.entry("create:mixing", "create:mechanical_mixer"),
        Map.entry("create:sandpaper_polishing", "create:(red_)?sand_paper"),
        // its steps each name their own machine, so any of these may take part
        Map.entry("create:sequenced_assembly", "create:(deployer|spout|mechanical_press|mechanical_saw)"),
        Map.entry("apothic_enchanting:infusion", "minecraft:enchanting_table"),
        Map.entry("silentgear:tool_action", "silentgear:(.*_)?(hammer|knife)"));

    /** The items a pattern names, the oak or wooden one first for the picture. */
    private static List<ItemStack> matching(String pattern) {
        var ids = Pattern.compile(pattern);
        // a mod may register blocks for woods that are not installed, which it leaves out of the creative tabs
        var offered = CreativeModeTabs.searchTab().getDisplayItems().stream().map(ItemStack::getItem)
            .collect(Collectors.toSet());
        return BuiltInRegistries.ITEM.keySet().stream().filter(id -> ids.matcher(id.toString()).matches())
            .filter(id -> offered.isEmpty() || offered.contains(BuiltInRegistries.ITEM.get(id)))
            .sorted(Comparator.comparing((ResourceLocation id) -> !id.getPath().startsWith("oak_")
                && !id.getPath().startsWith("wooden_")).thenComparing(ResourceLocation::toString))
            .map(id -> new ItemStack(BuiltInRegistries.ITEM.get(id))).toList();
    }

    /** One kind of recipe: what does it, and everything it makes. */
    public record Job(String type, List<ItemStack> machines, List<ItemStack> results) {}

    private final Path file;
    /** The pack's own word on a kind, which replaces any other. */
    private final Map<String, List<String>> named = new TreeMap<>();

    public Machines(Path config) {
        file = config.resolve("packforge/machines.json");
        if (!Files.isRegularFile(file)) return;
        try {
            JsonParser.parseString(Files.readString(file)).getAsJsonObject().entrySet().forEach(e -> named.put(
                e.getKey(), e.getValue().getAsJsonArray().asList().stream().map(v -> v.getAsString()).toList()));
        } catch (IOException | RuntimeException e) {
            PackForge.LOG.warn("[PACKFORGE] could not read {}", file, e);
        }
    }

    public static String type(Recipe<?> recipe) {
        var key = BuiltInRegistries.RECIPE_TYPE.getKey(recipe.getType());
        return key == null ? "" : key.toString();
    }

    /**
     * The machines for a kind of recipe. Where neither the pack nor this list names one, the recipe's own picture for
     * itself counts, unless it is the crafting table every recipe has by default, and then an item named as the kind.
     */
    public List<ItemStack> of(Recipe<?> recipe) {
        String type = type(recipe);
        List<String> known = named.containsKey(type) ? named.get(type) : GAME.get(type);
        if (known != null) {
            return known.stream().map(id -> new ItemStack(BuiltInRegistries.ITEM.get(ResourceLocation.parse(id))))
                .filter(s -> !s.isEmpty()).toList();
        }
        if (MODS.containsKey(type)) return matching(MODS.get(type));
        ItemStack symbol = recipe.getToastSymbol();
        if (!symbol.isEmpty() && !symbol.is(net.minecraft.world.item.Items.CRAFTING_TABLE)) return List.of(symbol);
        Item same = type.isEmpty() ? null
            : BuiltInRegistries.ITEM.getOptional(ResourceLocation.parse(type)).orElse(null);
        return same == null ? List.of() : List.of(new ItemStack(same));
    }

    /** Adds the item to a kind's machines, or takes it off, and keeps that as the pack's word on the kind. */
    public void toggle(Recipe<?> recipe, Item item) {
        List<String> ids = new ArrayList<>(of(recipe).stream()
            .map(s -> BuiltInRegistries.ITEM.getKey(s.getItem()).toString()).toList());
        String id = BuiltInRegistries.ITEM.getKey(item).toString();
        if (!ids.remove(id)) ids.add(id);
        named.put(type(recipe), List.copyOf(ids));
        try {
            Files.createDirectories(file.getParent());
            Files.writeString(file,
                new GsonBuilder().setPrettyPrinting().disableHtmlEscaping().create().toJson(named) + "\n");
        } catch (IOException e) {
            PackForge.LOG.warn("[PACKFORGE] could not write {}", file, e);
        }
    }

    /** Every kind that makes something, in order of its name. */
    public List<Job> jobs(Collection<RecipeHolder<?>> all, HolderLookup.Provider registries) {
        Map<String, Recipe<?>> one = new TreeMap<>();
        Map<String, Map<String, ItemStack>> made = new LinkedHashMap<>();
        for (RecipeHolder<?> holder : all) {
            List<ItemStack> results = Reading.of(holder.value(), registries).results();
            if (results.isEmpty()) continue;
            String type = type(holder.value());
            one.putIfAbsent(type, holder.value());
            // variants of one item, such as potions, are listed each
            var listed = made.computeIfAbsent(type, t -> new TreeMap<>());
            for (ItemStack result : results) {
                // the book that stands for a piece's own parts is nothing the machine makes
                if (result.is(net.minecraft.world.item.Items.KNOWLEDGE_BOOK)) continue;
                listed.putIfAbsent(
                    BuiltInRegistries.ITEM.getKey(result.getItem()) + " " + result.getComponentsPatch(), result);
            }
        }
        return one.entrySet().stream()
            .map(e -> new Job(e.getKey(), of(e.getValue()), List.copyOf(made.get(e.getKey()).values())))
            .sorted(Comparator.comparing((Job j) -> ResourceLocation.parse(j.type()).getPath()))
            .toList();
    }
}
