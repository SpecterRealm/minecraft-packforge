package dev.packforge.creator.client;

import dev.packforge.PackForge;
import net.minecraft.client.gui.GuiGraphics;
import net.minecraft.client.gui.components.Button;
import net.minecraft.client.gui.screens.Screen;
import net.minecraft.client.gui.screens.TitleScreen;
import net.minecraft.client.gui.screens.options.OptionsScreen;
import net.minecraft.client.gui.screens.worldselection.SelectWorldScreen;
import net.minecraft.core.registries.Registries;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.ResourceKey;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.world.Difficulty;
import net.minecraft.world.level.GameRules;
import net.minecraft.world.level.GameType;
import net.minecraft.world.level.LevelSettings;
import net.minecraft.world.level.WorldDataConfiguration;
import net.minecraft.world.level.levelgen.WorldOptions;
import net.minecraft.world.level.levelgen.presets.WorldPreset;
import net.neoforged.fml.loading.FMLPaths;
import net.neoforged.neoforge.client.event.ScreenEvent;
import net.neoforged.neoforge.client.gui.ModListScreen;
import net.neoforged.neoforge.common.NeoForge;

import java.nio.file.Files;

/**
 * The start screen of the workshop instance, in place of the title screen, so that it cannot be taken for a pack's.
 * One button opens the workshop world, and makes it the first time: the creator world type, with cheats on. Only an
 * instance that has the marker file {@code config/packforge/workshop} gets this screen.
 */
public final class WorkshopScreen extends Screen {
    private static final ResourceLocation LOGO =
        ResourceLocation.fromNamespaceAndPath(PackForge.ID, "textures/gui/lockup.png");
    private static final ResourceKey<WorldPreset> PRESET =
        ResourceKey.create(Registries.WORLD_PRESET, ResourceLocation.fromNamespaceAndPath(PackForge.ID, "creator"));
    private static final String FOLDER = "packforge-workshop", NAME = "Pack Forge Workshop";
    private static final int GOLD = 0xECC650, LOGO_WIDTH = 240, LOGO_HEIGHT = 60;

    private WorkshopScreen() {
        super(Component.literal(NAME));
    }

    public static void register() {
        if (!Files.exists(FMLPaths.CONFIGDIR.get().resolve("packforge/workshop"))) return;
        NeoForge.EVENT_BUS.addListener(ScreenEvent.Opening.class, e -> {
            if (e.getNewScreen() instanceof TitleScreen) e.setNewScreen(new WorkshopScreen());
        });
    }

    @Override
    protected void init() {
        int x = width / 2 - 100, y = height / 2 - 10;
        Button enter = addRenderableWidget(Button.builder(Component.literal("Enter the workshop"), b -> enter())
            .bounds(x, y, 200, 20).build());
        addRenderableWidget(Button.builder(Component.literal("Other worlds"),
            b -> minecraft.setScreen(new SelectWorldScreen(this))).bounds(x, y + 28, 99, 20).build());
        addRenderableWidget(Button.builder(Component.literal("Mods"),
            b -> minecraft.setScreen(new ModListScreen(this))).bounds(x + 101, y + 28, 99, 20).build());
        addRenderableWidget(Button.builder(Component.literal("Options"),
            b -> minecraft.setScreen(new OptionsScreen(this, minecraft.options))).bounds(x, y + 52, 99, 20).build());
        addRenderableWidget(Button.builder(Component.literal("Quit"), b -> minecraft.stop())
            .bounds(x + 101, y + 52, 99, 20).build());
        setInitialFocus(enter);
    }

    private void enter() {
        if (minecraft.getLevelSource().levelExists(FOLDER)) {
            minecraft.createWorldOpenFlows().openWorld(FOLDER, () -> minecraft.setScreen(this));
            return;
        }
        minecraft.createWorldOpenFlows().createFreshLevel(FOLDER,
            new LevelSettings(NAME, GameType.SURVIVAL, false, Difficulty.PEACEFUL, true, new GameRules(),
                WorldDataConfiguration.DEFAULT),
            new WorldOptions(0, false, false),
            registries -> registries.registryOrThrow(Registries.WORLD_PRESET).getHolderOrThrow(PRESET).value()
                .createWorldDimensions(),
            this);
    }

    @Override
    public void renderBackground(GuiGraphics graphics, int mouseX, int mouseY, float partial) {
        graphics.fill(0, 0, width, height, 0xFF161618);
        graphics.fill(0, 0, width, 3, 0xFF000000 | GOLD);
        graphics.fill(0, height - 3, width, height, 0xFF000000 | GOLD);
    }

    @Override
    public void render(GuiGraphics graphics, int mouseX, int mouseY, float partial) {
        super.render(graphics, mouseX, mouseY, partial);
        int top = height / 2 - 100;
        com.mojang.blaze3d.systems.RenderSystem.enableBlend();
        graphics.blit(LOGO, (width - LOGO_WIDTH) / 2, top, LOGO_WIDTH, LOGO_HEIGHT, 0, 0, 1280, 320, 1280, 320);
        graphics.drawCenteredString(font, "W O R K S H O P", width / 2, top + LOGO_HEIGHT + 6, GOLD);
        graphics.drawCenteredString(font, "For building and testing packs, not for playing one", width / 2, height - 20,
            0x808080);
    }

    @Override
    public boolean shouldCloseOnEsc() { return false; }
}
