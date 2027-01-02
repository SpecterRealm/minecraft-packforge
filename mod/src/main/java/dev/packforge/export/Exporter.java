package dev.packforge.export;

import com.google.gson.JsonElement;

/** One thing Pack Forge can read out of the running game. Add a class, list it in {@link Exporters}. */
public interface Exporter {
    /** Short name used in commands and {@code -Dpackforge.auto}; also the output file name ({@code <id>.json}). */
    String id();

    /** Whether "auto=all" runs this one. Slow or risky exporters return false and run only when asked (or enabled in the settings). */
    default boolean auto() { return true; }

    /** False where the mod this reads is not installed: the exporter is then left out, not waited for. */
    default boolean present() { return true; }

    /** True once the data this exporter reads exists (for example, JEI has finished loading). */
    boolean ready();

    /** Reads the game and returns the JSON to write. Runs on the client thread. */
    JsonElement export() throws Exception;
}
