package dev.packforge.export;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.world.level.block.Block;
import net.neoforged.fml.ModList;

import java.lang.reflect.Field;

/**
 * Block generators (Cobblegen Galore): each tier's speed modifier and the mod's cycle length. Read by reflection so Pack Forge
 * needs no jar of the mod. Per cycle a generator makes floor(result count x tier modifier x recipe speed), up to one stack;
 * the recipe speed comes from the recipes themselves (default 1).
 */
public class GeneratorsExporter implements Exporter {
    @Override public String id() { return "generators"; }
    @Override public boolean present() { return ModList.get().isLoaded("cobblegengalore"); }

    @Override public boolean ready() { return present(); }

    @Override
    public JsonElement export() throws Exception {
        JsonObject root = new JsonObject();
        try {
            Class<?> cfg = Class.forName("cy.jdkdigital.cobblegengalore.Config");
            java.lang.reflect.Field tf = cfg.getDeclaredField("TICK_RATE"); tf.setAccessible(true);
            Object v = tf.get(null);
            root.addProperty("tickRate", ((Number) v.getClass().getMethod("get").invoke(v)).intValue());
        } catch (Throwable t) { root.addProperty("tickRateError", t.toString()); }
        JsonArray tiers = new JsonArray();
        for (Block b : BuiltInRegistries.BLOCK) {
            var id = BuiltInRegistries.BLOCK.getKey(b);
            if (!id.getNamespace().equals("cobblegengalore")) continue;
            try {
                Field f = b.getClass().getField("modifier");
                JsonObject o = new JsonObject();
                o.addProperty("id", id.toString());
                o.addProperty("modifier", f.getInt(b));
                tiers.add(o);
            } catch (NoSuchFieldException ignored) { }
        }
        root.add("tiers", tiers);
        return root;
    }
}
