package dev.packforge.export;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import net.minecraft.core.Registry;
import net.minecraft.core.registries.BuiltInRegistries;

/**
 * Every registry and the ids in it (sounds, menus, recipe types, particle types, damage types, enchantments, ...), so two runs
 * can be diffed for what a mod registers. Items, blocks and fluids are counts only, since they have their own files.
 */
public class RegistriesExporter implements Exporter, Compact {
    private static final java.util.Set<String> COUNT_ONLY = java.util.Set.of("minecraft:item", "minecraft:block", "minecraft:fluid");

    @Override public String id() { return "registries"; }
    @Override public boolean ready() { return true; }

    private static void put(JsonObject into, Registry<?> r) {
        String key = r.key().location().toString();
        JsonArray ids = new JsonArray();
        if (!COUNT_ONLY.contains(key)) for (var id : r.keySet()) ids.add(id.toString());
        JsonObject o = new JsonObject();
        o.addProperty("count", r.size());
        o.add("ids", ids);
        into.add(key, o);
    }

    @Override
    public JsonElement export() {
        JsonObject root = new JsonObject(), builtin = new JsonObject(), dynamic = new JsonObject();
        for (Registry<?> r : BuiltInRegistries.REGISTRY) put(builtin, r);
        var server = Server.get();
        if (server != null) server.registryAccess().registries().forEach(e -> put(dynamic, e.value()));
        root.add("builtin", builtin);
        root.add("dynamic", dynamic);
        return root;
    }
}
