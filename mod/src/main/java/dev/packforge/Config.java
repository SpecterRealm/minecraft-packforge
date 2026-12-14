package dev.packforge;

import net.neoforged.fml.loading.FMLPaths;

import java.io.IOException;
import java.io.Reader;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Properties;

/**
 * Settings: a system property {@code packforge.<key>} wins, then {@code config/packforge.properties}.
 * Keys: auto (comma list of exporters to run unattended), exit (quit when done), out (folder), jei.data (dump data recipes too).
 */
public final class Config {
    private static final Properties FILE = load();

    private Config() {}

    private static Properties load() {
        Properties p = new Properties();
        Path f = FMLPaths.CONFIGDIR.get().resolve("packforge.properties");
        if (Files.isRegularFile(f)) {
            try (Reader r = Files.newBufferedReader(f)) { p.load(r); } catch (IOException e) { PackForge.LOG.warn("could not read {}", f, e); }
        }
        return p;
    }

    public static String get(String key, String fallback) {
        String v = System.getProperty("packforge." + key);
        return v != null ? v : FILE.getProperty(key, fallback);
    }

    public static boolean flag(String key) { return Boolean.parseBoolean(get(key, "false")); }
}
