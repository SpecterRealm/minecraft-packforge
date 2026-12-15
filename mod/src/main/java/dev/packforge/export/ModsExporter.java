package dev.packforge.export;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import net.neoforged.fml.ModList;

/** Every loaded mod: id, name, version, the jar it came from, and what it depends on (with version ranges). */
public class ModsExporter implements Exporter {
    @Override public String id() { return "mods"; }
    @Override public boolean ready() { return true; }

    @Override
    public JsonElement export() {
        JsonArray list = new JsonArray();
        for (var info : ModList.get().getMods()) {
            JsonObject o = new JsonObject();
            o.addProperty("id", info.getModId());
            o.addProperty("name", info.getDisplayName());
            o.addProperty("version", info.getVersion().toString());
            try { o.addProperty("jar", info.getOwningFile().getFile().getFileName()); } catch (Throwable ignored) { }
            try { o.addProperty("license", info.getOwningFile().getLicense()); } catch (Throwable ignored) { }
            JsonArray deps = new JsonArray();
            for (var d : info.getDependencies()) {
                JsonObject dep = new JsonObject();
                dep.addProperty("id", d.getModId());
                dep.addProperty("range", String.valueOf(d.getVersionRange()));
                try { dep.addProperty("type", d.getType().name()); } catch (Throwable ignored) { }
                try { dep.addProperty("side", d.getSide().name()); } catch (Throwable ignored) { }
                deps.add(dep);
            }
            o.add("dependencies", deps);
            list.add(o);
        }
        JsonObject root = new JsonObject();
        root.add("mods", list);
        return root;
    }
}
