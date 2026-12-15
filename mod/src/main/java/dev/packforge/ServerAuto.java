package dev.packforge;

import dev.packforge.export.Exporters;
import net.neoforged.neoforge.common.NeoForge;
import net.neoforged.neoforge.event.server.ServerStartedEvent;
import net.neoforged.neoforge.event.tick.ServerTickEvent;

import java.util.ArrayList;
import java.util.List;

/**
 * Dedicated server: a few ticks after the server has started, runs every exporter that works without a client, writes
 * {@code done.json}, and (with exit=true) stops the server. This is what lets a script start a server with some mods,
 * collect their data and shut it down with nobody playing.
 */
final class ServerAuto {
    private static boolean started = false, finished = false;
    private static int ticks = 0;

    private ServerAuto() {}

    static void init() {
        NeoForge.EVENT_BUS.addListener(ServerStartedEvent.class, e -> { started = true; ticks = 0; });
        NeoForge.EVENT_BUS.addListener(ServerTickEvent.Post.class, e -> {
            if (!started || finished || Config.get("auto", "").isBlank()) return;
            if (++ticks < Integer.parseInt(Config.get("server.delay", "40"))) return;
            finished = true;
            List<String> done = new ArrayList<>(), failed = new ArrayList<>();
            for (String id : Exporters.wanted()) {
                if (!Exporters.ready(id)) { failed.add(id); continue; }
                String r = Exporters.run(id);
                PackForge.LOG.info("[PACKFORGE] auto: {}", r);
                (r.contains(" failed") ? failed : done).add(id);
            }
            dev.packforge.export.Snapshots.auto().forEach(l -> PackForge.LOG.info("[PACKFORGE] snapshot {}", l));
            Exporters.writeDone("server", done, failed);
            PackForge.LOG.info("[PACKFORGE] done: {} captured, {} failed", done.size(), failed.size());
            if (Config.flag("exit")) e.getServer().halt(false);
        });
    }
}
