package dev.packforge.export;

import com.google.gson.Gson;
import com.google.gson.GsonBuilder;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import dev.packforge.PackForge;
import net.neoforged.fml.ModList;
import net.neoforged.fml.loading.FMLPaths;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Instant;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/** The exporters Pack Forge knows, how they are run, and where their files go. */
public final class Exporters {
    private static final Gson GSON = new GsonBuilder().setPrettyPrinting().disableHtmlEscaping().create();
    private static final Gson COMPACT = new GsonBuilder().disableHtmlEscaping().create();
    private static final Map<String, Exporter> ALL = new LinkedHashMap<>();

    static {
        register(new FuelExporter());
        register(new FluidsExporter());
        register(new ItemsExporter());
        register(new BlocksExporter());
        register(new EmcExporter());
        register(new ModsExporter());
        register(new BiomesExporter());
        register(new EntitiesExporter());
        register(new RecipesExporter());
        register(new LootExporter());
        register(new LootModifiersExporter());
        register(new AdvancementsExporter());
        register(new TagsExporter());
        register(new ConfigExporter());
        register(new GeneratorsExporter());
        register(new WorldgenExporter());
        register(new EnchantsExporter());
        register(new TradesExporter());
        register(new RegistriesExporter());
        // later: registries, config effects, item images, remote APIs...
    }

    private Exporters() {}

    public static void register(Exporter e) { ALL.put(e.id(), e); }

    /** Kept so the JEI plugin can announce itself; the client tick does the work. */
    public static void autoRun() { }

    public static List<String> ids() {
        return ALL.values().stream().filter(Exporter::present).map(Exporter::id).toList();
    }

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

    /** The exporters the settings ask for: "all", or a comma list; only those {@link #ids} has. */
    public static List<String> wanted() {
        String auto = dev.packforge.Config.get("auto", "").trim();
        if (auto.isBlank()) return List.of();
        List<String> here = ids();
        return auto.equalsIgnoreCase("all") ? here.stream().filter(id -> ALL.get(id).auto()).toList()
            : java.util.Arrays.stream(auto.split(",")).map(String::trim).filter(here::contains).toList();
    }

    public static boolean has(String id) { return ALL.containsKey(id); }

    public static boolean ready(String id) { Exporter e = ALL.get(id); return e != null && e.ready(); }

    /** Runs every exporter now (the /packforge all command). Returns one line per exporter. */
    public static String runAll() {
        StringBuilder sb = new StringBuilder();
        for (String id : ids()) sb.append(id).append(": ").append(run(id)).append("; ");
        return sb.toString();
    }

    /** Writes {@code <out>/<id>.json} for data a watcher collected over time (not an exporter). */
    public static String write(String id, JsonElement data) {
        try {
            JsonObject doc = new JsonObject();
            doc.addProperty("schema", 1);
            doc.addProperty("exporter", id);
            doc.addProperty("written", Instant.now().toString());
            doc.addProperty("minecraft", net.minecraft.SharedConstants.getCurrentVersion().getName());
            doc.add("data", data);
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

    /** Marks the capture finished for tools: {@code <out>/done.json} with what was written and what failed. */
    public static void writeDone(String side, java.util.Collection<String> done, java.util.Collection<String> failed) {
        try {
            JsonObject o = new JsonObject();
            o.addProperty("written", Instant.now().toString());
            o.addProperty("side", side);
            o.addProperty("minecraft", net.minecraft.SharedConstants.getCurrentVersion().getName());
            o.addProperty("mods", ModList.get().size());
            com.google.gson.JsonArray d = new com.google.gson.JsonArray(), f = new com.google.gson.JsonArray();
            done.forEach(d::add);
            failed.forEach(f::add);
            o.add("exporters", d);
            o.add("failed", f);
            Files.createDirectories(outDir());
            Files.writeString(outDir().resolve("done.json"), GSON.toJson(o), StandardCharsets.UTF_8);
        } catch (Throwable t) { PackForge.LOG.error("[PACKFORGE] could not write done.json", t); }
    }
}
