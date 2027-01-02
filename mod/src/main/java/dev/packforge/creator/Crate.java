package dev.packforge.creator;

import dev.packforge.PackForge;
import net.minecraft.core.BlockPos;
import net.minecraft.core.HolderLookup;
import net.minecraft.core.NonNullList;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.core.registries.Registries;
import net.minecraft.nbt.CompoundTag;
import net.minecraft.nbt.ListTag;
import net.minecraft.nbt.Tag;
import net.minecraft.network.chat.Component;
import net.minecraft.world.Container;
import net.minecraft.world.ContainerHelper;
import net.minecraft.world.Containers;
import net.minecraft.world.InteractionResult;
import net.minecraft.world.SimpleMenuProvider;
import net.minecraft.world.entity.player.Player;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.inventory.MenuType;
import net.minecraft.world.item.CreativeModeTab;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.EntityBlock;
import net.minecraft.world.level.block.SoundType;
import net.minecraft.world.level.block.entity.BlockEntity;
import net.minecraft.world.level.block.entity.BlockEntityType;
import net.minecraft.world.level.block.state.BlockBehaviour;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.saveddata.SavedData;
import net.minecraft.world.phys.BlockHitResult;
import net.neoforged.bus.api.IEventBus;
import net.neoforged.neoforge.capabilities.Capabilities;
import net.neoforged.neoforge.capabilities.RegisterCapabilitiesEvent;
import net.neoforged.neoforge.common.extensions.IMenuTypeExtension;
import net.neoforged.neoforge.items.wrapper.InvWrapper;
import net.neoforged.neoforge.registries.DeferredBlock;
import net.neoforged.neoforge.registries.DeferredHolder;
import net.neoforged.neoforge.registries.DeferredRegister;

import java.nio.file.Files;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/**
 * A big store for test materials that needs no other mod. Each player has one of their own, opened by a key; the
 * Creator Kit Crate block is one that stands in the world, where hoppers and pipes reach every slot.
 */
public final class Crate {
    static final int SLOTS = 540;
    static final int COLUMNS = 13, SHOWN = COLUMNS * 9;

    private static final DeferredRegister.Blocks BLOCKS = DeferredRegister.createBlocks(PackForge.ID);
    private static final DeferredRegister.Items ITEMS = DeferredRegister.createItems(PackForge.ID);
    private static final DeferredRegister<BlockEntityType<?>> TYPES =
        DeferredRegister.create(Registries.BLOCK_ENTITY_TYPE, PackForge.ID);
    private static final DeferredRegister<CreativeModeTab> TABS =
        DeferredRegister.create(Registries.CREATIVE_MODE_TAB, PackForge.ID);

    private static final DeferredRegister<MenuType<?>> MENUS =
        DeferredRegister.create(Registries.MENU, PackForge.ID);
    public static final DeferredHolder<MenuType<?>, MenuType<CrateMenu>> MENU = MENUS.register("kit_crate",
        () -> IMenuTypeExtension.create(CrateMenu::new));

    static final DeferredBlock<Box> BLOCK = BLOCKS.register("kit_crate",
        () -> new Box(BlockBehaviour.Properties.of().strength(1.0f).sound(SoundType.WOOD)));
    private static final DeferredHolder<BlockEntityType<?>, BlockEntityType<Contents>> TYPE = TYPES.register("kit_crate",
        () -> BlockEntityType.Builder.of(Contents::new, BLOCK.get()).build(null));

    static {
        ITEMS.registerSimpleBlockItem(BLOCK);
        TABS.register("creator", () -> CreativeModeTab.builder()
            .title(Component.translatable("itemGroup.packforge"))
            .icon(() -> new ItemStack(BLOCK.get()))
            .displayItems((parameters, output) -> output.accept(BLOCK.get()))
            .build());
    }

    private Crate() {}

    public static void register(IEventBus modBus) {
        BLOCKS.register(modBus);
        ITEMS.register(modBus);
        TYPES.register(modBus);
        TABS.register(modBus);
        MENUS.register(modBus);
        modBus.addListener(CratePackets::register);
        modBus.addListener(RegisterCapabilitiesEvent.class, e -> e.registerBlockEntity(
            Capabilities.ItemHandler.BLOCK, TYPE.get(), (crate, side) -> new InvWrapper(crate)));
    }

    private static Contents unplaced() { return new Contents(BlockPos.ZERO, BLOCK.get().defaultBlockState()); }

    /** The players' own stores, saved with the world. */
    private static final class Stashes extends SavedData {
        private final Map<String, Contents> of = new HashMap<>();

        static Stashes load(CompoundTag tag, HolderLookup.Provider registries) {
            Stashes out = new Stashes();
            for (String player : tag.getAllKeys()) {
                Contents contents = unplaced();
                contents.loadWithComponents(tag.getCompound(player), registries);
                out.of.put(player, contents);
            }
            return out;
        }

        @Override
        public CompoundTag save(CompoundTag tag, HolderLookup.Provider registries) {
            of.forEach((player, contents) -> tag.put(player, contents.saveWithoutMetadata(registries)));
            return tag;
        }

        // a store has no way to say it changed, so every world save writes them
        @Override public boolean isDirty() { return !of.isEmpty(); }
    }

    static Contents stash(ServerPlayer player) {
        return player.server.overworld().getDataStorage()
            .computeIfAbsent(new SavedData.Factory<>(Stashes::new, Stashes::load), "packforge_stash")
            .of.computeIfAbsent(player.getStringUUID(), id -> unplaced());
    }

    static final class Box extends Block implements EntityBlock {
        Box(Properties properties) { super(properties); }

        @Override
        public BlockEntity newBlockEntity(BlockPos pos, BlockState state) { return new Contents(pos, state); }

        @Override
        protected InteractionResult useWithoutItem(BlockState state, Level level, BlockPos pos, Player player,
                                                   BlockHitResult hit) {
            if (!level.isClientSide && level.getBlockEntity(pos) instanceof Contents crate) crate.open(player);
            return InteractionResult.sidedSuccess(level.isClientSide);
        }

        @Override
        protected void onRemove(BlockState state, Level level, BlockPos pos, BlockState next, boolean moved) {
            Containers.dropContentsOnDestroy(state, next, level, pos);
            super.onRemove(state, level, pos, next, moved);
        }
    }

    static final class Contents extends BlockEntity implements Container {
        private final NonNullList<ItemStack> items = NonNullList.withSize(SLOTS, ItemStack.EMPTY);

        Contents(BlockPos pos, BlockState state) { super(TYPE.get(), pos, state); }

        /** Closes the gaps between stacks. */
        void moveUp() {
            var full = items.stream().filter(s -> !s.isEmpty()).toList();
            for (int i = 0; i < SLOTS; i++) items.set(i, i < full.size() ? full.get(i) : ItemStack.EMPTY);
            setChanged();
        }

        void open(Player player) {
            if (!(player instanceof ServerPlayer viewer)) return;
            moveUp();
            List<CrateMenu.Entry> entries = new ArrayList<>();
            Kits.names().stream().filter(n -> Files.isRegularFile(Kits.custom().resolve(n + ".json")))
                .forEach(n -> entries.add(new CrateMenu.Entry("kit:" + n, "Kits", Component.literal(n),
                    Progress.State.NONE, List.of())));
            var book = Quests.load(Quests.folder(), viewer.registryAccess());
            Session.know(book);
            Progress progress = Progress.of(viewer).orElse(null);
            book.values().forEach(q -> entries.add(new CrateMenu.Entry(q.id(), q.chapter(), q.title(),
                progress == null ? Progress.State.NONE : progress.state(q.id()),
                q.asked().stream().map(s -> BuiltInRegistries.ITEM.getKey(s.getItem()).toString()).toList())));
            viewer.openMenu(new SimpleMenuProvider((id, inventory, p) -> new CrateMenu(id, inventory, this, entries),
                Component.literal(level == null ? "Storage" : "Creator Kit Crate")),
                buf -> CrateMenu.write(buf, entries));
        }

        // ContainerHelper saves a slot as one byte, too small for this many
        @Override
        protected void saveAdditional(CompoundTag tag, HolderLookup.Provider registries) {
            super.saveAdditional(tag, registries);
            ListTag list = new ListTag();
            for (int i = 0; i < SLOTS; i++) {
                if (items.get(i).isEmpty()) continue;
                CompoundTag entry = new CompoundTag();
                entry.putInt("slot", i);
                entry.put("item", items.get(i).save(registries));
                list.add(entry);
            }
            tag.put("stacks", list);
        }

        @Override
        protected void loadAdditional(CompoundTag tag, HolderLookup.Provider registries) {
            super.loadAdditional(tag, registries);
            items.clear();
            for (Tag each : tag.getList("stacks", Tag.TAG_COMPOUND)) {
                CompoundTag entry = (CompoundTag) each;
                int slot = entry.getInt("slot");
                if (slot >= 0 && slot < SLOTS) {
                    items.set(slot, ItemStack.parseOptional(registries, entry.getCompound("item")));
                }
            }
        }

        @Override public int getContainerSize() { return SLOTS; }
        @Override public boolean isEmpty() { return items.stream().allMatch(ItemStack::isEmpty); }
        @Override public ItemStack getItem(int slot) { return items.get(slot); }

        @Override
        public ItemStack removeItem(int slot, int amount) {
            ItemStack out = ContainerHelper.removeItem(items, slot, amount);
            if (!out.isEmpty()) setChanged();
            return out;
        }

        @Override public ItemStack removeItemNoUpdate(int slot) { return ContainerHelper.takeItem(items, slot); }

        @Override
        public void setItem(int slot, ItemStack stack) {
            items.set(slot, stack);
            setChanged();
        }

        // a player's own store stands in no world
        @Override
        public boolean stillValid(Player player) { return level == null || Container.stillValidBlockEntity(this, player); }
        @Override public void clearContent() { items.clear(); }
    }
}
