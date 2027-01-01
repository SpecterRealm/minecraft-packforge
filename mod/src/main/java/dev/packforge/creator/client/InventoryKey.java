package dev.packforge.creator.client;

import dev.packforge.creator.CratePackets;
import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.screens.inventory.InventoryScreen;
import net.neoforged.neoforge.client.event.ScreenEvent;
import net.neoforged.neoforge.common.NeoForge;
import net.neoforged.neoforge.network.PacketDistributor;

/**
 * With cheats on, the game's inventory key opens the tool in place of the inventory, so it needs no key of its own.
 * Without cheats, or on a server without the mod, the game's inventory opens as usual.
 */
public final class InventoryKey {
    private static boolean vanilla;

    private InventoryKey() {}

    public static void register() {
        NeoForge.EVENT_BUS.addListener(ScreenEvent.Opening.class, e -> {
            // only the game's own inventory, which a creative player passes through on the way to the item tabs
            if (e.getNewScreen() == null || e.getNewScreen().getClass() != InventoryScreen.class) return;
            if (vanilla) {
                vanilla = false;
                return;
            }
            var player = Minecraft.getInstance().player;
            var connection = Minecraft.getInstance().getConnection();
            if (player == null || !player.hasPermissions(2) || connection == null
                    || !connection.hasChannel(CratePackets.Open.TYPE)) return;
            e.setCanceled(true);
            PacketDistributor.sendToServer(new CratePackets.Open());
        });
    }

    /** Opens the inventory the key would open without this mod. */
    static void openVanilla() {
        var minecraft = Minecraft.getInstance();
        minecraft.player.closeContainer();
        vanilla = true;
        minecraft.setScreen(new InventoryScreen(minecraft.player));
    }
}
