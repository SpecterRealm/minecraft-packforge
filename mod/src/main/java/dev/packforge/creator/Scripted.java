package dev.packforge.creator;

import com.google.gson.JsonParser;
import com.mojang.serialization.JsonOps;
import dev.packforge.PackForge;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.server.MinecraftServer;
import net.minecraft.world.item.crafting.Recipe;
import net.minecraft.world.item.crafting.RecipeHolder;
import net.minecraft.world.item.crafting.RecipeManager;

import java.io.IOException;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.WeakHashMap;

/**
 * Where the game's recipes differ from the data packs' files, which is what scripts such as KubeJS do: recipes that no
 * file has, and files whose recipe is not in the game. A recipe changed under its own name is not told apart, and a
 * file that loads only on some condition is not counted as removed.
 */
public record Scripted(Set<String> added, List<RecipeHolder<?>> removed) {
    public static final Scripted NONE = new Scripted(Set.of(), List.of());
    private static final Map<RecipeManager, Scripted> READ = new WeakHashMap<>();

    /** Nothing without a server, as when playing on someone else's. */
    public static synchronized Scripted of(MinecraftServer server) {
        return server == null ? NONE : READ.computeIfAbsent(server.getRecipeManager(), m -> read(server));
    }

    private static Scripted read(MinecraftServer server) {
        var ops = server.registryAccess().createSerializationContext(JsonOps.INSTANCE);
        Set<ResourceLocation> loaded = new HashSet<>();
        RecipeChanges.originals(server).forEach(h -> loaded.add(h.id()));
        var files = server.getResourceManager().listResources("recipe", id -> id.getPath().endsWith(".json"));
        Set<ResourceLocation> written = new HashSet<>();
        List<RecipeHolder<?>> removed = new ArrayList<>();
        files.forEach((file, resource) -> {
            var path = file.getPath();
            var id = file.withPath(path.substring("recipe/".length(), path.length() - ".json".length()));
            written.add(id);
            if (loaded.contains(id)) return;
            try (var in = resource.openAsReader()) {
                var json = JsonParser.parseReader(in).getAsJsonObject();
                if (json.has("neoforge:conditions")) return;
                Recipe.CODEC.parse(ops, json).result().ifPresent(r -> removed.add(new RecipeHolder<>(id, r)));
            } catch (IOException | RuntimeException e) {
                PackForge.LOG.debug("[PACKFORGE] could not read {}", file, e);
            }
        });
        Set<String> added = new HashSet<>();
        loaded.stream().filter(id -> !written.contains(id)).forEach(id -> added.add(id.toString()));
        PackForge.LOG.info("[PACKFORGE] recipes: {} in no data pack file, {} files not in the game", added.size(),
            removed.size());
        return new Scripted(Set.copyOf(added), List.copyOf(removed));
    }

    public boolean isRemoved(String id) { return removed.stream().anyMatch(h -> h.id().toString().equals(id)); }

    /** Words for a recipe that scripts touched; empty for one as the data packs have it. */
    public String note(String id) {
        return added.contains(id) ? "Added by a script" : isRemoved(id) ? "Removed by a script" : "";
    }
}
