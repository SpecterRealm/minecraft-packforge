package dev.packforge;

import com.mojang.brigadier.Command;
import com.mojang.brigadier.arguments.StringArgumentType;
import dev.packforge.export.Exporters;
import net.minecraft.commands.Commands;
import net.minecraft.network.chat.Component;
import net.neoforged.api.distmarker.Dist;
import net.neoforged.fml.common.Mod;
import net.neoforged.neoforge.client.event.RegisterClientCommandsEvent;
import net.neoforged.neoforge.common.NeoForge;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

/**
 * Pack Forge companion. Reads what the running game knows and writes it to files for the Pack Forge tool.
 * It changes nothing in the game unless a command or a system property asks it to.
 *
 * Use in game:  /packforge list | /packforge dump <exporter>
 * Unattended:   -Dpackforge.auto=jei,registries   (runs each exporter as soon as its data exists)
 *               -Dpackforge.exit=true             (quit the game once the auto exporters have finished)
 *               -Dpackforge.out=<folder>          (default: <game folder>/packforge)
 */
@Mod(value = PackForge.ID, dist = Dist.CLIENT)
public class PackForge {
    public static final String ID = "packforge";
    public static final Logger LOG = LoggerFactory.getLogger("PackForge");

    public PackForge() {
        NeoForge.EVENT_BUS.addListener(net.neoforged.neoforge.client.event.ClientTickEvent.Post.class, e -> Exporters.tick());
        NeoForge.EVENT_BUS.addListener(RegisterClientCommandsEvent.class, e -> e.getDispatcher().register(
            Commands.literal("packforge")
                .then(Commands.literal("list").executes(c -> {
                    c.getSource().sendSuccess(() -> Component.literal("Pack Forge exporters: " + String.join(", ", Exporters.ids())), false);
                    return Command.SINGLE_SUCCESS;
                }))
                .then(Commands.literal("dump").then(Commands.argument("exporter", StringArgumentType.word())
                    .suggests((ctx, b) -> { Exporters.ids().forEach(b::suggest); return b.buildFuture(); })
                    .executes(c -> {
                        String id = StringArgumentType.getString(c, "exporter");
                        String result = Exporters.run(id);
                        c.getSource().sendSuccess(() -> Component.literal("Pack Forge: " + result), false);
                        return Command.SINGLE_SUCCESS;
                    })))));
    }
}
