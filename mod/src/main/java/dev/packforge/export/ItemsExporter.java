package dev.packforge.export;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import net.minecraft.core.component.TypedDataComponent;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.world.item.Item;

/**
 * Every item with its stack size, durability, rarity and default data components (food, tool, attribute modifiers,
 * and anything mods store there, such as energy). Component values are written as text, cut to 200 characters.
 */
public class ItemsExporter implements Exporter, Compact {
    @Override public String id() { return "items"; }
    @Override public boolean ready() { return true; }

    @Override
    public JsonElement export() {
        JsonArray list = new JsonArray();
        for (Item item : BuiltInRegistries.ITEM) {
            JsonObject o = new JsonObject();
            o.addProperty("id", BuiltInRegistries.ITEM.getKey(item).toString());
            o.addProperty("maxStack", item.getDefaultMaxStackSize());
            o.addProperty("maxDamage", item.getDefaultInstance().getMaxDamage());
            try { o.addProperty("rarity", item.getDefaultInstance().getRarity().name()); } catch (Throwable ignored) { }
            JsonObject comps = new JsonObject();
            try {
                for (TypedDataComponent<?> c : item.components()) {
                    var key = BuiltInRegistries.DATA_COMPONENT_TYPE.getKey(c.type());
                    if (key == null) continue;
                    String v = String.valueOf(c.value());
                    comps.addProperty(key.toString(), v.length() > 200 ? v.substring(0, 200) : v);
                }
            } catch (Throwable ignored) { }
            if (!comps.isEmpty()) o.add("components", comps);
            list.add(o);
        }
        JsonObject root = new JsonObject();
        root.add("items", list);
        return root;
    }
}
