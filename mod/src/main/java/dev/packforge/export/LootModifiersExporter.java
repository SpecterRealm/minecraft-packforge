package dev.packforge.export;

import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.server.packs.resources.Resource;

import java.io.BufferedReader;
import java.util.Map;
import java.util.stream.Collectors;

/**
 * NeoForge global loot modifiers as the loaded datapacks define them. They add or change loot at run time, so a loot table
 * on its own does not show everything a chest or mob gives. Files are kept as text keyed by their resource id.
 */
public class LootModifiersExporter implements Exporter {
    @Override public String id() { return "lootmods"; }
    @Override public boolean ready() { return Server.get() != null; }

    @Override
    public JsonElement export() {
        var rm = Server.get().getResourceManager();
        JsonObject files = new JsonObject();
        for (String dir : new String[]{"loot_modifiers", "neoforge/loot_modifiers"}) {
            Map<ResourceLocation, Resource> found = rm.listResources(dir, p -> p.getPath().endsWith(".json"));
            for (var e : found.entrySet()) {
                try (BufferedReader r = e.getValue().openAsReader()) {
                    files.addProperty(e.getKey().toString(), r.lines().collect(Collectors.joining("\n")));
                } catch (Exception ex) {
                    files.addProperty(e.getKey().toString(), "ERROR " + ex);
                }
            }
        }
        JsonObject root = new JsonObject();
        root.add("files", files);
        return root;
    }
}
