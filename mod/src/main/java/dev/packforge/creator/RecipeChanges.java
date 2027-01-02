package dev.packforge.creator;

import com.google.gson.GsonBuilder;
import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.mojang.serialization.JsonOps;
import dev.packforge.PackForge;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.core.registries.Registries;
import net.minecraft.network.protocol.game.ClientboundUpdateRecipesPacket;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.server.MinecraftServer;
import net.minecraft.tags.TagKey;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.crafting.Recipe;
import net.minecraft.world.item.crafting.RecipeHolder;
import net.minecraft.world.item.crafting.RecipeManager;
import net.neoforged.fml.loading.FMLPaths;
import net.neoforged.neoforge.event.OnDatapackSyncEvent;
import net.neoforged.neoforge.event.server.ServerStartedEvent;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.WeakHashMap;
import java.util.stream.Collectors;

/**
 * Carries the removals into recipes: a recipe that makes a removed item goes, one that needs it takes the substitute,
 * and goes without one. The game's recipes are changed while this is on, and the same changes are written as data pack
 * files under {@code config/packforge/export/recipes}, which a pack can ship without Pack Forge.
 */
public final class RecipeChanges {
    /** {@code recipe} is null where the recipe goes; {@code json} is the file that does the same in a data pack. */
    public record Change(ResourceLocation id, RecipeHolder<?> recipe, JsonObject json) {}

    private static final Map<RecipeManager, List<RecipeHolder<?>>> ORIGINALS = new WeakHashMap<>();

    private RecipeChanges() {}

    /** The recipes as the packs and mods give them, before any change here. */
    public static synchronized List<RecipeHolder<?>> originals(MinecraftServer server) {
        return ORIGINALS.computeIfAbsent(server.getRecipeManager(), m -> List.copyOf(m.getRecipes()));
    }

    public static List<Change> plan(MinecraftServer server, Map<String, String> removals) {
        Set<Item> removed = removals.keySet().stream()
            .map(k -> BuiltInRegistries.ITEM.get(ResourceLocation.parse(k))).collect(Collectors.toSet());
        var registries = server.registryAccess();
        var ops = registries.createSerializationContext(JsonOps.INSTANCE);
        List<Change> out = new ArrayList<>();
        for (RecipeHolder<?> holder : originals(server)) {
            Recipe<?> recipe = holder.value();
            ItemStack result = Reading.of(recipe, registries).result();
            if (!result.isEmpty() && removed.contains(result.getItem())) {
                out.add(gone(holder));
                continue;
            }
            List<Item> used = removed.stream().filter(i -> Recipes.uses(recipe, i.getDefaultInstance(), registries)).toList();
            if (used.isEmpty()) continue;
            var written = Recipe.CODEC.encodeStart(ops, recipe).result().orElse(null);
            JsonElement json = written == null ? null : written.deepCopy();
            if (json != null) {
                for (Item item : used) {
                    String with = removals.get(BuiltInRegistries.ITEM.getKey(item).toString());
                    if (!with.isEmpty() && !removals.containsKey(with)) swap(json, item, with, removed);
                }
            }
            boolean changed = json != null && !json.equals(written);
            Recipe<?> next = changed ? Recipe.CODEC.parse(ops, json).result().orElse(null) : null;
            if (next != null) {
                out.add(new Change(holder.id(), new RecipeHolder<>(holder.id(), next), json.getAsJsonObject()));
            } else if (used.stream().anyMatch(i -> Recipes.breaks(recipe, i, removed, registries))) {
                out.add(gone(holder));
            }
        }
        out.sort(Comparator.comparing(c -> c.id().toString()));
        return out;
    }

    private static Change gone(RecipeHolder<?> holder) {
        JsonObject never = new JsonObject();
        never.addProperty("type", "neoforge:false");
        JsonArray conditions = new JsonArray();
        conditions.add(never);
        JsonObject json = new JsonObject();
        json.add("neoforge:conditions", conditions);
        return new Change(holder.id(), null, json);
    }

    /**
     * Puts the substitute where an ingredient names the item, or names a tag that holds nothing but removed items.
     * Results name their item by {@code id}, so they are left alone.
     */
    private static void swap(JsonElement at, Item item, String with, Set<Item> removed) {
        if (at.isJsonArray()) {
            at.getAsJsonArray().forEach(e -> swap(e, item, with, removed));
            return;
        }
        if (!at.isJsonObject()) return;
        JsonObject object = at.getAsJsonObject();
        if (object.has("item") && object.get("item").isJsonPrimitive()
                && object.get("item").getAsString().equals(BuiltInRegistries.ITEM.getKey(item).toString())) {
            object.addProperty("item", with);
        } else if (object.has("tag") && object.get("tag").isJsonPrimitive()) {
            var tag = TagKey.create(Registries.ITEM, ResourceLocation.parse(object.get("tag").getAsString()));
            var members = BuiltInRegistries.ITEM.getTag(tag).map(s -> s.stream().map(h -> h.value()).toList())
                .orElse(List.of());
            if (members.contains(item) && removed.containsAll(members)) {
                object.remove("tag");
                object.addProperty("item", with);
            }
        } else {
            object.entrySet().forEach(e -> swap(e.getValue(), item, with, removed));
        }
    }

    /** Turns the changes on, with the removals as they are now, or off. */
    public static void apply(MinecraftServer server, boolean on) {
        Path items = FMLPaths.CONFIGDIR.get().resolve("packforge/items");
        try {
            Files.createDirectories(items);
            if (on) Files.writeString(items.resolve("applied"), "The flagged items are taken out of the recipes.\n");
            else Files.deleteIfExists(items.resolve("applied"));
            var changes = on ? plan(server, new Removals(FMLPaths.CONFIGDIR.get()).all()) : List.<Change>of();
            use(server, changes);
            write(FMLPaths.CONFIGDIR.get().resolve("packforge/export/recipes"), changes);
        } catch (IOException e) {
            PackForge.LOG.warn("[PACKFORGE] could not apply the removals", e);
        }
    }

    public static boolean applied() {
        return Files.exists(FMLPaths.CONFIGDIR.get().resolve("packforge/items/applied"));
    }

    /** Gives the game its own recipes with these changes, and no other. */
    static void use(MinecraftServer server, List<Change> changes) {
        Map<ResourceLocation, RecipeHolder<?>> recipes = new LinkedHashMap<>();
        originals(server).forEach(r -> recipes.put(r.id(), r));
        for (Change change : changes) {
            if (change.recipe() == null) recipes.remove(change.id());
            else recipes.put(change.id(), change.recipe());
        }
        server.getRecipeManager().replaceRecipes(recipes.values());
        var packet = new ClientboundUpdateRecipesPacket(server.getRecipeManager().getOrderedRecipes());
        server.getPlayerList().getPlayers().forEach(p -> p.connection.send(packet));
    }

    /** The folder holds these changes only: files from an earlier run are removed. */
    static void write(Path folder, List<Change> changes) throws IOException {
        if (Files.isDirectory(folder)) {
            try (var old = Files.walk(folder)) {
                for (Path path : old.sorted(Comparator.reverseOrder()).toList()) Files.delete(path);
            }
        }
        var gson = new GsonBuilder().setPrettyPrinting().disableHtmlEscaping().create();
        for (Change change : changes) {
            Path file = folder.resolve("data/" + change.id().getNamespace() + "/recipe/" + change.id().getPath() + ".json");
            Files.createDirectories(file.getParent());
            Files.writeString(file, gson.toJson(change.json()) + "\n");
        }
    }

    public static void onStarted(ServerStartedEvent event) {
        if (applied()) apply(event.getServer(), true);
    }

    /** After {@code /reload} the recipes are the packs' again, so the changes go back on. */
    public static void onReload(OnDatapackSyncEvent event) {
        if (event.getPlayer() == null && applied()) apply(event.getPlayerList().getServer(), true);
    }
}
