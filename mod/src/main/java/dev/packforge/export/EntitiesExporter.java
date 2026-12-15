package dev.packforge.export;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import net.minecraft.core.registries.BuiltInRegistries;

/** Every entity type: spawn category, size, fire immunity, whether it can be summoned. */
public class EntitiesExporter implements Exporter {
    @Override public String id() { return "entities"; }
    @Override public boolean ready() { return true; }

    @Override
    public JsonElement export() {
        JsonArray list = new JsonArray();
        for (var t : BuiltInRegistries.ENTITY_TYPE) {
            JsonObject o = new JsonObject();
            o.addProperty("id", BuiltInRegistries.ENTITY_TYPE.getKey(t).toString());
            o.addProperty("category", t.getCategory().getName());
            o.addProperty("width", t.getWidth());
            o.addProperty("height", t.getHeight());
            o.addProperty("fireImmune", t.fireImmune());
            o.addProperty("summonable", t.canSummon());
            list.add(o);
        }
        JsonObject root = new JsonObject();
        root.add("entities", list);
        return root;
    }
}
