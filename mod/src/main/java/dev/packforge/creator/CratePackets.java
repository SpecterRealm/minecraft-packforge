package dev.packforge.creator;

import net.minecraft.world.item.ItemStack;
import net.minecraft.network.RegistryFriendlyByteBuf;
import dev.packforge.PackForge;
import io.netty.buffer.ByteBuf;
import net.minecraft.network.codec.ByteBufCodecs;
import net.minecraft.network.codec.StreamCodec;
import net.minecraft.network.protocol.common.custom.CustomPacketPayload;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.server.level.ServerPlayer;
import net.neoforged.neoforge.network.event.RegisterPayloadHandlersEvent;

/** What the crate's screen asks the server to do. */
public final class CratePackets {
    public record Fill(int menu, String quest, int mode) implements CustomPacketPayload {
        public static final Type<Fill> TYPE =
            new Type<>(ResourceLocation.fromNamespaceAndPath(PackForge.ID, "crate_fill"));
        static final StreamCodec<ByteBuf, Fill> CODEC = StreamCodec.composite(
            ByteBufCodecs.VAR_INT, Fill::menu, ByteBufCodecs.STRING_UTF8, Fill::quest,
            ByteBufCodecs.VAR_INT, Fill::mode, Fill::new);

        @Override public Type<Fill> type() { return TYPE; }
    }

    public record LayOut(int menu, ResourceLocation recipe, boolean all) implements CustomPacketPayload {
        public static final Type<LayOut> TYPE =
            new Type<>(ResourceLocation.fromNamespaceAndPath(PackForge.ID, "crate_lay_out"));
        static final StreamCodec<ByteBuf, LayOut> CODEC = StreamCodec.composite(
            ByteBufCodecs.VAR_INT, LayOut::menu, ResourceLocation.STREAM_CODEC, LayOut::recipe,
            ByteBufCodecs.BOOL, LayOut::all, LayOut::new);

        @Override public Type<LayOut> type() { return TYPE; }
    }

    public record Search(int menu, String text) implements CustomPacketPayload {
        public static final Type<Search> TYPE =
            new Type<>(ResourceLocation.fromNamespaceAndPath(PackForge.ID, "crate_search"));
        static final StreamCodec<ByteBuf, Search> CODEC = StreamCodec.composite(
            ByteBufCodecs.VAR_INT, Search::menu, ByteBufCodecs.STRING_UTF8, Search::text, Search::new);

        @Override public Type<Search> type() { return TYPE; }
    }

    public record States(int menu, byte[] states) implements CustomPacketPayload {
        public static final Type<States> TYPE =
            new Type<>(ResourceLocation.fromNamespaceAndPath(PackForge.ID, "crate_states"));
        static final StreamCodec<ByteBuf, States> CODEC = StreamCodec.composite(
            ByteBufCodecs.VAR_INT, States::menu, ByteBufCodecs.BYTE_ARRAY, States::states, States::new);

        @Override public Type<States> type() { return TYPE; }
    }

    /** Opens the player's own store. */
    public record Open() implements CustomPacketPayload {
        public static final Type<Open> TYPE =
            new Type<>(ResourceLocation.fromNamespaceAndPath(PackForge.ID, "crate_open"));
        static final StreamCodec<ByteBuf, Open> CODEC = StreamCodec.unit(new Open());

        @Override public Type<Open> type() { return TYPE; }
    }

    /** Puts an item in a place of {@link Gear}, by its number; no item takes off what is there. */
    public record Equip(int menu, int place, String item) implements CustomPacketPayload {
        public static final Type<Equip> TYPE =
            new Type<>(ResourceLocation.fromNamespaceAndPath(PackForge.ID, "crate_equip"));
        static final StreamCodec<ByteBuf, Equip> CODEC = StreamCodec.composite(
            ByteBufCodecs.VAR_INT, Equip::menu, ByteBufCodecs.VAR_INT, Equip::place,
            ByteBufCodecs.STRING_UTF8, Equip::item, Equip::new);

        @Override public Type<Equip> type() { return TYPE; }
    }

    public record Enchant(int menu, int place, ResourceLocation enchantment, int level) implements CustomPacketPayload {
        public static final Type<Enchant> TYPE =
            new Type<>(ResourceLocation.fromNamespaceAndPath(PackForge.ID, "crate_enchant"));
        static final StreamCodec<ByteBuf, Enchant> CODEC = StreamCodec.composite(
            ByteBufCodecs.VAR_INT, Enchant::menu, ByteBufCodecs.VAR_INT, Enchant::place,
            ResourceLocation.STREAM_CODEC, Enchant::enchantment, ByteBufCodecs.VAR_INT, Enchant::level, Enchant::new);

        @Override public Type<Enchant> type() { return TYPE; }
    }

    /** Puts the flagged items' changes into the game's recipes, or takes them out. */
    public record Apply(boolean on) implements CustomPacketPayload {
        public static final Type<Apply> TYPE =
            new Type<>(ResourceLocation.fromNamespaceAndPath(PackForge.ID, "recipes_apply"));
        static final StreamCodec<ByteBuf, Apply> CODEC =
            StreamCodec.composite(ByteBufCodecs.BOOL, Apply::on, Apply::new);

        @Override public Type<Apply> type() { return TYPE; }
    }

    /** A click on an item in the list of every item. */
    public record Take(int menu, ItemStack item, int button, boolean whole, int hotbar) implements CustomPacketPayload {
        public static final Type<Take> TYPE =
            new Type<>(ResourceLocation.fromNamespaceAndPath(PackForge.ID, "crate_take"));
        static final StreamCodec<RegistryFriendlyByteBuf, Take> CODEC = StreamCodec.composite(
            ByteBufCodecs.VAR_INT, Take::menu, ItemStack.OPTIONAL_STREAM_CODEC, Take::item,
            ByteBufCodecs.VAR_INT, Take::button, ByteBufCodecs.BOOL, Take::whole,
            ByteBufCodecs.VAR_INT, Take::hotbar, Take::new);

        @Override public Type<Take> type() { return TYPE; }
    }

    private CratePackets() {}

    static void register(RegisterPayloadHandlersEvent event) {
        var registrar = event.registrar("1").optional();
        registrar.playToServer(Open.TYPE, Open.CODEC, (p, context) -> {
            if (context.player() instanceof ServerPlayer player && player.hasPermissions(2)) {
                Crate.stash(player).open(player);
            }
        });
        registrar.playToServer(Equip.TYPE, Equip.CODEC, (p, context) -> {
            if (context.player() instanceof ServerPlayer player && player.containerMenu instanceof CrateMenu menu
                    && player.hasPermissions(2) && menu.containerId == p.menu() && p.place() >= 0 && p.place() < Gear.Place.values().length) {
                menu.equip(player, Gear.Place.values()[p.place()], p.item());
            }
        });
        registrar.playToServer(Take.TYPE, Take.CODEC, (p, context) -> {
            if (context.player() instanceof ServerPlayer player && player.containerMenu instanceof CrateMenu menu
                    && (player.isCreative() || player.hasPermissions(2)) && menu.containerId == p.menu()) {
                menu.take(p.item(), p.button(), p.whole(), p.hotbar());
                menu.broadcastChanges();
            }
        });
        registrar.playToServer(Apply.TYPE, Apply.CODEC, (p, context) -> {
            if (context.player() instanceof ServerPlayer player && player.hasPermissions(2)) {
                RecipeChanges.apply(player.server, p.on());
            }
        });
        registrar.playToServer(Enchant.TYPE, Enchant.CODEC, (p, context) -> {
            if (context.player() instanceof ServerPlayer player && player.containerMenu instanceof CrateMenu menu
                    && player.hasPermissions(2) && menu.containerId == p.menu() && p.place() >= 0
                    && p.place() < Gear.Place.values().length) {
                menu.enchant(player, Gear.Place.values()[p.place()], p.enchantment(), p.level());
            }
        });
        registrar.playToServer(Fill.TYPE, Fill.CODEC, (p, context) -> {
            if (context.player() instanceof ServerPlayer player && player.containerMenu instanceof CrateMenu menu
                    && menu.containerId == p.menu() && p.mode() >= 0 && p.mode() < Kits.Mode.values().length) {
                menu.fill(player, p.quest(), Kits.Mode.values()[p.mode()]);
            }
        });
        registrar.playToServer(Search.TYPE, Search.CODEC, (p, context) -> {
            if (context.player().containerMenu instanceof CrateMenu menu && menu.containerId == p.menu()) {
                menu.search(p.text());
            }
        });
        registrar.playToClient(States.TYPE, States.CODEC, (p, context) -> {
            if (context.player().containerMenu instanceof CrateMenu menu && menu.containerId == p.menu()) {
                menu.states(p.states());
            }
        });
        registrar.playToServer(LayOut.TYPE, LayOut.CODEC, (p, context) -> {
            if (context.player() instanceof ServerPlayer player && player.containerMenu instanceof CrateMenu menu
                    && menu.containerId == p.menu()) {
                menu.layOut(player, p.recipe(), p.all());
            }
        });
    }
}
