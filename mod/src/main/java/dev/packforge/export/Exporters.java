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
    private static final Map<String, Exporter> ALL = new LinkedHashMap<>();
    private static final Set<String> AUTO_DONE = ConcurrentHashMap.newKeySet();

    static {
        if (ModList.get().isLoaded("jei")) {
            register(new dev.packforge.jei.JeiExporter());
        }
        register(new KeybindingsExporter());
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
            Files.writeString(out, GSON.toJson(doc), StandardCharsets.UTF_8);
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

    /**
     * Client tick: once a world has been open for the delay (default 100 ticks), runs the auto exporters that are ready,
     * and tries again every second for those that are not (JEI finishes loading a little after joining).
     */
    public static void tick() {
        if (autoFinished || dev.packforge.Config.get("auto", "").isBlank()) return;
        if (Minecraft.getInstance().level == null) { ticksInWorld = 0; return; }
        ticksInWorld++;
        int delay = Integer.parseInt(dev.packforge.Config.get("delay", "100"));
        if (ticksInWorld >= delay && (ticksInWorld - delay) % 20 == 0) runAuto();
        if (ticksInWorld > delay + 20 * 120) { autoFinished = true; PackForge.LOG.warn("[PACKFORGE] gave up waiting for: {}", dev.packforge.Config.get("auto", "")); }
    }

    private static void runAuto() {
        String auto = dev.packforge.Config.get("auto", "");
        if (auto.isBlank()) return;
        List<String> wanted = List.of(auto.split(","));
        for (String id : wanted) {
            Exporter e = ALL.get(id.trim());
            if (e != null && e.ready() && AUTO_DONE.add(id.trim())) PackForge.LOG.info("[PACKFORGE] auto: {}", run(id.trim()));
        }
        if (AUTO_DONE.containsAll(wanted.stream().map(String::trim).toList())) {
            autoFinished = true;
            if (!dev.packforge.Config.flag("exit")) return;
            PackForge.LOG.info("[PACKFORGE] done");
            Minecraft.getInstance().execute(() -> Minecraft.getInstance().stop());
        }
    }
}
