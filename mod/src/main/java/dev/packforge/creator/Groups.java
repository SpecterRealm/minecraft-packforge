package dev.packforge.creator;

import com.google.gson.GsonBuilder;
import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import dev.packforge.PackForge;
import dev.packforge.creator.adapter.CollapsibleGroupsAdapter;
import dev.packforge.creator.adapter.GroupAdapter;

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
 * Item groups made in the crate, kept in {@code config/packforge/groups/} as plain item ids. These files are the source:
 * each grouping mod gets them through its {@link GroupAdapter}.
 */
public final class Groups {
    private static final String PREFIX = "custom_";

    /** {@code replaces} is the id of another mod's or the pack's group that this one is the edit of, or empty. */
    public record Group(String slug, String name, Set<String> items, String replaces) {}

    private final Path own;
    private final List<GroupAdapter> adapters;

    public Groups(Path config) {
        own = config.resolve("packforge/groups");
        adapters = List.of(new CollapsibleGroupsAdapter(config));
    }

    public List<GroupAdapter> adapters() { return adapters; }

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
                out.add(new Group(slug, g.get("name").getAsString(), items,
                    g.has("replaces") ? g.get("replaces").getAsString() : ""));
            } catch (IOException | RuntimeException e) {
                PackForge.LOG.warn("[PACKFORGE] could not read {}", file, e);
            }
        }
        return out;
    }

    public void save(Group group) throws IOException {
        JsonArray ids = new JsonArray();
        group.items().forEach(ids::add);
        JsonObject plain = new JsonObject();
        plain.addProperty("name", group.name());
        plain.add("items", ids);
        if (!group.replaces().isEmpty()) plain.addProperty("replaces", group.replaces());
        write(own.resolve(group.slug() + ".json"), plain);
        for (GroupAdapter adapter : adapters) adapter.publish(group);
    }

    /** Removes the group; one it replaced comes back. */
    public void delete(String slug) throws IOException {
        Group group = mine().stream().filter(g -> g.slug().equals(slug)).findFirst().orElse(null);
        if (group == null) return;
        Files.deleteIfExists(own.resolve(slug + ".json"));
        for (GroupAdapter adapter : adapters) adapter.withdraw(group);
        mark(id(slug), false);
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

    /** The id a group made here goes by. */
    public static String id(String slug) { return PREFIX + slug; }

    public static List<Path> json(Path folder) {
        if (!Files.isDirectory(folder)) return List.of();
        try (Stream<Path> files = Files.list(folder)) {
            return files.filter(f -> f.toString().endsWith(".json")).sorted().toList();
        } catch (IOException e) {
            PackForge.LOG.warn("[PACKFORGE] could not list {}", folder, e);
            return List.of();
        }
    }

    public static void write(Path file, JsonObject content) throws IOException {
        Files.createDirectories(file.getParent());
        Files.writeString(file, new GsonBuilder().setPrettyPrinting().disableHtmlEscaping().create().toJson(content) + "\n");
    }
}
