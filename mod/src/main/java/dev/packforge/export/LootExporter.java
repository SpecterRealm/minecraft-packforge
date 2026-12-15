package dev.packforge.export;

import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.mojang.serialization.JsonOps;
import net.minecraft.core.registries.Registries;
import net.minecraft.resources.RegistryOps;
import net.minecraft.resources.ResourceKey;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.world.level.storage.loot.LootTable;

/** Every loot table as the game loaded it (blocks, mobs, chests, fishing, archaeology) after datapacks and KubeJS. */
public class LootExporter implements Exporter, Compact {
    @Override public String id() { return "loot"; }
    @Override public boolean ready() { return Server.get() != null; }

    @Override
    public JsonElement export() {
        var server = Server.get();
        var ops = RegistryOps.create(JsonOps.INSTANCE, server.registryAccess());
        var regs = server.reloadableRegistries();
        JsonObject tables = new JsonObject();
        int failed = 0;
        for (ResourceLocation id : regs.getKeys(Registries.LOOT_TABLE)) {
            try {
                LootTable t = regs.getLootTable(ResourceKey.create(Registries.LOOT_TABLE, id));
                tables.add(id.toString(), LootTable.DIRECT_CODEC.encodeStart(ops, t).getOrThrow());
            } catch (Throwable e) { failed++; }
        }
        JsonObject root = new JsonObject();
        root.addProperty("failed", failed);
        root.add("tables", tables);
        return root;
    }
}
