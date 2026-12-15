package dev.packforge.export;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.level.block.entity.AbstractFurnaceBlockEntity;

/** Burn time of every fuel in ticks, and how many standard smelts (200 ticks each) it gives. */
public class FuelExporter implements Exporter {
    @Override public String id() { return "fuel"; }
    @Override public boolean ready() { return true; }

    @Override
    public JsonElement export() {
        JsonArray list = new JsonArray();
        var vanilla = AbstractFurnaceBlockEntity.getFuel();
        for (Item item : BuiltInRegistries.ITEM) {
            ItemStack stack = new ItemStack(item);
            int t = 0;
            try { t = stack.getBurnTime(null); } catch (Throwable ignored) { }
            if (t < 0) t = vanilla.getOrDefault(item, 0);
            if (t <= 0) continue;
            JsonObject o = new JsonObject();
            o.addProperty("id", BuiltInRegistries.ITEM.getKey(item).toString());
            o.addProperty("burnTicks", t);
            o.addProperty("smelts", t / 200.0);
            list.add(o);
        }
        JsonObject root = new JsonObject();
        root.add("fuels", list);
        return root;
    }
}
