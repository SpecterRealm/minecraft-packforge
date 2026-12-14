package dev.packforge.export;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import net.minecraft.core.Registry;
import net.minecraft.core.registries.BuiltInRegistries;

/** Resolved tag contents as the game sees them after every mod and script: the ground truth for tag handling. */
public class TagsExporter implements Exporter, Compact {
    @Override public String id() { return "tags"; }
    @Override public boolean ready() { return true; }

    private static <T> JsonObject of(Registry<T> reg) {
        JsonObject out = new JsonObject();
        reg.getTags().forEach(pair -> {
            JsonArray members = new JsonArray();
            pair.getSecond().forEach(h -> h.unwrapKey().ifPresent(k -> members.add(k.location().toString())));
            out.add(pair.getFirst().location().toString(), members);
        });
        return out;
    }

    @Override
    public JsonElement export() {
        JsonObject root = new JsonObject();
        root.add("item", of(BuiltInRegistries.ITEM));
        root.add("block", of(BuiltInRegistries.BLOCK));
        root.add("fluid", of(BuiltInRegistries.FLUID));
        root.add("entity_type", of(BuiltInRegistries.ENTITY_TYPE));
        return root;
    }
}
