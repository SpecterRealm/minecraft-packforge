package dev.packforge.creator;

import dev.packforge.PackForge;
import net.minecraft.network.RegistryFriendlyByteBuf;
import net.minecraft.network.chat.Component;
import net.minecraft.network.chat.ComponentSerialization;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.Container;
import net.minecraft.world.SimpleContainer;
import net.minecraft.world.entity.player.Inventory;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.inventory.AbstractContainerMenu;
import net.minecraft.world.inventory.ContainerData;
import net.minecraft.world.inventory.CraftingContainer;
import net.minecraft.world.inventory.ResultContainer;
import net.minecraft.world.inventory.ResultSlot;
import net.minecraft.world.inventory.SimpleContainerData;
import net.minecraft.world.inventory.Slot;
import net.minecraft.world.inventory.TransientCraftingContainer;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.crafting.CraftingRecipe;
import net.minecraft.world.item.crafting.Ingredient;
import net.minecraft.world.item.crafting.RecipeType;
import net.minecraft.world.item.crafting.ShapedRecipe;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;

/**
 * The crate's screen: six rows of the crate that scroll, a crafting grid that can draw on the whole crate, and filling
 * it for a quest.
 */
public class CrateMenu extends AbstractContainerMenu {
    public static final int GRID = Crate.SHOWN, RESULT = GRID + 9, PLAYER = RESULT + 1;
    public static final int CLEAR = 0, SCROLL = 1000;
    public static final int ROWS = Crate.SLOTS / 9 - 6;

    /** One line of the quest list. A hand-written kit has an id that starts with {@code kit:}. */
    public record Entry(String id, String chapter, Component title) {}

    public final List<Entry> entries;
    private final Crate.Contents crate; // null on the client
    private final Player player;
    private final CraftingContainer grid = new TransientCraftingContainer(this, 3, 3);
    private final ResultContainer result = new ResultContainer();
    private final ContainerData data = new SimpleContainerData(2); // first row shown, stacks in the crate
    private final Window window;

    /** Client side. */
    CrateMenu(int id, Inventory inventory, RegistryFriendlyByteBuf buf) {
        this(id, inventory, null, read(buf));
    }

    CrateMenu(int id, Inventory inventory, Crate.Contents crate, List<Entry> entries) {
        super(Crate.MENU.get(), id);
        this.crate = crate;
        this.player = inventory.player;
        this.entries = entries;
        this.window = crate == null ? null : new Window(crate);
        Container shown = crate == null ? new SimpleContainer(Crate.SHOWN) : window;
        for (int i = 0; i < Crate.SHOWN; i++) addSlot(new Slot(shown, i, 8 + i % 9 * 18, 18 + i / 9 * 18));
        for (int i = 0; i < 9; i++) addSlot(new Slot(grid, i, 205 + i % 3 * 18, 88 + i / 3 * 18));
        addSlot(new ResultSlot(player, grid, result, 0, 223, 158));
        for (int i = 0; i < 27; i++) addSlot(new Slot(inventory, i + 9, 8 + i % 9 * 18, 140 + i / 9 * 18));
        for (int i = 0; i < 9; i++) addSlot(new Slot(inventory, i, 8 + i * 18, 198));
        addDataSlots(data);
    }

    static void write(RegistryFriendlyByteBuf buf, List<Entry> entries) {
        buf.writeVarInt(entries.size());
        for (Entry e : entries) {
            buf.writeUtf(e.id());
            buf.writeUtf(e.chapter());
            ComponentSerialization.STREAM_CODEC.encode(buf, e.title());
        }
    }

    private static List<Entry> read(RegistryFriendlyByteBuf buf) {
        List<Entry> out = new ArrayList<>();
        for (int i = buf.readVarInt(); i > 0; i--) {
            out.add(new Entry(buf.readUtf(), buf.readUtf(), ComponentSerialization.STREAM_CODEC.decode(buf)));
        }
        return out;
    }

    public int firstRow() { return data.get(0); }

    public int stored() { return data.get(1); }

    @Override
    public void broadcastChanges() {
        if (crate != null) {
            int used = 0, count = 0;
            for (int i = 0; i < Crate.SLOTS; i++) {
                if (crate.getItem(i).isEmpty()) continue;
                used = i + 1;
                count++;
            }
            data.set(0, Math.min(data.get(0), Math.max(0, Math.min(ROWS, (used + 8) / 9))));
            data.set(1, count);
        }
        super.broadcastChanges();
    }

    @Override
    public boolean clickMenuButton(Player by, int button) {
        if (crate == null) return false;
        if (button == CLEAR) {
            crate.clearContent();
            crate.setChanged();
            data.set(0, 0);
        } else if (button >= SCROLL && button - SCROLL <= ROWS) {
            data.set(0, button - SCROLL);
        } else {
            return false;
        }
        broadcastChanges();
        return true;
    }

    /** Empties the crate and fills it for a quest or hand-written kit. Needs cheats, as it makes items. */
    void fill(ServerPlayer by, String id, Kits.Mode mode) {
        if (!by.hasPermissions(2)) {
            by.displayClientMessage(Component.literal("[Pack Forge] filling needs cheats on"), false);
            return;
        }
        var registries = by.registryAccess();
        List<ItemStack> items;
        try {
            if (id.startsWith("kit:")) {
                String name = id.substring(4);
                if (!Kits.names().contains(name)) return;
                items = Kits.custom(Kits.custom().resolve(name + ".json"));
            } else {
                Map<String, Quests.Quest> quests = Quests.load(Quests.folder(), registries);
                Quests.Quest quest = quests.get(id);
                if (quest == null) return;
                items = Kits.quest(quests, quest, mode, by.server.getRecipeManager(), registries);
            }
        } catch (Exception e) {
            PackForge.LOG.warn("[PACKFORGE] filling for {} failed", id, e);
            by.displayClientMessage(Component.literal("[Pack Forge] could not fill: see the log"), false);
            return;
        }
        List<ItemStack> stacks = Kits.stacks(items);
        crate.clearContent();
        for (int i = 0; i < stacks.size() && i < Crate.SLOTS; i++) crate.setItem(i, stacks.get(i));
        crate.setChanged();
        data.set(0, 0);
        if (stacks.isEmpty()) by.displayClientMessage(Component.literal("[Pack Forge] this quest asks for no items"), false);
        broadcastChanges();
    }

    /** Lays a recipe out in the grid with items from the crate and then the player; all it can with {@code all}. */
    void layOut(ServerPlayer by, ResourceLocation id, boolean all) {
        var holder = by.server.getRecipeManager().byKey(id).orElse(null);
        if (holder == null || !(holder.value() instanceof CraftingRecipe recipe)) return;
        returnGrid(by);
        List<Ingredient> parts = recipe.getIngredients();
        int width = recipe instanceof ShapedRecipe shaped ? shaped.getWidth() : 3;
        for (int round = 0; round < (all ? 64 : 1); round++) {
            boolean took = false;
            for (int i = 0; i < parts.size(); i++) {
                Ingredient part = parts.get(i);
                int at = i / width * 3 + i % width;
                if (part.isEmpty() || at >= 9) continue;
                ItemStack there = grid.getItem(at);
                if (!there.isEmpty() && there.getCount() >= there.getMaxStackSize()) continue;
                ItemStack one = find(by, part, there);
                if (one.isEmpty()) continue;
                if (there.isEmpty()) grid.setItem(at, one);
                else there.grow(1);
                took = true;
            }
            if (!took) break;
        }
        slotsChanged(grid);
        broadcastChanges();
    }

    private ItemStack find(Player by, Ingredient part, ItemStack like) {
        for (Container from : new Container[] {crate, by.getInventory()}) {
            for (int i = 0; i < from.getContainerSize(); i++) {
                ItemStack stack = from.getItem(i);
                if (stack.isEmpty() || !part.test(stack)) continue;
                if (!like.isEmpty() && !ItemStack.isSameItemSameComponents(like, stack)) continue;
                ItemStack one = from.removeItem(i, 1);
                from.setChanged();
                return one;
            }
        }
        return ItemStack.EMPTY;
    }

    /** Puts a stack into the crate, wherever there is room; what does not fit stays in it. */
    private void store(ItemStack stack) {
        for (int i = 0; i < Crate.SLOTS && !stack.isEmpty(); i++) {
            ItemStack there = crate.getItem(i);
            if (there.isEmpty() || !ItemStack.isSameItemSameComponents(there, stack)) continue;
            int moved = Math.min(stack.getCount(), there.getMaxStackSize() - there.getCount());
            there.grow(moved);
            stack.shrink(moved);
        }
        for (int i = 0; i < Crate.SLOTS && !stack.isEmpty(); i++) {
            if (crate.getItem(i).isEmpty()) crate.setItem(i, stack.split(stack.getMaxStackSize()));
        }
        crate.setChanged();
    }

    private void returnGrid(Player by) {
        for (int i = 0; i < 9; i++) {
            ItemStack stack = grid.removeItemNoUpdate(i);
            if (stack.isEmpty()) continue;
            store(stack);
            if (!stack.isEmpty()) by.getInventory().placeItemBackInInventory(stack);
        }
        slotsChanged(grid);
    }

    @Override
    public void slotsChanged(Container changed) {
        if (crate == null || changed != grid) return;
        var level = player.level();
        var input = grid.asCraftInput();
        var found = level.getRecipeManager().getRecipeFor(RecipeType.CRAFTING, input, level);
        ItemStack made = ItemStack.EMPTY;
        if (found.isPresent()) {
            result.setRecipeUsed(found.get());
            made = found.get().value().assemble(input, level.registryAccess());
        }
        result.setItem(0, made);
    }

    @Override
    public boolean canTakeItemForPickAll(ItemStack stack, Slot slot) {
        return slot.container != result && super.canTakeItemForPickAll(stack, slot);
    }

    @Override
    public ItemStack quickMoveStack(Player by, int index) {
        Slot slot = slots.get(index);
        if (!slot.hasItem()) return ItemStack.EMPTY;
        ItemStack stack = slot.getItem();
        ItemStack before = stack.copy();
        if (index < PLAYER) {
            // a crafted result and the crate go to the player; what is in the grid goes back to the crate
            if (index >= GRID && index < RESULT && crate != null) store(stack);
            else if (!moveItemStackTo(stack, PLAYER, slots.size(), index == RESULT)) return ItemStack.EMPTY;
        } else if (crate != null) {
            store(stack);
        } else if (!moveItemStackTo(stack, 0, Crate.SHOWN, false)) {
            return ItemStack.EMPTY;
        }
        if (stack.getCount() == before.getCount()) return ItemStack.EMPTY;
        if (stack.isEmpty()) slot.setByPlayer(ItemStack.EMPTY);
        else slot.setChanged();
        if (index == RESULT) {
            slot.onQuickCraft(stack, before);
            slot.onTake(by, stack);
            if (!stack.isEmpty()) by.drop(stack, false);
        }
        return before;
    }

    @Override
    public void removed(Player by) {
        super.removed(by);
        if (crate != null) returnGrid(by);
    }

    @Override
    public boolean stillValid(Player by) { return crate == null || crate.stillValid(by); }

    /** The six rows shown, as a container. */
    private final class Window implements Container {
        private final Crate.Contents of;

        Window(Crate.Contents of) { this.of = of; }

        private int at(int slot) { return data.get(0) * 9 + slot; }

        @Override public int getContainerSize() { return Crate.SHOWN; }
        @Override public boolean isEmpty() { return of.isEmpty(); }
        @Override public ItemStack getItem(int slot) { return of.getItem(at(slot)); }
        @Override public ItemStack removeItem(int slot, int amount) { return of.removeItem(at(slot), amount); }
        @Override public ItemStack removeItemNoUpdate(int slot) { return of.removeItemNoUpdate(at(slot)); }
        @Override public void setItem(int slot, ItemStack stack) { of.setItem(at(slot), stack); }
        @Override public void setChanged() { of.setChanged(); }
        @Override public boolean stillValid(Player by) { return of.stillValid(by); }
        @Override public void clearContent() { of.clearContent(); }
    }
}
