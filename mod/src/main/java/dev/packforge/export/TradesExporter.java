package dev.packforge.export;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.world.entity.EntityType;
import net.minecraft.world.entity.npc.Villager;
import net.minecraft.world.entity.npc.VillagerData;
import net.minecraft.world.entity.npc.VillagerType;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.trading.MerchantOffer;

import java.lang.reflect.Method;
import java.util.LinkedHashMap;
import java.util.Map;

/**
 * Villager trades per profession and level. Trade lists are code, not data, so this makes real villagers on the server, levels
 * them up one by one and records what they offer; many samples per profession because each villager picks a few trades at random.
 * Mod professions and trade events are included, since the villager asks the same hooks the game does.
 */
public class TradesExporter implements Exporter {
    private static final int SAMPLES = 48;

    @Override public String id() { return "trades"; }
    /** Slow: explorer-map trades search for structures and froze a client for minutes. Opt in with trades=true or /packforge dump trades. */
    @Override public boolean auto() { return dev.packforge.Config.flag("trades"); }
    @Override public boolean ready() { return Server.get() != null && Server.get().overworld() != null; }

    private static String stack(ItemStack s) {
        return s.isEmpty() ? "" : BuiltInRegistries.ITEM.getKey(s.getItem()) + " x" + s.getCount();
    }

    @Override
    public JsonElement export() throws Exception {
        var level = Server.get().overworld();
        Method update = Villager.class.getDeclaredMethod("updateTrades");
        update.setAccessible(true);
        JsonArray professions = new JsonArray();
        for (var pe : BuiltInRegistries.VILLAGER_PROFESSION.entrySet()) {
            var prof = pe.getValue();
            Map<String, JsonObject> seen = new LinkedHashMap<>();
            String error = null;
            for (int sample = 0; sample < SAMPLES; sample++) {
                try {
                    Villager v = new Villager(EntityType.VILLAGER, level);
                    v.setVillagerData(new VillagerData(VillagerType.PLAINS, prof, 1));
                    v.getOffers();                       // level 1 trades
                    int from = 0;
                    for (int lvl = 1; lvl <= 5; lvl++) {
                        if (lvl > 1) {
                            v.setVillagerData(v.getVillagerData().setLevel(lvl));
                            update.invoke(v);
                        }
                        var offers = v.getOffers();
                        for (int i = from; i < offers.size(); i++) {
                            MerchantOffer m = offers.get(i);
                            String key = lvl + "|" + stack(m.getBaseCostA()) + "|" + stack(m.getCostB()) + "|" + stack(m.getResult());
                            JsonObject o = seen.computeIfAbsent(key, k -> {
                                JsonObject x = new JsonObject();
                                x.addProperty("level", 0);
                                x.addProperty("buy", stack(m.getBaseCostA()));
                                x.addProperty("buy2", stack(m.getCostB()));
                                x.addProperty("sell", stack(m.getResult()));
                                x.addProperty("maxUses", m.getMaxUses());
                                x.addProperty("xp", m.getXp());
                                x.addProperty("seen", 0);
                                return x;
                            });
                            o.addProperty("level", lvl);
                            o.addProperty("seen", o.get("seen").getAsInt() + 1);
                        }
                        from = offers.size();
                    }
                    v.discard();
                } catch (Throwable t) {
                    error = String.valueOf(t.getCause() != null ? t.getCause() : t);
                }
            }
            JsonObject o = new JsonObject();
            o.addProperty("profession", pe.getKey().location().toString());
            o.addProperty("samples", SAMPLES);
            if (error != null) o.addProperty("error", error);
            JsonArray trades = new JsonArray();
            seen.values().forEach(trades::add);
            o.add("trades", trades);
            professions.add(o);
        }
        JsonObject root = new JsonObject();
        root.add("professions", professions);
        return root;
    }
}
