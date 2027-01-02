package dev.packforge.creator;

import com.mojang.datafixers.util.Pair;
import dev.packforge.PackForge;
import net.minecraft.network.RegistryFriendlyByteBuf;
import net.minecraft.network.chat.Component;
import net.minecraft.network.chat.ComponentSerialization;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.core.registries.Registries;
import net.minecraft.world.Container;
import net.minecraft.world.entity.EquipmentSlot;
import net.minecraft.world.SimpleContainer;
import net.minecraft.world.entity.player.Inventory;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.inventory.AbstractContainerMenu;
import net.minecraft.world.inventory.ContainerData;
import net.minecraft.world.inventory.CraftingContainer;
import net.minecraft.world.inventory.InventoryMenu;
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
import net.minecraft.world.item.enchantment.EnchantmentEffectComponents;
import net.minecraft.world.item.enchantment.EnchantmentHelper;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;

/**
 * The crate's screen: nine rows of the crate that scroll, a crafting grid that can draw on the whole crate, and filling
 * it for a quest.
 */
public class CrateMenu extends AbstractContainerMenu {
    public static final int GRID = Crate.SHOWN, RESULT = GRID + 9, PLAYER = RESULT + 1;
    /** What is worn, head to feet, and then the off hand. */
    public static final int WORN = PLAYER + 36, OFF_HAND = WORN + 4;
    private static final EquipmentSlot[] ARMOR =
        {EquipmentSlot.HEAD, EquipmentSlot.CHEST, EquipmentSlot.LEGS, EquipmentSlot.FEET};
    private static final ResourceLocation[] ARMOR_ICONS = {InventoryMenu.EMPTY_ARMOR_SLOT_HELMET,
        InventoryMenu.EMPTY_ARMOR_SLOT_CHESTPLATE, InventoryMenu.EMPTY_ARMOR_SLOT_LEGGINGS,
        InventoryMenu.EMPTY_ARMOR_SLOT_BOOTS};
    public static final int CLEAR = 0, TAKE_ALL = 1, EMPTY_BAR = 2, EMPTY_BAG = 3, EMPTY_ALL = 4, SCROLL = 1000;
    public static final int ROWS = (Crate.SLOTS + Crate.COLUMNS - 1) / Crate.COLUMNS - Crate.SHOWN / Crate.COLUMNS;

    /** One line of the quest list. A hand-written kit has an id that starts with {@code kit:}. */
    public record Entry(String id, String chapter, Component title, Progress.State state, List<String> items) {
        Entry at(Progress.State now) { return new Entry(id, chapter, title, now, items); }
    }

    public final List<Entry> entries;
    /** Set by the screen while another tab covers the slots. */
    public boolean hidden;
    /** Set by the screen while every item of the game is listed in place of the storage slots. */
    public boolean browsing;
    private String search = "";
    private List<Integer> matches = List.of();
    private int ticks;
    private final Crate.Contents crate; // null on the client
    private final Player player;
    private final CraftingContainer grid = new TransientCraftingContainer(this, 3, 3);
    private final ResultContainer result = new ResultContainer();
    private final ContainerData data = new SimpleContainerData(3); // first row shown, stacks in the crate, stacks shown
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
        for (int i = 0; i < Crate.SHOWN; i++) {
            addSlot(new Slot(shown, i, 8 + i % Crate.COLUMNS * 18, 36 + i / Crate.COLUMNS * 18) {
                @Override public boolean isActive() { return !hidden && !browsing; }
                // while searching, the slots stand for scattered places in the crate
                @Override public boolean mayPlace(ItemStack stack) { return search.isEmpty(); }
            });
        }
        for (int i = 0; i < 9; i++) {
            addSlot(new Slot(grid, i, 338 + i % 3 * 18, 160 + i / 3 * 18) {
                @Override public boolean isActive() { return !hidden; }
            });
        }
        addSlot(new ResultSlot(player, grid, result, 0, 356, 228) {
            @Override public boolean isActive() { return !hidden; }
        });
        for (int i = 0; i < 36; i++) {
            int x = 44 + i % 9 * 18, y = i < 27 ? 217 + i / 9 * 18 : 275;
            addSlot(new Slot(inventory, i < 27 ? i + 9 : i - 27, x, y) {
                @Override public boolean isActive() { return !hidden; }
            });
        }
        for (int i = 0; i < 4; i++) addSlot(worn(inventory, ARMOR[i], ARMOR_ICONS[i], 39 - i, 36 + i * 18));
        addSlot(new Slot(inventory, Inventory.SLOT_OFFHAND, 260, 112) {
            @Override public boolean isActive() { return !hidden; }
            @Override public Pair<ResourceLocation, ResourceLocation> getNoItemIcon() {
                return Pair.of(InventoryMenu.BLOCK_ATLAS, InventoryMenu.EMPTY_ARMOR_SLOT_SHIELD);
            }
        });
        addDataSlots(data);
    }

    /** An armor slot, with the game's own rules: what fits, one at a time, and a curse of binding holds. */
    private Slot worn(Inventory inventory, EquipmentSlot part, ResourceLocation icon, int index, int y) {
        return new Slot(inventory, index, 260, y) {
            @Override public boolean isActive() { return !hidden; }
            @Override public int getMaxStackSize() { return 1; }
            @Override public boolean mayPlace(ItemStack stack) { return stack.canEquip(part, player); }

            @Override
            public boolean mayPickup(Player by) {
                return by.isCreative() || !EnchantmentHelper.has(getItem(), EnchantmentEffectComponents.PREVENT_ARMOR_CHANGE);
            }

            @Override
            public void setByPlayer(ItemStack now, ItemStack before) {
                player.onEquipItem(part, before, now); // the sound of putting it on
                super.setByPlayer(now, before);
            }

            @Override public Pair<ResourceLocation, ResourceLocation> getNoItemIcon() {
                return Pair.of(InventoryMenu.BLOCK_ATLAS, icon);
            }
        };
    }

    /** Puts one of the stack on, if it is armor whose place is free. */
    private boolean equip(ItemStack stack) {
        for (int i = 0; i < 4; i++) {
            Slot slot = slots.get(WORN + i);
            if (slot.hasItem() || !slot.mayPlace(stack)) continue;
            slot.setByPlayer(stack.split(1));
            return true;
        }
        return false;
    }

    static void write(RegistryFriendlyByteBuf buf, List<Entry> entries) {
        buf.writeVarInt(entries.size());
        for (Entry e : entries) {
            buf.writeUtf(e.id());
            buf.writeUtf(e.chapter());
            ComponentSerialization.STREAM_CODEC.encode(buf, e.title());
            buf.writeEnum(e.state());
            buf.writeVarInt(e.items().size());
            e.items().forEach(buf::writeUtf);
        }
    }

    private static List<Entry> read(RegistryFriendlyByteBuf buf) {
        List<Entry> out = new ArrayList<>();
        for (int i = buf.readVarInt(); i > 0; i--) {
            String id = buf.readUtf(), chapter = buf.readUtf();
            Component title = ComponentSerialization.STREAM_CODEC.decode(buf);
            Progress.State state = buf.readEnum(Progress.State.class);
            List<String> items = new ArrayList<>();
            for (int n = buf.readVarInt(); n > 0; n--) items.add(buf.readUtf());
            out.add(new Entry(id, chapter, title, state, items));
        }
        return out;
    }

    public int firstRow() { return data.get(0); }

    public int stored() { return data.get(1); }

    /** Stacks the slots can scroll through: all of them, or the ones the search finds. */
    public int listed() { return data.get(2); }

    public String search() { return search; }

    /** Shows only the stacks whose name or id holds the text; {@code @name} looks for a mod. */
    public void search(String text) {
        search = text.strip().toLowerCase(java.util.Locale.ROOT);
        if (crate == null) return;
        data.set(0, 0);
        match();
        broadcastChanges();
    }

    private void match() {
        List<Integer> found = new ArrayList<>();
        for (int i = 0; i < Crate.SLOTS && !search.isEmpty(); i++) {
            ItemStack stack = crate.getItem(i);
            if (!stack.isEmpty() && matches(stack, search)) found.add(i);
        }
        matches = found;
    }

    /** As in JEI, a word starting with {@code @} names the mod: its id or its name, whole or in part. */
    public static boolean matches(ItemStack stack, String wanted) {
        var id = net.minecraft.core.registries.BuiltInRegistries.ITEM.getKey(stack.getItem());
        java.util.List<String> words = new java.util.ArrayList<>();
        for (String word : wanted.toLowerCase(java.util.Locale.ROOT).strip().split("\\s+")) {
            if (!word.startsWith("@")) {
                words.add(word);
                continue;
            }
            String mod = word.substring(1);
            String name = modName(id.getNamespace()).toLowerCase(java.util.Locale.ROOT).replace(" ", "");
            if (!id.getNamespace().contains(mod) && !name.contains(mod)) return false;
        }
        String text = String.join(" ", words);
        // "stairs" also finds an item named "... Stair"
        String one = text.length() > 3 && text.endsWith("s") ? text.substring(0, text.length() - 1) : text;
        return id.toString().contains(one)
            || stack.getHoverName().getString().toLowerCase(java.util.Locale.ROOT).contains(one);
    }

    public static String modName(String namespace) {
        return net.neoforged.fml.ModList.get().getModContainerById(namespace)
            .map(mod -> mod.getModInfo().getDisplayName()).orElse(namespace);
    }

    /** Client side: the server's word on where the quests stand. */
    void states(byte[] states) {
        for (int i = 0; i < entries.size() && i < states.length; i++) {
            entries.set(i, entries.get(i).at(Progress.State.values()[states[i]]));
        }
    }

    @Override
    public void broadcastChanges() {
        if (crate != null) {
            int used = 0, count = 0;
            for (int i = 0; i < Crate.SLOTS; i++) {
                if (crate.getItem(i).isEmpty()) continue;
                used = i + 1;
                count++;
            }
            int listed = search.isEmpty() ? used : matches.size();
            data.set(0, Math.min(data.get(0), Math.max(0, Math.min(ROWS, (listed + Crate.COLUMNS - 1) / Crate.COLUMNS))));
            data.set(1, count);
            data.set(2, search.isEmpty() ? count : matches.size());
            if (++ticks % 40 == 0) tellStates();
        }
        super.broadcastChanges();
    }

    private void tellStates() {
        if (!(player instanceof ServerPlayer viewer) || viewer.connection == null) return;
        Progress progress = Progress.of(viewer).orElse(null);
        if (progress == null) return;
        byte[] states = new byte[entries.size()];
        for (int i = 0; i < states.length; i++) {
            Entry e = entries.get(i);
            Progress.State state = e.state() == Progress.State.NONE ? e.state() : progress.state(e.id());
            entries.set(i, e.at(state));
            states[i] = (byte) state.ordinal();
        }
        net.neoforged.neoforge.network.PacketDistributor.sendToPlayer(viewer,
            new CratePackets.States(containerId, states));
    }

    @Override
    public boolean clickMenuButton(Player by, int button) {
        if (button >= EMPTY_BAR && button <= EMPTY_ALL) {
            empty(by, button);
            broadcastChanges();
            return true;
        }
        if (crate == null) return false;
        if (button == CLEAR) {
            crate.clearContent();
            crate.setChanged();
            data.set(0, 0);
            match();
        } else if (button == TAKE_ALL) {
            takeAll(by);

        } else if (button >= SCROLL && button - SCROLL <= ROWS) {
            data.set(0, button - SCROLL);
        } else {
            return false;
        }
        broadcastChanges();
        return true;
    }

    /** Destroys what the player carries: the hotbar, the rows above it, or with {@code EMPTY_ALL} all and what is worn. */
    private void empty(Player by, int which) {
        var inventory = by.getInventory();
        int from = which == EMPTY_BAG ? 9 : 0;
        int to = which == EMPTY_BAR ? 9 : which == EMPTY_BAG ? 36 : inventory.getContainerSize();
        for (int i = from; i < to; i++) inventory.setItem(i, ItemStack.EMPTY);
        if (which == EMPTY_ALL) setCarried(ItemStack.EMPTY);
    }

    /**
     * A click on an item in the list of every item, doing what the creative menu does. With a hotbar place, a whole
     * stack goes there. Otherwise the cursor: a left click takes one and then one more, a right click takes one and then
     * puts one back, and {@code whole} takes a stack. A left click on another item empties the cursor.
     */
    public void take(ItemStack listed, int button, boolean whole, int hotbar) {
        if (hotbar >= 0) {
            if (hotbar < 9 && !listed.isEmpty()) {
                player.getInventory().setItem(hotbar, listed.copyWithCount(listed.getMaxStackSize()));
            }
            return;
        }
        ItemStack held = getCarried();
        if (!held.isEmpty() && !listed.isEmpty() && ItemStack.isSameItemSameComponents(held, listed)) {
            if (button == 1) held.shrink(1);
            else if (whole) held.setCount(held.getMaxStackSize());
            else if (held.getCount() < held.getMaxStackSize()) held.grow(1);
        } else if (held.isEmpty()) {
            if (!listed.isEmpty()) setCarried(listed.copyWithCount(whole ? listed.getMaxStackSize() : 1));
        } else if (button == 0) {
            setCarried(ItemStack.EMPTY);
        } else {
            held.shrink(1);
        }
    }

    /**
     * Puts a new one of the item in the place, or with no item takes off what is there. What was there goes to the
     * inventory, or to storage with no room; a single plain one is dropped instead, as the list gives another.
     */
    void equip(ServerPlayer by, Gear.Place at, String item) {
        ItemStack next = ItemStack.EMPTY;
        if (!item.isEmpty()) {
            ResourceLocation id = ResourceLocation.tryParse(item);
            var found = id == null ? null : BuiltInRegistries.ITEM.getOptional(id).orElse(null);
            if (found == null) return;
            next = new ItemStack(found);
            if (!Gear.offered(at, next, by)) return;
        }
        ItemStack old = by.getItemBySlot(at.slot);
        boolean again = !next.isEmpty() && ItemStack.isSameItem(old, next);
        if (again) next = ItemStack.EMPTY;
        if (!old.isEmpty() && at.slot.isArmor() && !slots.get(WORN + at.ordinal()).mayPickup(by)) return;
        by.setItemSlot(at.slot, next);
        boolean remade = (again || !next.isEmpty()) && old.getCount() == 1 && old.getComponentsPatch().isEmpty();
        if (!old.isEmpty() && !remade) stow(by, old);
        broadcastChanges();
    }

    /**
     * Puts what was taken off into the inventory, never into the hand it may have come from, or into storage with no
     * room. A stack joins its like first.
     */
    private void stow(ServerPlayer by, ItemStack stack) {
        var inventory = by.getInventory();
        for (int i = 0; i < 36 && !stack.isEmpty(); i++) {
            ItemStack there = inventory.getItem(i);
            if (i == inventory.selected || !ItemStack.isSameItemSameComponents(there, stack)) continue;
            int moved = Math.min(stack.getCount(), there.getMaxStackSize() - there.getCount());
            there.grow(moved);
            stack.shrink(moved);
        }
        // the rows above the hotbar first
        for (int n = 0; n < 36 && !stack.isEmpty(); n++) {
            int i = (n + 9) % 36;
            if (i != inventory.selected && inventory.getItem(i).isEmpty()) {
                inventory.setItem(i, stack.split(stack.getMaxStackSize()));
            }
        }
        if (!stack.isEmpty()) store(stack);
    }

    /** Sets the level of an enchantment on what is in the place, 0 to take it off, as far as the game allows. */
    void enchant(ServerPlayer by, Gear.Place at, ResourceLocation id, int level) {
        ItemStack stack = by.getItemBySlot(at.slot);
        var found = by.registryAccess().registryOrThrow(Registries.ENCHANTMENT).getHolder(id).orElse(null);
        if (stack.isEmpty() || found == null || level < 0 || level > found.value().getMaxLevel()
                || level > 0 && !stack.supportsEnchantment(found)) return;
        // one that clashes can be lowered or taken off, never added or raised
        if (level > Gear.enchantments(stack).getLevel(found) && Gear.clash(stack, found) != null) return;
        EnchantmentHelper.updateEnchantments(stack, all -> all.set(found, level));
        broadcastChanges();
    }

    /** Moves the stacks in view, all or those the search finds, to the player as far as there is room. */
    private void takeAll(Player by) {
        match();
        for (int i = 0; i < Crate.SLOTS; i++) {
            ItemStack stack = crate.getItem(i);
            if (stack.isEmpty() || !search.isEmpty() && !matches.contains(i)) continue;
            by.getInventory().add(stack); // leaves in the stack what did not fit
        }
        crate.setChanged();
        match();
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
                Session.know(quests);
                if (id.startsWith("chapter:")) {
                    items = Kits.chapter(quests, id.substring(8), mode, by.server.getRecipeManager(), registries);
                } else {
                    Quests.Quest quest = quests.get(id);
                    if (quest == null) return;
                    items = Kits.quest(quests, quest, mode, by.server.getRecipeManager(), registries);
                }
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
        match();
        Session.filled(id, mode, stacks.size());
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
        if (index >= WORN) {
            if (!slot.mayPickup(by) || !moveItemStackTo(stack, PLAYER, WORN, false)) return ItemStack.EMPTY;
        } else if (index >= PLAYER && equip(stack)) {
            // shift-clicking armor puts it on, as the game's inventory does
        } else if (index < PLAYER) {
            // a crafted result and the crate go to the player; what is in the grid goes back to the crate
            if (index >= GRID && index < RESULT && crate != null) store(stack);
            else if (!moveItemStackTo(stack, PLAYER, WORN, index == RESULT)) return ItemStack.EMPTY;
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

    /** The nine rows shown, as a container. */
    private final class Window implements Container {
        private final Crate.Contents of;

        Window(Crate.Contents of) { this.of = of; }

        /** The crate slot behind a screen slot, or -1 for none. */
        private int at(int slot) {
            int place = data.get(0) * Crate.COLUMNS + slot;
            // the last row runs past the end of the crate
            if (search.isEmpty()) return place < Crate.SLOTS ? place : -1;
            return place < matches.size() ? matches.get(place) : -1;
        }

        @Override public int getContainerSize() { return Crate.SHOWN; }
        @Override public boolean isEmpty() { return of.isEmpty(); }
        @Override public ItemStack getItem(int slot) { return at(slot) < 0 ? ItemStack.EMPTY : of.getItem(at(slot)); }

        @Override
        public ItemStack removeItem(int slot, int amount) {
            return at(slot) < 0 ? ItemStack.EMPTY : of.removeItem(at(slot), amount);
        }

        @Override
        public ItemStack removeItemNoUpdate(int slot) {
            return at(slot) < 0 ? ItemStack.EMPTY : of.removeItemNoUpdate(at(slot));
        }

        @Override
        public void setItem(int slot, ItemStack stack) {
            if (at(slot) >= 0) of.setItem(at(slot), stack);
            else if (!stack.isEmpty()) store(stack.copy());
        }
        @Override public void setChanged() { of.setChanged(); }
        @Override public boolean stillValid(Player by) { return of.stillValid(by); }
        @Override public void clearContent() { of.clearContent(); }
    }
}
