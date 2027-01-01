package dev.packforge.creator;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonParser;
import dev.packforge.PackForge;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.core.HolderLookup;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.crafting.RecipeManager;
import net.neoforged.fml.loading.FMLPaths;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.TreeSet;
import java.util.stream.Stream;

/** What a test needs, from the pack's quests or a hand-written kit in {@code config/packforge/kits/<name>.json}. */
public final class Kits {
    private static final int MAX_CRATES = 8;

    private Kits() {}

    static Path custom() { return FMLPaths.CONFIGDIR.get().resolve("packforge/kits"); }

    public static TreeSet<String> names() {
        TreeSet<String> names = new TreeSet<>();
        addNames(names, Quests.folder().resolve("chapters"), ".snbt");
        addNames(names, custom(), ".json");
        return names;
    }

    private static void addNames(TreeSet<String> names, Path folder, String end) {
        if (!Files.isDirectory(folder)) return;
        try (Stream<Path> files = Files.list(folder)) {
            files.map(f -> f.getFileName().toString()).filter(n -> n.endsWith(end))
                .forEach(n -> names.add(n.substring(0, n.length() - end.length())));
        } catch (IOException e) {
            PackForge.LOG.warn("could not list {}", folder, e);
        }
    }

    public enum Mode { FINISH, CRAFT, CATCH_UP }

    /** What a chapter's quests ask for, all together. */
    public static List<ItemStack> chapter(Map<String, Quests.Quest> quests, String file) {
        List<ItemStack> out = new ArrayList<>();
        quests.values().stream().filter(q -> q.file().equals(file))
            .forEach(q -> q.asked().forEach(s -> add(out, s, s.getCount())));
        return out;
    }

    /** The same for all of a chapter's quests at once. */
    public static List<ItemStack> chapter(Map<String, Quests.Quest> quests, String name, Mode mode,
                                          RecipeManager recipes, HolderLookup.Provider registries) {
        List<ItemStack> asked = new ArrayList<>();
        List<String> after = new ArrayList<>();
        quests.values().stream().filter(q -> q.chapter().equals(name)).forEach(q -> {
            q.asked().forEach(s -> add(asked, s, s.getCount()));
            q.after().stream().filter(id -> quests.containsKey(id) && !quests.get(id).chapter().equals(name))
                .forEach(after::add);
        });
        // a stand-in quest that asks for all of it and comes after everything outside the chapter that it needs
        var whole = new Quests.Quest("chapter", name, "", Component.literal(name), asked, after);
        return quest(quests, whole, mode, recipes, registries);
    }

    /**
     * What to test a quest with: the items it asks for; the raw materials and machines to make them; or, to skip
     * ahead, what the quests before it asked for plus those materials.
     */
    public static List<ItemStack> quest(Map<String, Quests.Quest> quests, Quests.Quest quest, Mode mode,
                                        RecipeManager recipes, HolderLookup.Provider registries) {
        if (mode == Mode.FINISH) return quest.asked();
        List<ItemStack> materials = Materials.raw(quest.asked(), recipes, registries);
        if (mode == Mode.CRAFT) return materials;
        // one of each earlier thing is kept and reused, so the largest count asked is enough
        List<ItemStack> out = new ArrayList<>();
        for (Quests.Quest earlier : Quests.before(quests, quest)) {
            for (ItemStack item : earlier.asked()) {
                ItemStack have = out.stream().filter(s -> ItemStack.isSameItemSameComponents(s, item)).findFirst()
                    .orElse(null);
                if (have == null) out.add(item.copy());
                else have.setCount(Math.max(have.getCount(), item.getCount()));
            }
        }
        materials.forEach(s -> add(out, s, s.getCount()));
        return out;
    }

    /** A hand-written kit: {@code {"items": [["minecraft:piston", 16]]}}. Items the game does not have are left out. */
    public static List<ItemStack> custom(Path file) throws IOException {
        JsonArray items = JsonParser.parseString(Files.readString(file)).getAsJsonObject().getAsJsonArray("items");
        List<ItemStack> out = new ArrayList<>();
        for (JsonElement entry : items) {
            JsonArray pair = entry.getAsJsonArray();
            BuiltInRegistries.ITEM.getOptional(ResourceLocation.parse(pair.get(0).getAsString()))
                .ifPresent(item -> add(out, new ItemStack(item), pair.get(1).getAsInt()));
        }
        return out;
    }

    static void add(List<ItemStack> list, ItemStack item, int count) {
        for (ItemStack have : list) {
            if (ItemStack.isSameItemSameComponents(have, item)) {
                have.grow(count);
                return;
            }
        }
        list.add(item.copyWithCount(count));
    }

    /** The items in stacks no larger than each allows. */
    static List<ItemStack> stacks(List<ItemStack> items) {
        List<ItemStack> out = new ArrayList<>();
        for (ItemStack item : items) {
            for (int left = item.getCount(); left > 0; left -= item.getMaxStackSize()) {
                out.add(item.copyWithCount(Math.min(left, item.getMaxStackSize())));
            }
        }
        return out;
    }

    /** Puts the items into new kit crates in a row, on free blocks only. Returns how many crates it placed. */
    public static int place(ServerLevel level, BlockPos start, Direction row, List<ItemStack> items) {
        List<ItemStack> stacks = stacks(items);
        int placed = 0, next = 0;
        for (int step = 0; next < stacks.size() && placed < MAX_CRATES && step < MAX_CRATES * 2; step++) {
            BlockPos pos = start.relative(row, step);
            if (!level.getBlockState(pos).isAir()) continue;
            level.setBlockAndUpdate(pos, Crate.BLOCK.get().defaultBlockState());
            if (!(level.getBlockEntity(pos) instanceof Crate.Contents crate)) continue;
            for (int slot = 0; slot < Crate.SLOTS && next < stacks.size(); slot++) crate.setItem(slot, stacks.get(next++));
            placed++;
        }
        return placed;
    }
}
