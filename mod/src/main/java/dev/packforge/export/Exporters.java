package dev.packforge.export;

import com.google.gson.Gson;
import com.google.gson.GsonBuilder;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import dev.packforge.PackForge;
import net.minecraft.client.Minecraft;
import net.neoforged.fml.ModList;
import net.neoforged.fml.loading.FMLPaths;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Instant;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;

/** The exporters Pack Forge knows, how they are run, and where their files go. */
public final class Exporters {
    private static final Gson GSON = new GsonBuilder().setPrettyPrinting().disableHtmlEscaping().create();
    private static final Gson COMPACT = new GsonBuilder().disableHtmlEscaping().create();
    private static final Map<String, Exporter> ALL = new LinkedHashMap<>();
    private static final Set<String> AUTO_DONE = ConcurrentHashMap.newKeySet();

    static {
        if (ModList.get().isLoaded("jei")) {
            register(new dev.packforge.jei.JeiExporter());
        }
        register(new KeybindingsExporter());
        register(new FuelExporter());
        register(new FluidsExporter());
        register(new ItemsExporter());
        register(new BlocksExporter());
        register(new EmcExporter());
        register(new TooltipsExporter());
        register(new ModsExporter());
        register(new BiomesExporter());
        register(new EntitiesExporter());
        register(new LootExporter());
        register(new LootModifiersExporter());
        register(new AdvancementsExporter());
        register(new TagsExporter());
        register(new ConfigExporter());
        register(new GeneratorsExporter());
        // later: registries, config effects, item images, remote APIs...
    }

    private Exporters() {}

    public static void register(Exporter e) { ALL.put(e.id(), e); }

    public static List<String> ids() { return List.copyOf(ALL.keySet()); }

    public static Path outDir() {
        String p = dev.packforge.Config.get("out", "");
        return p != null && !p.isBlank() ? Path.of(p) : FMLPaths.GAMEDIR.get().resolve("packforge");
    }

    /** Runs one exporter now and writes {@code <out>/<id>.json}. Returns a line for the player. */
    public static String run(String id) {
        Exporter e = ALL.get(id);
        if (e == null) return "no exporter called '" + id + "' (have: " + String.join(", ", ids()) + ")";
        if (!e.ready()) return id + " is not ready yet (its data has not loaded; join a world first)";
        try {
            JsonObject doc = new JsonObject();
            doc.addProperty("schema", 1);
            doc.addProperty("exporter", id);
            doc.addProperty("written", Instant.now().toString());
            doc.addProperty("minecraft", net.minecraft.SharedConstants.getCurrentVersion().getName());
            doc.add("data", e.export());
            Path out = outDir().resolve(id + ".json");
            Files.createDirectories(out.getParent());
            Files.writeString(out, (e instanceof Compact ? COMPACT : GSON).toJson(doc), StandardCharsets.UTF_8);
            PackForge.LOG.info("[PACKFORGE] wrote {}", out);
            return "wrote " + out;
        } catch (Throwable t) {
            PackForge.LOG.error("[PACKFORGE] {} failed", id, t);
            return id + " failed: " + t;
        }
    }

    private static int ticksInWorld = 0;
    private static boolean autoFinished = false;

    /** Kept so JEI can announce itself; the real trigger is the client tick below. */
    public static void autoRun() { }

    private static List<String> wanted() {
        String auto = dev.packforge.Config.get("auto", "").trim();
        if (auto.isBlank()) return List.of();
        return auto.equalsIgnoreCase("all") ? ids() : java.util.Arrays.stream(auto.split(",")).map(String::trim).filter(ALL::containsKey).toList();
    }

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
        int delay = Integer.parseInt(dev.packforge.Config.get("delay", "100"));
        List<String> wanted = wanted();
        if (ticksInWorld < delay) {
            if (ticksInWorld % 10 == 0) dev.packforge.Chat.bar("Pack Forge: capture starts in " + ((delay - ticksInWorld) / 20 + 1) + " s");
            return;
        }
        if (ticksInWorld > delay + 20 * 120) {
            autoFinished = true;
            List<String> missing = wanted.stream().filter(i -> !AUTO_DONE.contains(i)).toList();
            PackForge.LOG.warn("[PACKFORGE] gave up waiting for: {}", missing);
            dev.packforge.Chat.say("§cCapture incomplete. Never became ready: " + String.join(", ", missing) + ". Captured: " + AUTO_DONE.size() + "/" + wanted.size() + ". Loot and advancements need a single-player world.");
            return;
        }
        for (String id : wanted) {
            Exporter e = ALL.get(id);
            if (AUTO_DONE.contains(id) || e == null || !e.ready()) continue;
            dev.packforge.Chat.bar("Pack Forge: capturing " + (AUTO_DONE.size() + 1) + "/" + wanted.size() + " – " + id + " …");
            AUTO_DONE.add(id);
            String r = run(id);
            PackForge.LOG.info("[PACKFORGE] auto: {}", r);
            if (r.contains(" failed")) FAILED.add(id);
            dev.packforge.Chat.bar("Pack Forge: captured " + AUTO_DONE.size() + "/" + wanted.size());
            return;                                  // one per tick; the next tick shows the new count
        }
        if (AUTO_DONE.containsAll(wanted)) {
            autoFinished = true;
            PackForge.LOG.info("[PACKFORGE] done");
            dev.packforge.Chat.say("§a§l✔ Capture complete: " + wanted.size() + "/" + wanted.size() + " files saved. It is safe to quit now.§r\n§7" + outDir()
                + (FAILED.isEmpty() ? "" : "\n§cFailed (see the log): " + String.join(", ", FAILED)));
            dev.packforge.Chat.bar("§a§lPack Forge: capture complete, safe to quit");
            if (dev.packforge.Config.flag("exit")) mc.execute(mc::stop);
        } else if (ticksInWorld % 20 == 0) {
            dev.packforge.Chat.bar("Pack Forge: captured " + AUTO_DONE.size() + "/" + wanted.size() + ", waiting for "
                + wanted.stream().filter(i -> !AUTO_DONE.contains(i)).findFirst().orElse("?") + " …");
        }
    }

    private static final Set<String> FAILED = ConcurrentHashMap.newKeySet();

    /** Runs every exporter now (the /packforge all command). Returns one line per exporter. */
    public static String runAll() {
        StringBuilder sb = new StringBuilder();
        for (String id : ids()) sb.append(id).append(": ").append(run(id)).append("; ");
        return sb.toString();
    }
}
