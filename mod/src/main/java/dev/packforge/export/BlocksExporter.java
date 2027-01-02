package dev.packforge.export;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.world.level.block.Block;

/** Every block: hardness, blast resistance, light, whether it has a block entity (is a machine, chest and the like). */
public class BlocksExporter implements Exporter, Compact {
    @Override public String id() { return "blocks"; }
    @Override public boolean ready() { return true; }

    @Override
    public JsonElement export() {
        JsonArray list = new JsonArray();
        for (Block b : BuiltInRegistries.BLOCK) {
            // Pack Forge's own blocks are not part of the pack being read
            if (BuiltInRegistries.BLOCK.getKey(b).getNamespace().equals(dev.packforge.PackForge.ID)) continue;
            JsonObject o = new JsonObject();
            o.addProperty("id", BuiltInRegistries.BLOCK.getKey(b).toString());
            try {
                var s = b.defaultBlockState();
                o.addProperty("hardness", b.defaultDestroyTime());
                o.addProperty("blastResistance", b.getExplosionResistance());
                o.addProperty("light", s.getLightEmission());
                o.addProperty("blockEntity", s.hasBlockEntity());
                o.addProperty("requiresTool", s.requiresCorrectToolForDrops());
            } catch (Throwable ignored) { }
            list.add(o);
        }
        JsonObject root = new JsonObject();
        root.add("blocks", list);
        return root;
    }
}
