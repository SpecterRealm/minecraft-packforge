package dev.packforge.creator;

import dev.packforge.PackForge;
import net.minecraft.client.gui.screens.worldselection.CreateWorldScreen;
import net.minecraft.client.gui.screens.worldselection.WorldCreationUiState;
import net.minecraft.core.registries.Registries;
import net.minecraft.resources.ResourceKey;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.world.level.levelgen.presets.WorldPreset;
import net.neoforged.neoforge.client.event.ScreenEvent;
import net.neoforged.neoforge.common.NeoForge;

/**
 * Offers the creator world type on the Create World screen. A pack may replace the list of world types with its own,
 * and its data loads above every mod's, so the mod's tag alone is not enough.
 */
public final class CreateWorldList {
    private static final ResourceKey<WorldPreset> PRESET =
        ResourceKey.create(Registries.WORLD_PRESET, ResourceLocation.fromNamespaceAndPath(PackForge.ID, "creator"));

    private CreateWorldList() {}

    public static void init() {
        NeoForge.EVENT_BUS.addListener(ScreenEvent.Init.Post.class, e -> {
            if (!(e.getScreen() instanceof CreateWorldScreen screen)) return;
            offer(screen.getUiState());
            // the screen rebuilds the list whenever its data packs change
            screen.getUiState().addListener(CreateWorldList::offer);
        });
    }

    private static void offer(WorldCreationUiState state) {
        state.getSettings().worldgenLoadContext().registryOrThrow(Registries.WORLD_PRESET).getHolder(PRESET).ifPresent(preset -> {
            var list = state.getNormalPresetList();
            if (list.stream().anyMatch(entry -> entry.preset() != null && entry.preset().is(PRESET))) return;
            list.add(new WorldCreationUiState.WorldTypeEntry(preset));
            PackForge.LOG.info("[PACKFORGE] added the creator world type to the Create World list");
        });
    }
}
