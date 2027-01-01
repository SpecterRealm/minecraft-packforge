package dev.packforge.creator;

import com.google.gson.GsonBuilder;
import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import dev.packforge.PackForge;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.core.registries.Registries;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.tags.TagKey;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Set;
import java.util.stream.Stream;

/**
 * Item groups made in the crate. {@code config/packforge/groups/} holds them as plain item ids; a copy in the format of
 * Collapsible Groups is what JEI shows. Another grouping system gets its own copy from the same files.
 */
public final class Groups {
    private static final String COPY = "custom_";

    public record Group(String slug, String name, Set<String> items) {}

    private final Path own, copies;

    public Groups(Path config) {
        own = config.resolve("packforge/groups");
        copies = config.resolve("collapsiblegroups/groups");
    }

    public static String slug(String name) {
        return name.toLowerCase(Locale.ROOT).replaceAll("[^a-z0-9]+", "_").replaceAll("^_+|_+$", "");
    }

    public List<Group> mine() {
        List<Group> out = new ArrayList<>();
        for (Path file : json(own)) {
            try {
                JsonObject g = JsonParser.parseString(Files.readString(file)).getAsJsonObject();
                Set<String> items = new LinkedHashSet<>();
                g.getAsJsonArray("items").forEach(i -> items.add(i.getAsString()));
                String slug = file.getFileName().toString().replace(".json", "");
                out.add(new Group(slug, g.get("name").getAsString(), items));
            } catch (IOException | RuntimeException e) {
                PackForge.LOG.warn("[PACKFORGE] could not read {}", file, e);
            }
        }
        return out;
    }

    public void save(Group group) throws IOException {
        JsonArray ids = new JsonArray();
        JsonArray nodes = new JsonArray();
        for (String id : group.items()) {
            ids.add(id);
            JsonObject node = new JsonObject();
            node.addProperty("type", "item");
            node.addProperty("id", id);
            nodes.add(node);
        }
        JsonObject plain = new JsonObject();
        plain.addProperty("name", group.name());
        plain.add("items", ids);

        JsonObject copy = new JsonObject();
        copy.addProperty("schema_version", 1);
        copy.addProperty("id", COPY + group.slug());
        JsonObject name = new JsonObject();
        name.addProperty("fallback", group.name());
        copy.add("name", name);
        copy.addProperty("enabled", true);
        if (nodes.size() == 1) {
            copy.add("filter", nodes.get(0));
        } else {
            JsonObject any = new JsonObject();
            any.add("any", nodes);
            copy.add("filter", any);
        }
        write(own.resolve(group.slug() + ".json"), plain);
        write(copies.resolve(COPY + group.slug() + ".json"), copy);
    }

    public void delete(String slug) throws IOException {
        Files.deleteIfExists(own.resolve(slug + ".json"));
        Files.deleteIfExists(copies.resolve(COPY + slug + ".json"));
        mark(id(slug), false);
    }

    /** The pack's other groups: those this screen did not make. */
    public List<JsonObject> others() {
        List<JsonObject> out = new ArrayList<>();
        for (Path file : json(copies)) {
            if (file.getFileName().toString().startsWith(COPY)) continue;
            try {
                out.add(JsonParser.parseString(Files.readString(file)).getAsJsonObject());
            } catch (IOException | RuntimeException e) {
                PackForge.LOG.warn("[PACKFORGE] could not read {}", file, e);
            }
        }
        return out;
    }

    /** The ids of the groups marked as completed, whoever made them. */
    public Set<String> done() {
        Set<String> out = new LinkedHashSet<>();
        if (!Files.isRegularFile(doneFile())) return out;
        try {
            JsonParser.parseString(Files.readString(doneFile())).getAsJsonObject().getAsJsonArray("done")
                .forEach(i -> out.add(i.getAsString()));
        } catch (IOException | RuntimeException e) {
            PackForge.LOG.warn("[PACKFORGE] could not read {}", doneFile(), e);
        }
        return out;
    }

    public void mark(String id, boolean completed) throws IOException {
        Set<String> ids = done();
        if (completed ? !ids.add(id) : !ids.remove(id)) return;
        JsonArray list = new JsonArray();
        ids.forEach(list::add);
        JsonObject content = new JsonObject();
        content.add("done", list);
        write(doneFile(), content);
    }

    private Path doneFile() { return own.resolveSibling("groups-done.json"); }

    /** The id a saved group has in Collapsible Groups. */
    public static String id(String slug) { return COPY + slug; }

    /** Whether a Collapsible Groups filter takes the item; kinds of filter this does not know take nothing. */
    public static boolean takes(JsonElement filter, ItemStack item) {
        if (filter == null || !filter.isJsonObject()) return false;
        JsonObject f = filter.getAsJsonObject();
        if (f.has("any")) return f.getAsJsonArray("any").asList().stream().anyMatch(n -> takes(n, item));
        if (f.has("all")) return f.getAsJsonArray("all").asList().stream().allMatch(n -> takes(n, item));
        ResourceLocation key = BuiltInRegistries.ITEM.getKey(item.getItem());
        if (f.has("id")) return f.get("id").getAsString().equals(key.toString());
        if (f.has("namespace")) return f.get("namespace").getAsString().equals(key.getNamespace());
        if (f.has("tag")) {
            ResourceLocation tag = ResourceLocation.tryParse(f.get("tag").getAsString());
            return tag != null && item.is(TagKey.<Item>create(Registries.ITEM, tag));
        }
        return false;
    }

    private static List<Path> json(Path folder) {
        if (!Files.isDirectory(folder)) return List.of();
        try (Stream<Path> files = Files.list(folder)) {
            return files.filter(f -> f.toString().endsWith(".json")).sorted().toList();
        } catch (IOException e) {
            PackForge.LOG.warn("[PACKFORGE] could not list {}", folder, e);
            return List.of();
        }
    }

    private static void write(Path file, JsonObject content) throws IOException {
        Files.createDirectories(file.getParent());
        Files.writeString(file, new GsonBuilder().setPrettyPrinting().create().toJson(content) + "\n");
    }
}
