package dev.packforge.creator.client;

import dev.packforge.PackForge;
import dev.packforge.creator.CratePackets;
import net.minecraft.client.KeyMapping;
import net.minecraft.client.Minecraft;
import net.minecraft.client.Screenshot;
import net.neoforged.fml.loading.FMLPaths;
import net.neoforged.neoforge.client.event.ClientTickEvent;
import net.neoforged.neoforge.common.NeoForge;
import net.neoforged.neoforge.network.PacketDistributor;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayDeque;

/**
 * Works the game's screens from a file, so that they can be tested without taking over the mouse or the screen. Only a
 * game folder with {@code config/packforge/drive/} gets it. Lines of {@code in.txt} run one at a time and the file is
 * deleted; {@code done} appears after the last one. Places are in screenshot pixels.
 *
 * <pre>
 * enter              open the workshop world, from its start screen
 * open               open the tool
 * click x y [1]      left click, or right with 1
 * hover x y
 * scroll x y amount
 * type some words
 * key code           a GLFW key code
 * shot name          screenshots/name.png
 * wait ticks
 * command time set day  a command, as the player, without the slash
 * press key.use      a key binding by name, as in the controls screen's save file
 * close              close the screen
 * quit
 * </pre>
 */
public final class Drive {
    private static final int PAUSE = 5;
    private static final ArrayDeque<String> LINES = new ArrayDeque<>();
    private static Path folder;
    private static int wait;
    private static boolean running;

    private Drive() {}

    public static void register() {
        folder = FMLPaths.CONFIGDIR.get().resolve("packforge/drive");
        if (Files.isDirectory(folder)) NeoForge.EVENT_BUS.addListener(ClientTickEvent.Post.class, e -> tick());
    }

    private static void tick() {
        var minecraft = Minecraft.getInstance();
        // a test runs while someone works in another window
        minecraft.options.pauseOnLostFocus = false;
        if (wait > 0) {
            wait--;
            return;
        }
        try {
            if (LINES.isEmpty()) {
                if (running) {
                    Files.writeString(folder.resolve("done"), "");
                    running = false;
                }
                var in = folder.resolve("in.txt");
                if (!Files.exists(in)) return;
                Files.deleteIfExists(folder.resolve("done"));
                Files.readAllLines(in).stream().filter(l -> !l.isBlank()).forEach(LINES::add);
                Files.delete(in);
                running = true;
                return;
            }
            String line = LINES.poll();
            wait = PAUSE;
            run(minecraft, line.trim());
        } catch (IOException | RuntimeException e) {
            PackForge.LOG.warn("[PACKFORGE] drive failed", e);
        }
    }

    private static void run(Minecraft minecraft, String line) {
        String[] words = line.split(" ");
        var screen = minecraft.screen;
        double scale = minecraft.getWindow().getGuiScale();
        switch (words[0]) {
            case "enter" -> {
                if (screen instanceof WorkshopScreen start) start.enter();
            }
            case "open" -> PacketDistributor.sendToServer(new CratePackets.Open());
            case "click", "hover", "scroll" -> {
                double x = Double.parseDouble(words[1]), y = Double.parseDouble(words[2]);
                point(minecraft, x, y);
                if (screen == null) return;
                if (words[0].equals("click")) {
                    int button = words.length > 3 ? Integer.parseInt(words[3]) : 0;
                    screen.mouseClicked(x / scale, y / scale, button);
                    screen.mouseReleased(x / scale, y / scale, button);
                } else if (words[0].equals("scroll")) {
                    screen.mouseScrolled(x / scale, y / scale, 0, Double.parseDouble(words[3]));
                }
            }
            case "type" -> {
                if (screen != null) line.substring(5).chars().forEach(c -> screen.charTyped((char) c, 0));
            }
            case "key" -> {
                if (screen != null) screen.keyPressed(Integer.parseInt(words[1]), 0, 0);
            }
            case "shot" -> Screenshot.grab(minecraft.gameDirectory, words[1] + ".png", minecraft.getMainRenderTarget(),
                message -> {});
            case "command" -> {
                if (minecraft.player != null) minecraft.player.connection.sendCommand(line.substring(8));
            }
            case "press" -> {
                for (var mapping : minecraft.options.keyMappings) {
                    if (mapping.getName().equals(words[1])) KeyMapping.click(mapping.getKey());
                }
            }
            case "wait" -> wait = Integer.parseInt(words[1]);
            case "close" -> {
                if (minecraft.player != null) minecraft.player.closeContainer();
            }
            case "quit" -> minecraft.stop();
            default -> PackForge.LOG.warn("[PACKFORGE] drive does not know '{}'", line);
        }
    }

    /** Puts the game's own idea of the mouse somewhere, for what is drawn under it; the real pointer stays put. */
    private static void point(Minecraft minecraft, double x, double y) {
        var window = minecraft.getWindow();
        try {
            set(minecraft, "xpos", x * window.getScreenWidth() / window.getWidth());
            set(minecraft, "ypos", y * window.getScreenHeight() / window.getHeight());
        } catch (ReflectiveOperationException e) {
            PackForge.LOG.warn("[PACKFORGE] could not place the mouse", e);
        }
    }

    private static void set(Minecraft minecraft, String name, double value) throws ReflectiveOperationException {
        var field = minecraft.mouseHandler.getClass().getDeclaredField(name);
        field.setAccessible(true);
        field.setDouble(minecraft.mouseHandler, value);
    }
}
