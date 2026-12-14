package dev.packforge;

import net.minecraft.client.Minecraft;
import net.minecraft.network.chat.Component;

/** Messages to the player's own chat window (client only; nobody else sees them). */
public final class Chat {
    private Chat() {}

    public static void say(String text) {
        Minecraft mc = Minecraft.getInstance();
        mc.execute(() -> { if (mc.player != null) mc.player.displayClientMessage(Component.literal("§6[Pack Forge]§r " + text), false); });
    }

    /** The line above the hotbar. */
    public static void bar(String text) {
        Minecraft mc = Minecraft.getInstance();
        if (mc.player != null) mc.player.displayClientMessage(Component.literal(text), true);
    }
}
