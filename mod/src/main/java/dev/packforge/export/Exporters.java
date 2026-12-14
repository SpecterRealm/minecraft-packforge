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

    private static volatile int waitTicks = 0;

    /** Called when some data became available: runs the auto exporters after a short wait (default 100 ticks) so the game settles. */
    public static void autoRun() {
        if (!dev.packforge.Config.get("auto", "").isBlank() && waitTicks == 0) {
            waitTicks = Math.max(1, Integer.parseInt(dev.packforge.Config.get("delay", "100")));
        }
    }

    /** Client tick: counts the wait down, then runs the auto exporters. */
    public static void tick() {
        if (waitTicks > 0 && --waitTicks == 0) runAuto();
    }

    private static void runAuto() {
        String auto = dev.packforge.Config.get("auto", "");
        if (auto.isBlank()) return;
        List<String> wanted = List.of(auto.split(","));
        for (String id : wanted) {
            Exporter e = ALL.get(id.trim());
            if (e != null && e.ready() && AUTO_DONE.add(id.trim())) PackForge.LOG.info("[PACKFORGE] auto: {}", run(id.trim()));
        }
        if (AUTO_DONE.containsAll(wanted.stream().map(String::trim).toList()) && dev.packforge.Config.flag("exit")) {
            PackForge.LOG.info("[PACKFORGE] done");
            Minecraft.getInstance().execute(() -> Minecraft.getInstance().stop());
        }
    }
}
