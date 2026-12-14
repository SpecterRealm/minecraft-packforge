package dev.packforge.export;

import net.neoforged.fml.loading.FMLPaths;

import java.io.File;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.time.LocalDateTime;
import java.time.format.DateTimeFormatter;
import java.util.stream.Stream;

/** Copies quests, kubejs, defaultconfigs, config or datapacks into {@code <out>/snapshots}. Works on both sides. */
public final class Snapshots {
    private Snapshots() {}

    public static final String[] AUTO = {"quests", "kubejs", "defaultconfigs", "datapacks"};

    /** timestamped=false writes to snapshots/auto-&lt;what&gt;, replacing the last automatic one. */
    public static String copy(String what, boolean timestamped) {
        Path root = FMLPaths.GAMEDIR.get();
        Path src = switch (what) {
            case "quests" -> root.resolve("config").resolve("ftbquests");
            case "config" -> root.resolve("config");
            case "kubejs" -> root.resolve("kubejs");
            case "defaultconfigs" -> root.resolve("defaultconfigs");
            case "datapacks" -> root.resolve("datapacks");
            default -> null;
        };
        if (src == null) return "snapshot what? quests, config, kubejs, defaultconfigs or datapacks";
        if (!Files.isDirectory(src)) return src + " does not exist";
        String name = timestamped ? LocalDateTime.now().format(DateTimeFormatter.ofPattern("yyyyMMdd-HHmmss")) + "-" + what : "auto-" + what;
        Path dest = Exporters.outDir().resolve("snapshots").resolve(name);
        try {
            if (!timestamped && Files.isDirectory(dest)) {
                try (Stream<Path> old = Files.walk(dest)) {
                    for (Path p : (Iterable<Path>) old.sorted(java.util.Comparator.reverseOrder())::iterator) Files.delete(p);
                }
            }
            try (Stream<Path> walk = Files.walk(src)) {
                long[] n = {0};
                for (Path p : (Iterable<Path>) walk::iterator) {
                    String s = p.toString();
                    if (s.contains(File.separator + "lab_export" + File.separator) || s.contains(File.separator + "packforge" + File.separator)) continue;
                    Path t = dest.resolve(src.relativize(p).toString());
                    if (Files.isDirectory(p)) Files.createDirectories(t);
                    else { Files.createDirectories(t.getParent()); Files.copy(p, t, StandardCopyOption.REPLACE_EXISTING); n[0]++; }
                }
                return "copied " + n[0] + " files to " + dest;
            }
        } catch (Throwable t) { return "snapshot failed: " + t; }
    }

    /** The automatic end-of-capture snapshots (setting snapshots=true). Returns a line per folder. */
    public static java.util.List<String> auto() {
        java.util.List<String> out = new java.util.ArrayList<>();
        if (!dev.packforge.Config.get("snapshots", "true").equalsIgnoreCase("true")) return out;
        for (String w : AUTO) out.add(w + ": " + copy(w, false));
        return out;
    }
}
