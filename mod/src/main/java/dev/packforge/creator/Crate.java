package dev.packforge.creator;

import dev.packforge.PackForge;
import net.minecraft.core.BlockPos;
import net.minecraft.core.HolderLookup;
import net.minecraft.core.NonNullList;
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
import net.minecraft.world.inventory.ChestMenu;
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
import net.minecraft.world.phys.BlockHitResult;
import net.neoforged.bus.api.IEventBus;
import net.neoforged.neoforge.capabilities.Capabilities;
import net.neoforged.neoforge.capabilities.RegisterCapabilitiesEvent;
import net.neoforged.neoforge.items.wrapper.InvWrapper;
import net.neoforged.neoforge.registries.DeferredBlock;
import net.neoforged.neoforge.registries.DeferredHolder;
import net.neoforged.neoforge.registries.DeferredRegister;

/**
 * The Creator Kit Crate: a big store for test materials that needs no other mod. It opens as a double chest showing the
 * first stacks; each time it is opened the ones behind move up into the gaps. Hoppers and pipes reach every slot.
 */
public final class Crate {
    static final int SLOTS = 540;
    static final int SHOWN = 54;

    private static final DeferredRegister.Blocks BLOCKS = DeferredRegister.createBlocks(PackForge.ID);
    private static final DeferredRegister.Items ITEMS = DeferredRegister.createItems(PackForge.ID);
    private static final DeferredRegister<BlockEntityType<?>> TYPES =
        DeferredRegister.create(Registries.BLOCK_ENTITY_TYPE, PackForge.ID);
    private static final DeferredRegister<CreativeModeTab> TABS =
        DeferredRegister.create(Registries.CREATIVE_MODE_TAB, PackForge.ID);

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
        modBus.addListener(RegisterCapabilitiesEvent.class, e -> e.registerBlockEntity(
            Capabilities.ItemHandler.BLOCK, TYPE.get(), (crate, side) -> new InvWrapper(crate)));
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

        /** How many stacks are behind the ones the screen shows. */
        int waiting() {
            return (int) items.subList(SHOWN, SLOTS).stream().filter(s -> !s.isEmpty()).count();
        }

        /** Closes the gaps, so that stacks from behind come into view. */
        void moveUp() {
            var full = items.stream().filter(s -> !s.isEmpty()).toList();
            for (int i = 0; i < SLOTS; i++) items.set(i, i < full.size() ? full.get(i) : ItemStack.EMPTY);
            setChanged();
        }

        void open(Player player) {
            moveUp();
            int behind = waiting();
            Component title = Component.literal(behind == 0 ? "Creator Kit Crate"
                : "Kit Crate: " + behind + " more, reopen");
            player.openMenu(new SimpleMenuProvider((id, inventory, p) ->
                new ChestMenu(MenuType.GENERIC_9x6, id, inventory, new Window(this), 6), title));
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

        @Override public boolean stillValid(Player player) { return Container.stillValidBlockEntity(this, player); }
        @Override public void clearContent() { items.clear(); }
    }

    /** The first stacks of a crate, as a container of a double chest's size. */
    private record Window(Contents crate) implements Container {
        @Override public int getContainerSize() { return SHOWN; }
        @Override public boolean isEmpty() { return crate.isEmpty(); }
        @Override public ItemStack getItem(int slot) { return crate.getItem(slot); }
        @Override public ItemStack removeItem(int slot, int amount) { return crate.removeItem(slot, amount); }
        @Override public ItemStack removeItemNoUpdate(int slot) { return crate.removeItemNoUpdate(slot); }
        @Override public void setItem(int slot, ItemStack stack) { crate.setItem(slot, stack); }
        @Override public void setChanged() { crate.setChanged(); }
        @Override public boolean stillValid(Player player) { return crate.stillValid(player); }
        @Override public void clearContent() { crate.clearContent(); }
    }
}
