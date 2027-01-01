package dev.packforge.creator;

import com.mojang.brigadier.arguments.StringArgumentType;
import com.mojang.brigadier.exceptions.CommandSyntaxException;
import dev.packforge.PackForge;
import net.minecraft.commands.CommandSourceStack;
import net.minecraft.commands.Commands;
import net.minecraft.commands.SharedSuggestionProvider;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.core.HolderLookup;
import net.minecraft.core.registries.Registries;
import net.minecraft.nbt.CompoundTag;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.ResourceKey;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.level.GameRules;
import net.minecraft.world.level.biome.Biome;
import net.minecraft.world.level.levelgen.Heightmap;
import net.minecraft.world.level.saveddata.SavedData;
import net.neoforged.neoforge.common.NeoForge;
import net.neoforged.neoforge.event.OnDatapackSyncEvent;
import net.neoforged.neoforge.event.RegisterCommandsEvent;
import net.neoforged.neoforge.event.server.ServerStartedEvent;
import net.neoforged.neoforge.event.entity.player.PlayerEvent;

import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;

/**
 * Tools for the person building a pack: the Pack Forge Workshop world type, and with cheats on, in any game mode,
 * {@code /testroom} and {@code /testkit <chapter or kit> [items]}.
 */
public final class Creator {
    private static final ResourceKey<Biome> BIOME =
        ResourceKey.create(Registries.BIOME, ResourceLocation.fromNamespaceAndPath(PackForge.ID, "creator"));
    private static final String MARK = "packforge_creator";

    private Creator() {}

    public static void init() {
        Session.init();
        NeoForge.EVENT_BUS.addListener(RegisterCommandsEvent.class, Creator::commands);
        NeoForge.EVENT_BUS.addListener(ServerStartedEvent.class, RecipeChanges::onStarted);
        NeoForge.EVENT_BUS.addListener(OnDatapackSyncEvent.class, RecipeChanges::onReload);
        NeoForge.EVENT_BUS.addListener(PlayerEvent.PlayerLoggedInEvent.class, e -> {
            if (e.getEntity() instanceof ServerPlayer player) firstJoin(player);
        });
    }

    /** Marks a world whose room is built, so that a later join does not build over the work in it. */
    private static final class Built extends SavedData {
        @Override
        public CompoundTag save(CompoundTag tag, HolderLookup.Provider registries) { return tag; }
    }

    private static void firstJoin(ServerPlayer player) {
        MinecraftServer server = player.server;
        ServerLevel level = server.overworld();
        if (!level.getBiome(BlockPos.ZERO).is(BIOME)) return;
        SavedData.Factory<Built> factory = new SavedData.Factory<>(Built::new, (tag, registries) -> new Built());
        if (level.getDataStorage().get(factory, MARK) != null) return;

        level.getChunk(BlockPos.ZERO);
        BlockPos floor = new BlockPos(0, level.getHeight(Heightmap.Types.WORLD_SURFACE, 0, 0) - 1, 0);
        Room.build(level, floor);
        level.setDefaultSpawnPos(floor.above(), 0);
        player.teleportTo(level, 0.5, floor.getY() + 1, 0.5, 0, 0);
        GameRules rules = level.getGameRules();
        rules.getRule(GameRules.RULE_DAYLIGHT).set(false, server);
        rules.getRule(GameRules.RULE_WEATHER_CYCLE).set(false, server);
        rules.getRule(GameRules.RULE_DOMOBSPAWNING).set(false, server);
        level.setDayTime(6000);

        Built built = new Built();
        built.setDirty();
        level.getDataStorage().set(MARK, built);
    }

    private static void commands(RegisterCommandsEvent event) {
        event.getDispatcher().register(Commands.literal("testroom").requires(source -> source.hasPermission(2))
            .executes(c -> {
                ServerPlayer player = c.getSource().getPlayerOrException();
                Room.build(player.serverLevel(), player.blockPosition().below());
                return say(c.getSource(), "room built around you");
            }));
        event.getDispatcher().register(Commands.literal("testkit").requires(source -> source.hasPermission(2))
            .executes(c -> say(c.getSource(), "kits: " + String.join(", ", Kits.names())))
            .then(Commands.argument("name", StringArgumentType.word())
                .suggests((c, builder) -> SharedSuggestionProvider.suggest(Kits.names(), builder))
                .executes(c -> kit(c.getSource(), StringArgumentType.getString(c, "name"), false))
                .then(Commands.literal("items")
                    .executes(c -> kit(c.getSource(), StringArgumentType.getString(c, "name"), true)))));
    }

    private static int kit(CommandSourceStack source, String name, boolean itemsOnly) throws CommandSyntaxException {
        ServerPlayer player = source.getPlayerOrException();
        if (!Kits.names().contains(name)) return say(source, "no kit or chapter called " + name);
        HolderLookup.Provider registries = player.registryAccess();
        List<ItemStack> items;
        try {
            Path custom = Kits.custom().resolve(name + ".json");
            if (Files.isRegularFile(custom)) {
                items = Kits.custom(custom);
            } else {
                items = Kits.chapter(Quests.load(Quests.folder(), registries), name);
                if (!itemsOnly) items = Materials.raw(items, player.server.getRecipeManager(), registries);
            }
        } catch (Exception e) {
            PackForge.LOG.warn("[PACKFORGE] kit {} failed", name, e);
            return say(source, "could not read " + name + ": " + e.getClass().getSimpleName() + " (see the log)");
        }
        Direction facing = player.getDirection();
        int crates = Kits.place(player.serverLevel(), player.blockPosition().relative(facing, 2),
            facing.getClockWise(), items);
        return say(source, crates == 0 ? "nothing to place, or no free blocks in front of you"
            : name + ": " + crates + " kit crate(s) in front of you");
    }

    private static int say(CommandSourceStack source, String message) {
        source.sendSuccess(() -> Component.literal("§6[Pack Forge]§r " + message), false);
        return 1;
    }
}
