package dev.packforge.creator;

import com.google.gson.JsonObject;
import dev.packforge.PackForge;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerPlayer;
import net.neoforged.fml.loading.FMLPaths;
import net.neoforged.neoforge.common.NeoForge;
import net.neoforged.neoforge.event.server.ServerStoppedEvent;
import net.neoforged.neoforge.event.tick.ServerTickEvent;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.time.Instant;
import java.time.LocalDateTime;
import java.time.format.DateTimeFormatter;
import java.util.HashMap;
import java.util.HashSet;
import java.util.Map;
import java.util.Set;
import java.util.UUID;

/**
 * The record of a test run, one JSON line per event, in {@code packforge/sessions/}: what was filled from a crate and
 * which quests were completed, for players with cheats on.
 */
public final class Session {
    private static Path file;
    private static Map<String, Quests.Quest> quests;
    private static final Map<UUID, Set<String>> done = new HashMap<>();
    private static final Set<String> filled = new HashSet<>();

    private Session() {}

    static void init() {
        NeoForge.EVENT_BUS.addListener(ServerTickEvent.Post.class, e -> {
            if (e.getServer().getTickCount() % 20 == 0) watch(e.getServer());
        });
        NeoForge.EVENT_BUS.addListener(ServerStoppedEvent.class, e -> {
            file = null;
            quests = null;
            done.clear();
            filled.clear();
        });
    }

    /** The quest book as the watcher knows it; read again whenever a crate is opened. */
    static void know(Map<String, Quests.Quest> book) { quests = book; }

    private static void watch(MinecraftServer server) {
        for (ServerPlayer player : server.getPlayerList().getPlayers()) {
            if (!player.hasPermissions(2)) continue;
            Progress progress = Progress.of(player).orElse(null);
            if (progress == null) continue;
            if (quests == null) know(Quests.load(Quests.folder(), player.registryAccess()));
            Set<String> before = done.get(player.getUUID());
            Set<String> now = new HashSet<>();
            quests.keySet().stream().filter(id -> progress.state(id) == Progress.State.DONE).forEach(now::add);
            done.put(player.getUUID(), now);
            if (before == null) continue; // what was done before this run is not news
            for (String id : now) {
                if (before.contains(id)) continue;
                JsonObject event = quest("completed", id);
                event.addProperty("after_fill", filled.contains(id));
                write(event);
            }
        }
    }

    static void filled(String id, Kits.Mode mode, int stacks) {
        filled.add(id);
        JsonObject event = quest("fill", id);
        event.addProperty("mode", mode.name().toLowerCase(java.util.Locale.ROOT));
        event.addProperty("stacks", stacks);
        write(event);
    }

    private static JsonObject quest(String what, String id) {
        JsonObject event = new JsonObject();
        event.addProperty("event", what);
        event.addProperty("id", id);
        Quests.Quest quest = quests == null ? null : quests.get(id);
        if (quest != null) {
            event.addProperty("chapter", quest.chapter());
            event.addProperty("title", quest.title().getString());
        }
        return event;
    }

    static void write(JsonObject event) {
        if (file == null) {
            file = FMLPaths.GAMEDIR.get().resolve("packforge/sessions/"
                + LocalDateTime.now().format(DateTimeFormatter.ofPattern("yyyyMMdd-HHmmss")) + ".jsonl");
        }
        event.addProperty("at", Instant.now().toString());
        try {
            Files.createDirectories(file.getParent());
            Files.writeString(file, event + "\n", StandardOpenOption.CREATE, StandardOpenOption.APPEND);
        } catch (IOException e) {
            PackForge.LOG.warn("[PACKFORGE] could not write {}", file, e);
        }
    }

    static Path file() { return file; }
}
