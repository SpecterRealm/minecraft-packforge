package dev.packforge.export;

import net.minecraft.server.MinecraftServer;
import net.neoforged.neoforge.server.ServerLifecycleHooks;

/** The running server (integrated or dedicated), once one has started (loot tables and advancements live there). */
final class Server {
    private Server() {}

    static MinecraftServer get() { return ServerLifecycleHooks.getCurrentServer(); }
}
