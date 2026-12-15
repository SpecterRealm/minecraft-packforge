package dev.packforge.export;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.mojang.serialization.Codec;
import com.mojang.serialization.JsonOps;
import net.minecraft.core.HolderSet;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.core.registries.Registries;
import net.minecraft.resources.RegistryOps;
import net.minecraft.world.level.levelgen.feature.configurations.OreConfiguration;
import net.minecraft.world.level.levelgen.placement.PlacementModifier;
import net.minecraft.world.level.levelgen.structure.placement.StructurePlacement;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.stream.Collectors;

/**
 * Where things generate: ore veins (blocks, size, height and rarity rules, and the biomes they occur in), structures (type, biomes,
 * placement spacing) and dimensions. Read from the server's registries, so modded worldgen is included.
 */
public class WorldgenExporter implements Exporter {
    @Override public String id() { return "worldgen"; }
    @Override public boolean ready() { return Server.get() != null; }

    private static String key(net.minecraft.core.Holder<?> h) { return h.unwrapKey().map(k -> k.location().toString()).orElse("?"); }

    private static List<String> ids(HolderSet<?> s) {
        List<String> out = new ArrayList<>();
        s.forEach(h -> out.add(key(h)));
        return out;
    }

    private static <T> JsonElement enc(Codec<T> codec, T value, RegistryOps<JsonElement> ops) {
        return codec.encodeStart(ops, value).result().orElse(null);
    }

    @Override
    public JsonElement export() {
        var server = Server.get();
        var access = server.registryAccess();
        RegistryOps<JsonElement> ops = RegistryOps.create(JsonOps.INSTANCE, access);
        JsonObject root = new JsonObject();

        // ore veins: placed features whose configured feature is an OreConfiguration
        var placed = access.registryOrThrow(Registries.PLACED_FEATURE);
        JsonArray ores = new JsonArray();
        Map<String, JsonObject> oreById = new LinkedHashMap<>();
        for (var e : placed.entrySet()) {
            var pf = e.getValue();
            var cf = pf.feature().value();
            if (!(cf.config() instanceof OreConfiguration oc)) continue;
            JsonObject o = new JsonObject();
            o.addProperty("id", e.getKey().location().toString());
            o.addProperty("size", oc.size);
            o.addProperty("discardChanceOnAirExposure", oc.discardChanceOnAirExposure);
            JsonArray targets = new JsonArray();
            for (var t : oc.targetStates) {
                JsonObject x = new JsonObject();
                x.addProperty("block", BuiltInRegistries.BLOCK.getKey(t.state.getBlock()).toString());
                x.add("replaces", enc(net.minecraft.world.level.levelgen.structure.templatesystem.RuleTest.CODEC, t.target, ops));
                targets.add(x);
            }
            o.add("targets", targets);
            JsonArray placement = new JsonArray();
            for (PlacementModifier m : pf.placement()) {
                JsonElement j = enc(PlacementModifier.CODEC, m, ops);
                if (j != null) placement.add(j);
            }
            o.add("placement", placement);
            o.add("biomes", new JsonArray());
            ores.add(o);
            oreById.put(e.getKey().location().toString(), o);
        }
        // which biomes each ore generates in
        var biomes = access.registryOrThrow(Registries.BIOME);
        for (var be : biomes.entrySet()) {
            for (var step : be.getValue().getGenerationSettings().features()) {
                for (var h : step) {
                    JsonObject o = oreById.get(key(h));
                    if (o != null) o.getAsJsonArray("biomes").add(be.getKey().location().toString());
                }
            }
        }
        root.add("ores", ores);

        // structures and the sets that place them
        var structures = access.registryOrThrow(Registries.STRUCTURE);
        JsonArray sArr = new JsonArray();
        for (var e : structures.entrySet()) {
            var s = e.getValue();
            JsonObject o = new JsonObject();
            o.addProperty("id", e.getKey().location().toString());
            o.addProperty("type", BuiltInRegistries.STRUCTURE_TYPE.getKey(s.type()).toString());
            o.addProperty("step", s.step().getName());
            o.addProperty("terrainAdaptation", s.terrainAdaptation().getSerializedName());
            JsonArray bs = new JsonArray();
            ids(s.biomes()).forEach(bs::add);
            o.add("biomes", bs);
            sArr.add(o);
        }
        root.add("structures", sArr);
        var sets = access.registryOrThrow(Registries.STRUCTURE_SET);
        JsonArray setArr = new JsonArray();
        for (var e : sets.entrySet()) {
            JsonObject o = new JsonObject();
            o.addProperty("id", e.getKey().location().toString());
            JsonArray members = new JsonArray();
            for (var m : e.getValue().structures()) {
                JsonObject x = new JsonObject();
                x.addProperty("structure", key(m.structure()));
                x.addProperty("weight", m.weight());
                members.add(x);
            }
            o.add("structures", members);
            o.add("placement", enc(StructurePlacement.CODEC, e.getValue().placement(), ops));
            setArr.add(o);
        }
        root.add("structureSets", setArr);

        // dimensions
        JsonArray dims = new JsonArray();
        for (var e : access.registryOrThrow(Registries.LEVEL_STEM).entrySet()) {
            JsonObject o = new JsonObject();
            o.addProperty("id", e.getKey().location().toString());
            o.addProperty("type", key(e.getValue().type()));
            dims.add(o);
        }
        root.add("dimensions", dims);
        return root;
    }
}
