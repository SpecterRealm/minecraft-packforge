package dev.packforge;

import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import dev.packforge.export.Exporters;
import net.minecraft.client.Minecraft;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.network.chat.Component;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.item.ItemStack;

import java.util.HashMap;
import java.util.Map;

/**
 * What a player is given when they join: watches the inventory for the first seconds (default 30) and the chat messages that
 * arrive, then writes login.json: the inventory at join, every item that arrived with the tick it arrived on, the chat text,
 * and the inventory at the end. Starter kits and welcome books given by scripts or mods show up here.
 */
final class LoginWatcher {
    private static boolean started = false, done = false;
    private static int ticks = 0;
    private static Map<String, Integer> last = new HashMap<>();
    private static final Map<String, Integer> INITIAL = new HashMap<>();
    private static final JsonArray GAINS = new JsonArray();
    private static final JsonArray CHAT = new JsonArray();

    private LoginWatcher() {}

    static boolean finished() { return done || Config.get("login", "true").equalsIgnoreCase("false"); }

    static void onChat(Component msg) {
        String text = msg.getString();
        if (!started || done || text.startsWith("[Pack Forge]") || text.startsWith("Pack Forge:")) return;
        JsonObject o = new JsonObject();
        o.addProperty("tick", ticks);
        o.addProperty("text", text);
        CHAT.add(o);
    }

    private static Map<String, Integer> snapshot(Player p) {
        Map<String, Integer> m = new HashMap<>();
        for (int i = 0; i < p.getInventory().getContainerSize(); i++) {
            ItemStack s = p.getInventory().getItem(i);
            if (s.isEmpty()) continue;
            m.merge(BuiltInRegistries.ITEM.getKey(s.getItem()) + "|" + s.getHoverName().getString(), s.getCount(), Integer::sum);
        }
        return m;
    }

    private static JsonArray asArray(Map<String, Integer> m) {
        JsonArray a = new JsonArray();
        m.entrySet().stream().sorted(Map.Entry.comparingByKey()).forEach(e -> {
            JsonObject o = new JsonObject();
            String[] k = e.getKey().split("\\|", 2);
            o.addProperty("item", k[0]);
            o.addProperty("name", k.length > 1 ? k[1] : "");
            o.addProperty("count", e.getValue());
            a.add(o);
        });
        return a;
    }

    static void tick(Minecraft mc) {
        if (done || mc.player == null) return;
        if (!started) {
            started = true;
            last = snapshot(mc.player);
            INITIAL.putAll(last);
        }
        ticks++;
        if (ticks % 5 == 0) {
            Map<String, Integer> now = snapshot(mc.player);
            for (var e : now.entrySet()) {
                int before = last.getOrDefault(e.getKey(), 0);
                if (e.getValue() != before) {
                    String[] k = e.getKey().split("\\|", 2);
                    JsonObject o = new JsonObject();
                    o.addProperty("tick", ticks);
                    o.addProperty("item", k[0]);
                    o.addProperty("name", k.length > 1 ? k[1] : "");
                    o.addProperty("change", e.getValue() - before);
                    GAINS.add(o);
                }
            }
            for (var e : last.entrySet()) {
                if (!now.containsKey(e.getKey())) {
                    String[] k = e.getKey().split("\\|", 2);
                    JsonObject o = new JsonObject();
                    o.addProperty("tick", ticks);
                    o.addProperty("item", k[0]);
                    o.addProperty("name", k.length > 1 ? k[1] : "");
                    o.addProperty("change", -e.getValue());
                    GAINS.add(o);
                }
            }
            last = now;
        }
        if (ticks >= 20 * Integer.parseInt(Config.get("login.seconds", "30"))) {
            JsonObject root = new JsonObject();
            root.addProperty("seconds", ticks / 20);
            root.addProperty("gamemode", mc.gameMode == null ? "?" : mc.gameMode.getPlayerMode().getName());
            root.addProperty("dimension", mc.player.level().dimension().location().toString());
            root.add("inventoryAtJoin", asArray(INITIAL));
            root.add("changes", GAINS);
            root.add("chat", CHAT);
            root.add("inventoryAtEnd", asArray(last));
            Exporters.write("login", root);
            done = true;
        }
    }
}
