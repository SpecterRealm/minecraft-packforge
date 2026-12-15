package dev.packforge.export;

import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.mojang.serialization.JsonOps;
import net.minecraft.resources.RegistryOps;
import net.minecraft.world.item.crafting.Recipe;

/** Every recipe the server loaded (all mods, datapacks and scripts), as JSON keyed by recipe id. Works on a dedicated server. */
public class RecipesExporter implements Exporter, Compact {
    @Override public String id() { return "recipes"; }
    @Override public boolean ready() { return Server.get() != null; }

    @Override
    public JsonElement export() {
        var server = Server.get();
        var ops = RegistryOps.create(JsonOps.INSTANCE, server.registryAccess());
        JsonObject all = new JsonObject();
        int failed = 0;
        for (var h : server.getRecipeManager().getRecipes()) {
            try { all.add(h.id().toString(), Recipe.CODEC.encodeStart(ops, h.value()).getOrThrow()); }
            catch (Throwable e) { failed++; }
        }
        JsonObject root = new JsonObject();
        root.addProperty("failed", failed);
        root.add("recipes", all);
        return root;
    }
}
