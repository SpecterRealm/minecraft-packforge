package dev.packforge.export;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import net.minecraft.core.HolderSet;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.core.registries.Registries;
import net.minecraft.world.effect.MobEffectInstance;

/** Enchantments (level, weight, what they apply to), potions with their effects, and every mob effect. */
public class EnchantsExporter implements Exporter {
    @Override public String id() { return "enchants"; }
    @Override public boolean ready() { return Server.get() != null; }

    private static String set(HolderSet<?> s) {
        return s.unwrap().map(t -> "#" + t.location(),
                l -> String.join(",", l.stream().map(h -> h.unwrapKey().map(k -> k.location().toString()).orElse("?")).toList()));
    }

    @Override
    public JsonElement export() {
        JsonObject root = new JsonObject();
        JsonArray ench = new JsonArray();
        var reg = Server.get().registryAccess().registryOrThrow(Registries.ENCHANTMENT);
        for (var e : reg.entrySet()) {
            var en = e.getValue();
            JsonObject o = new JsonObject();
            o.addProperty("id", e.getKey().location().toString());
            o.addProperty("maxLevel", en.getMaxLevel());
            o.addProperty("weight", en.getWeight());
            o.addProperty("anvilCost", en.getAnvilCost());
            o.addProperty("supportedItems", set(en.getSupportedItems()));
            o.addProperty("name", en.description().getString());
            en.definition().primaryItems().ifPresent(p -> o.addProperty("primaryItems", set(p)));
            o.addProperty("exclusiveSet", set(en.exclusiveSet()));
            // Mods like Enchantment Descriptions or Apothic Enchanting ship a one-line ".desc" for each enchantment.
            var loc = e.getKey().location();
            String key = "enchantment." + loc.getNamespace() + "." + loc.getPath() + ".desc";
            String desc = net.minecraft.locale.Language.getInstance().getOrDefault(key, "");
            if (!desc.isEmpty() && !desc.equals(key)) o.addProperty("desc", desc);
            ench.add(o);
        }
        JsonArray potions = new JsonArray();
        for (var e : BuiltInRegistries.POTION.entrySet()) {
            JsonObject o = new JsonObject();
            o.addProperty("id", e.getKey().location().toString());
            JsonArray effects = new JsonArray();
            for (MobEffectInstance m : e.getValue().getEffects()) {
                JsonObject x = new JsonObject();
                x.addProperty("effect", m.getEffect().unwrapKey().map(k -> k.location().toString()).orElse("?"));
                x.addProperty("duration", m.getDuration());
                x.addProperty("amplifier", m.getAmplifier());
                effects.add(x);
            }
            o.add("effects", effects);
            potions.add(o);
        }
        JsonArray effects = new JsonArray();
        for (var e : BuiltInRegistries.MOB_EFFECT.entrySet()) {
            JsonObject o = new JsonObject();
            o.addProperty("id", e.getKey().location().toString());
            o.addProperty("category", e.getValue().getCategory().name());
            effects.add(o);
        }
        root.add("enchantments", ench);
        root.add("potions", potions);
        root.add("effects", effects);
        return root;
    }
}
