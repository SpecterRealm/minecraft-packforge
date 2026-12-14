package dev.packforge.export;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import net.minecraft.client.KeyMapping;
import net.minecraft.client.Minecraft;
import net.minecraft.network.chat.Component;

/** Every key binding the game knows (vanilla and mods): name, category, default key and the key it is set to now. */
public class KeybindingsExporter implements Exporter {
    @Override public String id() { return "keybindings"; }

    @Override public boolean ready() { return Minecraft.getInstance().options != null; }

    @Override
    public JsonElement export() {
        JsonArray list = new JsonArray();
        for (KeyMapping k : Minecraft.getInstance().options.keyMappings) {
            JsonObject o = new JsonObject();
            o.addProperty("id", k.getName());
            o.addProperty("name", Component.translatable(k.getName()).getString());
            o.addProperty("category", k.getCategory());
            o.addProperty("categoryName", Component.translatable(k.getCategory()).getString());
            o.addProperty("default", k.getDefaultKey().getName());
            o.addProperty("key", k.saveString());
            o.addProperty("modifier", k.getKeyModifier().name());
            o.addProperty("defaultModifier", k.getDefaultKeyModifier().name());
            o.addProperty("context", String.valueOf(k.getKeyConflictContext()));
            o.addProperty("isDefault", k.isDefault());
            o.addProperty("unbound", k.isUnbound());
            list.add(o);
        }
        JsonObject root = new JsonObject();
        root.add("keys", list);
        root.addProperty("count", list.size());
        return root;
    }
}
