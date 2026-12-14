package dev.packforge.export;

import net.minecraft.client.Minecraft;
import net.minecraft.server.MinecraftServer;

/** The integrated server, when a single-player world is open (loot tables and advancements live there). */
final class Server {
    private Server() {}

    static MinecraftServer get() { return Minecraft.getInstance().getSingleplayerServer(); }
}
