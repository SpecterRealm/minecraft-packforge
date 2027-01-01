package dev.packforge.creator.client;

import com.mojang.blaze3d.platform.InputConstants;
import dev.packforge.creator.CratePackets;
import net.minecraft.client.KeyMapping;
import net.minecraft.client.Minecraft;
import net.neoforged.bus.api.IEventBus;
import net.neoforged.neoforge.client.event.ClientTickEvent;
import net.neoforged.neoforge.client.event.RegisterKeyMappingsEvent;
import net.neoforged.neoforge.common.NeoForge;
import net.neoforged.neoforge.network.PacketDistributor;

/** The key that opens the tool, changed under Options, Controls. */
public final class OpenKey {
    static final KeyMapping KEY =
        new KeyMapping("key.packforge.open", InputConstants.KEY_G, "key.categories.packforge");

    private OpenKey() {}

    public static void register(IEventBus modBus) {
        modBus.addListener(RegisterKeyMappingsEvent.class, e -> e.register(KEY));
        NeoForge.EVENT_BUS.addListener(ClientTickEvent.Post.class, e -> {
            while (KEY.consumeClick()) {
                var connection = Minecraft.getInstance().getConnection();
                if (connection != null && connection.hasChannel(CratePackets.Open.TYPE)) {
                    PacketDistributor.sendToServer(new CratePackets.Open());
                }
            }
        });
    }
}
