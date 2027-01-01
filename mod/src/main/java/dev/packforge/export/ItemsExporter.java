package dev.packforge.export;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import net.minecraft.core.component.DataComponents;
import net.minecraft.core.component.TypedDataComponent;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.component.Tool;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.block.state.BlockState;

/**
 * Every item with its stack size, durability, rarity and default data components (food, tool, attribute modifiers,
 * and anything mods store there, such as energy). Component values are written as text, cut to 200 characters.
 * Tools also get a "tool" object written in full: the tool component's speed and rules, and what the item actually does
 * on a few probe blocks (mining speed, and whether the block drops), which also covers mods that mine in their own code.
 */
public class ItemsExporter implements Exporter, Compact {
    @Override public String id() { return "items"; }
    @Override public boolean ready() { return true; }

    @Override
    public JsonElement export() {
        JsonArray list = new JsonArray();
        for (Item item : BuiltInRegistries.ITEM) {
            // Pack Forge's own items are not part of the pack being read
            if (BuiltInRegistries.ITEM.getKey(item).getNamespace().equals(dev.packforge.PackForge.ID)) continue;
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
            if (item.getDefaultMaxStackSize() == 1) {
                try {
                    JsonObject t = tool(item);
                    if (t != null) o.add("tool", t);
                } catch (Throwable ignored) { }
            }
            list.add(o);
        }
        JsonObject root = new JsonObject();
        root.add("items", list);
        return root;
    }

    private static final Object[][] PROBES = {
        {"stone", Blocks.STONE.defaultBlockState()}, {"deepslate", Blocks.DEEPSLATE.defaultBlockState()},
        {"iron_ore", Blocks.IRON_ORE.defaultBlockState()}, {"diamond_ore", Blocks.DIAMOND_ORE.defaultBlockState()},
        {"obsidian", Blocks.OBSIDIAN.defaultBlockState()}, {"ancient_debris", Blocks.ANCIENT_DEBRIS.defaultBlockState()},
        {"dirt", Blocks.DIRT.defaultBlockState()}, {"oak_log", Blocks.OAK_LOG.defaultBlockState()},
    };

    /** The tool component in full plus probe results, or null when the item neither has one nor mines faster than a hand. */
    private static JsonObject tool(Item item) {
        ItemStack stack = item.getDefaultInstance();
        JsonObject t = new JsonObject();
        Tool comp = stack.get(DataComponents.TOOL);
        if (comp != null) {
            t.addProperty("defaultSpeed", comp.defaultMiningSpeed());
            t.addProperty("damagePerBlock", comp.damagePerBlock());
            JsonArray rules = new JsonArray();
            for (Tool.Rule r : comp.rules()) {
                JsonObject ro = new JsonObject();
                ro.addProperty("blocks", r.blocks().unwrapKey().map(k -> "#" + k.location()).orElse(r.blocks().size() + " blocks"));
                r.speed().ifPresent(v -> ro.addProperty("speed", v));
                r.correctForDrops().ifPresent(v -> ro.addProperty("drops", v));
                rules.add(ro);
            }
            t.add("rules", rules);
        }
        JsonObject probes = new JsonObject();
        boolean any = comp != null;
        for (Object[] p : PROBES) {
            BlockState state = (BlockState) p[1];
            JsonObject po = new JsonObject();
            float speed = stack.getDestroySpeed(state);
            boolean drops = stack.isCorrectToolForDrops(state);
            po.addProperty("speed", speed);
            po.addProperty("drops", drops);
            probes.add((String) p[0], po);
            if (speed > 1.0f || drops) any = true;
        }
        if (!any) return null;
        t.add("probes", probes);
        return t;
    }
}
