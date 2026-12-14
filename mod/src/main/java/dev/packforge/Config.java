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

    private static final String DEFAULT_FILE = """
        # Pack Forge settings. Delete this file to get the defaults back.
        # auto: what to capture by itself, once per game session, a few seconds after you join a world.
        #       "all", or a comma list (jei,keybindings,fuel,fluids,items,blocks,emc), or empty for nothing.
        auto=all
        # exit: quit the game when the auto capture is done (for unattended runs). Normally false.
        exit=false
        # delay: ticks to wait after joining a world before capturing (20 ticks = 1 second).
        delay=100
        # login: also watch what a player is given when they join (items, chat) for login.seconds, into login.json
        login=true
        login.seconds=30
        # trades: include villager trades in auto=all. Slow (map trades search for structures; froze a client for 3 minutes). /packforge dump trades works any time.
        trades=false
        # snapshots: when the capture ends, also copy quests, kubejs, defaultconfigs and datapacks into snapshots/auto-<name>
        snapshots=true
        # out: where files go. Empty means <game folder>/packforge
        out=
        # jei.data: also dump recipes that come from data files (large; Pack Forge already has them)
        jei.data=false
        """;

    private static Properties load() {
        Properties p = new Properties();
        Path f = FMLPaths.CONFIGDIR.get().resolve("packforge.properties");
        if (!Files.exists(f)) {
            try { Files.writeString(f, DEFAULT_FILE.stripIndent()); } catch (IOException e) { PackForge.LOG.warn("could not write {}", f, e); }
        }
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
