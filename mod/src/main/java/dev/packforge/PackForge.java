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
        NeoForge.EVENT_BUS.addListener(RegisterClientCommandsEvent.class, e -> {
            java.util.function.Function<java.util.function.Supplier<String>, Command<net.minecraft.commands.CommandSourceStack>> run = f -> c -> {
                String msg = f.get();
                c.getSource().sendSuccess(() -> Component.literal("§6[Pack Forge]§r " + msg), false);
                return Command.SINGLE_SUCCESS;
            };
            e.getDispatcher().register(Commands.literal("packforge")
                .then(Commands.literal("list").executes(run.apply(() -> "exporters: " + String.join(", ", Exporters.ids())
                    + ". Also: all, probe, note <text>, snapshot <quests|config|kubejs|defaultconfigs|datapacks>")))
                .then(Commands.literal("dump").then(Commands.argument("exporter", StringArgumentType.word())
                    .suggests((ctx, b) -> { Exporters.ids().forEach(b::suggest); return b.buildFuture(); })
                    .executes(c -> run.apply(() -> Exporters.run(StringArgumentType.getString(c, "exporter"))).run(c))))
                .then(Commands.literal("all").executes(run.apply(Exporters::runAll)))
                .then(Commands.literal("probe").executes(run.apply(Recorder::probe)))
                .then(Commands.literal("note").then(Commands.argument("text", StringArgumentType.greedyString())
                    .executes(c -> run.apply(() -> Recorder.note(StringArgumentType.getString(c, "text"))).run(c))))
                .then(Commands.literal("snapshot").then(Commands.argument("what", StringArgumentType.word())
                    .suggests((ctx, b) -> { for (String w : new String[]{"quests", "config", "kubejs", "defaultconfigs", "datapacks"}) b.suggest(w); return b.buildFuture(); })
                    .executes(c -> run.apply(() -> Recorder.snapshot(StringArgumentType.getString(c, "what"))).run(c)))));
        });
    }
}
