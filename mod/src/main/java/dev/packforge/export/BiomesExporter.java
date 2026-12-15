package dev.packforge.export;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import net.minecraft.core.registries.Registries;
import net.minecraft.world.entity.MobCategory;

/**
 * Every biome with its climate and its mob spawn lists (per category: mob, weight, group size). Read from the single-player
 * server, because the client copy of a biome has no spawn data.
 */
public class BiomesExporter implements Exporter {
    @Override public String id() { return "biomes"; }
    @Override public boolean ready() { return Server.get() != null; }

    @Override
    public JsonElement export() {
        var reg = Server.get().registryAccess().registryOrThrow(Registries.BIOME);
        JsonArray list = new JsonArray();
        for (var e : reg.entrySet()) {
            var biome = e.getValue();
            JsonObject o = new JsonObject();
            o.addProperty("id", e.getKey().location().toString());
            o.addProperty("temperature", biome.getBaseTemperature());
            o.addProperty("precipitation", biome.hasPrecipitation());
            JsonObject spawns = new JsonObject();
            var ms = biome.getMobSettings();
            for (MobCategory cat : MobCategory.values()) {
                var wl = ms.getMobs(cat);
                if (wl.isEmpty()) continue;
                JsonArray arr = new JsonArray();
                for (var s : wl.unwrap()) {
                    JsonObject m = new JsonObject();
                    m.addProperty("entity", net.minecraft.core.registries.BuiltInRegistries.ENTITY_TYPE.getKey(s.type).toString());
                    m.addProperty("weight", s.getWeight().asInt());
                    m.addProperty("min", s.minCount);
                    m.addProperty("max", s.maxCount);
                    arr.add(m);
                }
                spawns.add(cat.getName(), arr);
            }
            o.add("spawns", spawns);
            o.addProperty("creatureSpawnProbability", ms.getCreatureProbability());
            list.add(o);
        }
        JsonObject root = new JsonObject();
        root.add("biomes", list);
        return root;
    }
}
