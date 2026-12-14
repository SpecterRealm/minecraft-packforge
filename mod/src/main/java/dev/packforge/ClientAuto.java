package dev.packforge;

import dev.packforge.export.Exporters;
import net.minecraft.client.Minecraft;

import java.util.List;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;

/** Client side: after joining a world, runs the auto exporters one per tick with progress above the hotbar. */
public final class ClientAuto {
    private static final Set<String> AUTO_DONE = ConcurrentHashMap.newKeySet();
    private static final Set<String> FAILED = ConcurrentHashMap.newKeySet();

    private ClientAuto() {}

    private static int ticksInWorld = 0;
    private static boolean autoFinished = false;

    /**
     * Client tick. After the delay (default 100 ticks in a world) it runs ONE exporter per tick, so the progress line above
     * the hotbar updates between them, and retries the ones that are not ready (JEI, the single-player server) every second.
     * When everything is captured it says so in chat, in green, and that it is safe to quit.
     */
    public static void tick() {
        if (autoFinished || dev.packforge.Config.get("auto", "").isBlank()) return;
        Minecraft mc = Minecraft.getInstance();
        if (mc.level == null || mc.player == null) { ticksInWorld = 0; return; }
        ticksInWorld++;
        LoginWatcher.tick(mc);
        int delay = Integer.parseInt(dev.packforge.Config.get("delay", "100"));
        List<String> wanted = Exporters.wanted();
        if (ticksInWorld < delay) {
            if (ticksInWorld % 10 == 0) Chat.bar("Pack Forge: capture starts in " + ((delay - ticksInWorld) / 20 + 1) + " s");
            return;
        }
        if (ticksInWorld > delay + 20 * 120) {
            autoFinished = true;
            Exporters.writeDone("client", AUTO_DONE, FAILED);
            List<String> missing = wanted.stream().filter(i -> !AUTO_DONE.contains(i)).toList();
            PackForge.LOG.warn("[PACKFORGE] gave up waiting for: {}", missing);
            Chat.say("§cCapture incomplete. Never became ready: " + String.join(", ", missing) + ". Captured: " + AUTO_DONE.size() + "/" + wanted.size() + ". Loot and advancements need a single-player world.");
            return;
        }
        for (String id : wanted) {
            if (AUTO_DONE.contains(id) || !Exporters.ready(id)) continue;
            Chat.bar("Pack Forge: capturing " + (AUTO_DONE.size() + 1) + "/" + wanted.size() + " – " + id + " …");
            AUTO_DONE.add(id);
            String r = Exporters.run(id);
            PackForge.LOG.info("[PACKFORGE] auto: {}", r);
            if (r.contains(" failed")) FAILED.add(id);
            Chat.bar("Pack Forge: captured " + AUTO_DONE.size() + "/" + wanted.size());
            return;                                  // one per tick; the next tick shows the new count
        }
        if (AUTO_DONE.containsAll(wanted) && !LoginWatcher.finished()) {
            if (ticksInWorld % 20 == 0) Chat.bar("Pack Forge: data captured, watching what you are given at login …");
        } else if (AUTO_DONE.containsAll(wanted)) {
            autoFinished = true;
            PackForge.LOG.info("[PACKFORGE] done");
            dev.packforge.export.Snapshots.auto().forEach(l -> PackForge.LOG.info("[PACKFORGE] snapshot {}", l));
            Exporters.writeDone("client", AUTO_DONE, FAILED);
            Chat.say("§a§l✔ Capture complete: " + wanted.size() + "/" + wanted.size() + " files saved. It is safe to quit now.§r\n§7" + Exporters.outDir()
                + (FAILED.isEmpty() ? "" : "\n§cFailed (see the log): " + String.join(", ", FAILED)));
            Chat.bar("§a§lPack Forge: capture complete, safe to quit");
            if (dev.packforge.Config.flag("exit")) mc.execute(mc::stop);
        } else if (ticksInWorld % 20 == 0) {
            Chat.bar("Pack Forge: captured " + AUTO_DONE.size() + "/" + wanted.size() + ", waiting for "
                + wanted.stream().filter(i -> !AUTO_DONE.contains(i)).findFirst().orElse("?") + " …");
        }
    }
}
