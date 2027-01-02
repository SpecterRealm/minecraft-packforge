package dev.packforge.creator.client;

import dev.packforge.jei.PackForgeJeiPlugin;
import net.neoforged.fml.ModList;

/** Keeps JEI's search box in step with the crate's, and puts it back when the crate closes. */
final class JeiSearch {
    private String before;

    void set(String text) {
        if (!ModList.get().isLoaded("jei") || before == null && text.isEmpty()) return;
        String had = PackForgeJeiPlugin.search(text);
        if (before == null) before = had;
    }

    void restore() {
        if (before != null) PackForgeJeiPlugin.search(before);
        before = null;
    }
}
