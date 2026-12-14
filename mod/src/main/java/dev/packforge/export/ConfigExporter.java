package dev.packforge.export;

import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import net.neoforged.fml.loading.FMLPaths;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Set;
import java.util.stream.Stream;

/**
 * Every config file as the game has it (config/ and defaultconfigs/), as text keyed by path. Machine energy use, processing
 * times and generator rates mostly live here. Files over 300 KB and binary files are skipped (and listed).
 */
public class ConfigExporter implements Exporter, Compact {
    private static final Set<String> TEXT = Set.of("toml", "json", "json5", "cfg", "properties", "txt", "yaml", "yml", "snbt", "ini", "conf");
    private static final long MAX = 300_000;

    @Override public String id() { return "configs"; }
    @Override public boolean ready() { return true; }

    @Override
    public JsonElement export() throws Exception {
        Path game = FMLPaths.GAMEDIR.get();
        JsonObject files = new JsonObject();
        com.google.gson.JsonArray skipped = new com.google.gson.JsonArray();
        for (String dir : new String[]{"config", "defaultconfigs"}) {
            Path root = game.resolve(dir);
            if (!Files.isDirectory(root)) continue;
            try (Stream<Path> walk = Files.walk(root)) {
                for (Path p : (Iterable<Path>) walk.filter(Files::isRegularFile)::iterator) {
                    String rel = game.relativize(p).toString().replace('\\', '/');
                    String name = p.getFileName().toString();
                    String ext = name.contains(".") ? name.substring(name.lastIndexOf('.') + 1).toLowerCase() : "";
                    if (rel.contains("packforge") || name.contains(".bak") || !TEXT.contains(ext)) continue;
                    if (Files.size(p) > MAX) { skipped.add(rel); continue; }
                    try { files.addProperty(rel, Files.readString(p, StandardCharsets.UTF_8)); } catch (Exception e) { skipped.add(rel); }
                }
            }
        }
        JsonObject root = new JsonObject();
        root.add("skipped", skipped);
        root.add("files", files);
        return root;
    }
}
