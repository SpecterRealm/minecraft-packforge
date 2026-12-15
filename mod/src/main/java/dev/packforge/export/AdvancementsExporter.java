package dev.packforge.export;

import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.mojang.serialization.JsonOps;
import net.minecraft.advancements.Advancement;
import net.minecraft.resources.RegistryOps;

/** Every advancement with its parent, criteria and rewards, as loaded. Quest packs often key off these. */
public class AdvancementsExporter implements Exporter, Compact {
    @Override public String id() { return "advancements"; }
    @Override public boolean ready() { return Server.get() != null; }

    @Override
    public JsonElement export() {
        var server = Server.get();
        var ops = RegistryOps.create(JsonOps.INSTANCE, server.registryAccess());
        JsonObject all = new JsonObject();
        int failed = 0;
        for (var h : server.getAdvancements().getAllAdvancements()) {
            try { all.add(h.id().toString(), Advancement.CODEC.encodeStart(ops, h.value()).getOrThrow()); }
            catch (Throwable e) { failed++; }
        }
        JsonObject root = new JsonObject();
        root.addProperty("failed", failed);
        root.add("advancements", all);
        return root;
    }
}
