package dev.packforge.creator;

import com.google.gson.Gson;
import com.google.gson.reflect.TypeToken;
import dev.packforge.PackForge;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.LinkedHashSet;
import java.util.Set;

/**
 * Which changes to the screen the developer has accepted. It is one person's view of the tool, kept in their own game
 * folder and never part of a pack.
 */
public final class SignOffs {
    private final Path file;
    private final Set<String> accepted = new LinkedHashSet<>();

    public SignOffs(Path config) {
        file = config.resolve("packforge/signed-off.json");
        if (!Files.isRegularFile(file)) return;
        try {
            Set<String> read = new Gson().fromJson(Files.readString(file), new TypeToken<Set<String>>() {}.getType());
            if (read != null) accepted.addAll(read);
        } catch (IOException | com.google.gson.JsonParseException e) {
            PackForge.LOG.warn("[PACKFORGE] could not read {}", file, e);
        }
    }

    public boolean accepted(String change) { return accepted.contains(change); }

    public void accept(String change) {
        if (!accepted.add(change)) return;
        try {
            Files.createDirectories(file.getParent());
            Files.writeString(file, new Gson().toJson(accepted));
        } catch (IOException e) {
            PackForge.LOG.warn("[PACKFORGE] could not write {}", file, e);
        }
    }
}
