package dev.packforge.creator;

import com.google.gson.GsonBuilder;
import com.google.gson.JsonParser;
import dev.packforge.PackForge;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Map;
import java.util.TreeMap;

/**
 * The items the pack is to lose, each with what takes its place in recipes, if anything. It is the pack's own record
 * of the decision; nothing in the game is changed by it.
 */
public final class Removals {
    private final Path file;
    private final Map<String, String> items = new TreeMap<>();

    public Removals(Path config) {
        file = config.resolve("packforge/items/removed.json");
        if (!Files.isRegularFile(file)) return;
        try {
            JsonParser.parseString(Files.readString(file)).getAsJsonObject().entrySet()
                .forEach(e -> items.put(e.getKey(), e.getValue().getAsString()));
        } catch (IOException | RuntimeException e) {
            PackForge.LOG.warn("[PACKFORGE] could not read {}", file, e);
        }
    }

    public Map<String, String> all() { return java.util.Collections.unmodifiableMap(items); }

    public boolean flagged(String item) { return items.containsKey(item); }

    /** What replaces the item, or an empty string. */
    public String substitute(String item) { return items.getOrDefault(item, ""); }

    public void flag(String item, String substitute) {
        items.put(item, substitute);
        write();
    }

    public void keep(String item) {
        if (items.remove(item) != null) write();
    }

    private void write() {
        try {
            Files.createDirectories(file.getParent());
            Files.writeString(file,
                new GsonBuilder().setPrettyPrinting().disableHtmlEscaping().create().toJson(items) + "\n");
        } catch (IOException e) {
            PackForge.LOG.warn("[PACKFORGE] could not write {}", file, e);
        }
    }
}
