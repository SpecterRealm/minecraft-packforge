package dev.packforge.export;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import net.minecraft.client.Minecraft;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.network.chat.Component;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.TooltipFlag;

/**
 * The tooltip text of every item as a player sees it in a world (speed modifiers, "uses 40 FE/t", capacities and the like).
 * Mods put numbers here that exist nowhere in the data files. The first line (the item's name) is kept as "name".
 */
public class TooltipsExporter implements Exporter, Compact {
    @Override public String id() { return "tooltips"; }

    @Override public boolean ready() {
        Minecraft mc = Minecraft.getInstance();
        return mc.level != null && mc.player != null;
    }

    @Override
    public JsonElement export() {
        Minecraft mc = Minecraft.getInstance();
        Item.TooltipContext ctx = Item.TooltipContext.of(mc.level);
        JsonArray list = new JsonArray();
        int failed = 0;
        for (Item item : BuiltInRegistries.ITEM) {
            try {
                var lines = new ItemStack(item).getTooltipLines(ctx, mc.player, TooltipFlag.Default.NORMAL);
                if (lines.isEmpty()) continue;
                JsonObject o = new JsonObject();
                o.addProperty("id", BuiltInRegistries.ITEM.getKey(item).toString());
                o.addProperty("name", lines.get(0).getString());
                if (lines.size() > 1) {
                    JsonArray extra = new JsonArray();
                    for (Component c : lines.subList(1, lines.size())) extra.add(c.getString());
                    o.add("lines", extra);
                    list.add(o);
                }
            } catch (Throwable t) { failed++; }
        }
        JsonObject root = new JsonObject();
        root.addProperty("failed", failed);
        root.add("items", list);
        return root;
    }
}
