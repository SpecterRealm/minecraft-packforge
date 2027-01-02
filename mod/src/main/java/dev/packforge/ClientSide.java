package dev.packforge;

import com.mojang.brigadier.Command;
import com.mojang.brigadier.arguments.StringArgumentType;
import dev.packforge.export.Exporters;
import dev.packforge.export.KeybindingsExporter;
import dev.packforge.export.TooltipsExporter;
import net.minecraft.commands.Commands;
import net.minecraft.network.chat.Component;
import net.neoforged.fml.ModList;
import net.neoforged.neoforge.client.event.RegisterClientCommandsEvent;
import net.neoforged.neoforge.common.NeoForge;

/** Everything that needs the game client: its exporters (key bindings, tooltips, JEI), the auto-run tick and the commands. */
final class ClientSide {
    private ClientSide() {}

    /** Inventory Profiles would sort the crate's scrolling rows and put its buttons over the quest panel. */
    private static void keepSortButtonsOff() {
        if (!net.neoforged.fml.ModList.get().isLoaded("inventoryprofilesnext")) return;
        var file = net.neoforged.fml.loading.FMLPaths.CONFIGDIR.get()
            .resolve("inventoryprofilesnext/integrationHints/packforge.json");
        try {
            java.nio.file.Files.createDirectories(file.getParent());
            java.nio.file.Files.writeString(file, """
                {
                  "dev.packforge.creator.client.CrateScreen": { "ignore": true },
                  "dev.packforge.creator.CrateMenu": { "ignore": true }
                }
                """);
        } catch (java.io.IOException e) {
            PackForge.LOG.warn("[PACKFORGE] could not write {}", file, e);
        }
    }

    static void init(net.neoforged.bus.api.IEventBus modBus) {
        keepSortButtonsOff();
        modBus.addListener(net.neoforged.neoforge.client.event.RegisterMenuScreensEvent.class, e -> e.register(
            dev.packforge.creator.Crate.MENU.get(), dev.packforge.creator.client.CrateScreen::new));
        dev.packforge.creator.CreateWorldList.init();
        dev.packforge.creator.client.InventoryKey.register();
        dev.packforge.creator.client.WorkshopScreen.register();
        dev.packforge.creator.client.Drive.register();
        Exporters.register(new KeybindingsExporter());
        Exporters.register(new TooltipsExporter());
        if (ModList.get().isLoaded("jei")) Exporters.register(new dev.packforge.jei.JeiExporter());
        NeoForge.EVENT_BUS.addListener(net.neoforged.neoforge.client.event.ClientTickEvent.Post.class, e -> ClientAuto.tick());
        NeoForge.EVENT_BUS.addListener(net.neoforged.neoforge.client.event.ClientChatReceivedEvent.System.class, e -> { if (!e.isOverlay()) LoginWatcher.onChat(e.getMessage()); });
        NeoForge.EVENT_BUS.addListener(net.neoforged.neoforge.client.event.ClientChatReceivedEvent.Player.class, e -> LoginWatcher.onChat(e.getMessage()));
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
