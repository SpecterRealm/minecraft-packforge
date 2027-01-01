package dev.packforge.creator;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonParser;
import dev.packforge.PackForge;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.core.HolderLookup;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.nbt.CompoundTag;
import net.minecraft.nbt.Tag;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.crafting.Ingredient;
import net.minecraft.world.item.crafting.Recipe;
import net.minecraft.world.item.crafting.RecipeHolder;
import net.minecraft.world.item.crafting.RecipeManager;
import net.minecraft.world.item.crafting.RecipeType;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.block.entity.ChestBlockEntity;
import net.neoforged.fml.loading.FMLPaths;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;
import java.util.TreeSet;
import java.util.stream.Stream;

/**
 * What a test needs, from one of two places: a quest chapter (what its item tasks ask for, turned into one step of
 * materials) or a hand-written kit in {@code config/packforge/kits/<name>.json}.
 */
public final class Kits {
    private static final int CHEST_SLOTS = 27;
    private static final int MAX_CHESTS = 16;

    private Kits() {}

    static Path chapters() { return FMLPaths.CONFIGDIR.get().resolve("ftbquests/quests/chapters"); }

    static Path custom() { return FMLPaths.CONFIGDIR.get().resolve("packforge/kits"); }

    public static TreeSet<String> names() {
        TreeSet<String> names = new TreeSet<>();
        addNames(names, chapters(), ".snbt");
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

    /** The items the chapter's item tasks ask for. FTB Library reads the file, so a pack without it has no chapters. */
    public static List<ItemStack> asked(Path chapter, HolderLookup.Provider registries) throws ReflectiveOperationException {
        CompoundTag root = (CompoundTag) Class.forName("dev.ftb.mods.ftblibrary.snbt.SNBT")
            .getMethod("read", Path.class).invoke(null, chapter);
        List<ItemStack> out = new ArrayList<>();
        if (root == null) return out;
        for (Tag quest : root.getList("quests", Tag.TAG_COMPOUND)) {
            for (Tag entry : ((CompoundTag) quest).getList("tasks", Tag.TAG_COMPOUND)) {
                CompoundTag task = (CompoundTag) entry;
                if (!task.getString("type").equals("item")) continue;
                ItemStack item = ItemStack.parseOptional(registries, task.getCompound("item"));
                if (!item.isEmpty()) add(out, item, (int) Math.max(1, task.getLong("count")));
            }
        }
        return out;
    }

    /** For each asked item, one step of its recipe and the machine it is made in; the item itself when it has none. */
    public static List<ItemStack> materials(List<ItemStack> asked, RecipeManager recipes, HolderLookup.Provider registries) {
        List<ItemStack> out = new ArrayList<>();
        List<ItemStack> stations = new ArrayList<>();
        for (ItemStack want : asked) {
            Recipe<?> recipe = pick(want, recipes, registries);
            if (recipe == null) {
                add(out, want, want.getCount());
                continue;
            }
            int made = Math.max(1, recipe.getResultItem(registries).getCount());
            int crafts = (want.getCount() + made - 1) / made;
            for (Ingredient ingredient : recipe.getIngredients()) {
                ItemStack[] choices = ingredient.getItems();
                if (choices.length > 0) add(out, choices[0], crafts * choices[0].getCount());
            }
            ItemStack station = recipe.getToastSymbol();
            if (!station.isEmpty() && stations.stream().noneMatch(s -> ItemStack.isSameItem(s, station))) {
                stations.add(station.copyWithCount(1));
            }
        }
        stations.forEach(s -> add(out, s, 1));
        return out;
    }

    private static Recipe<?> pick(ItemStack want, RecipeManager recipes, HolderLookup.Provider registries) {
        return recipes.getRecipes().stream()
            .filter(h -> ItemStack.isSameItem(h.value().getResultItem(registries), want))
            .filter(h -> builds(h.value(), want, registries))
            .min(Comparator.<RecipeHolder<?>>comparingInt(h -> h.value().getType() == RecipeType.CRAFTING ? 0 : 1)
                .thenComparing(h -> h.id().toString()))
            .<Recipe<?>>map(RecipeHolder::value)
            .orElse(null);
    }

    /** False for a recipe that only takes a block apart or packs nuggets, and for one that needs its own result. */
    private static boolean builds(Recipe<?> recipe, ItemStack want, HolderLookup.Provider registries) {
        List<Ingredient> used = recipe.getIngredients().stream().filter(i -> !i.isEmpty()).toList();
        if (used.isEmpty() || used.stream().anyMatch(i -> i.test(want))) return false;
        boolean oneKind = used.stream().allMatch(i -> i.getItems().length > 0 && used.get(0).getItems().length > 0
            && ItemStack.isSameItem(i.getItems()[0], used.get(0).getItems()[0]));
        if (!oneKind) return true;
        int made = recipe.getResultItem(registries).getCount();
        return !(used.size() == 1 && made == 9) && !(used.size() == 9 && made == 1);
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

    private static void add(List<ItemStack> list, ItemStack item, int count) {
        for (ItemStack have : list) {
            if (ItemStack.isSameItemSameComponents(have, item)) {
                have.grow(count);
                return;
            }
        }
        list.add(item.copyWithCount(count));
    }

    /** Puts the items into new chests in a row, on free blocks only. Returns how many chests it placed. */
    public static int place(ServerLevel level, BlockPos start, Direction row, List<ItemStack> items) {
        List<ItemStack> stacks = new ArrayList<>();
        for (ItemStack item : items) {
            for (int left = item.getCount(); left > 0; left -= item.getMaxStackSize()) {
                stacks.add(item.copyWithCount(Math.min(left, item.getMaxStackSize())));
            }
        }
        int placed = 0, next = 0;
        for (int step = 0; next < stacks.size() && placed < MAX_CHESTS && step < MAX_CHESTS * 2; step++) {
            BlockPos pos = start.relative(row, step);
            if (!level.getBlockState(pos).isAir()) continue;
            level.setBlockAndUpdate(pos, Blocks.CHEST.defaultBlockState());
            if (!(level.getBlockEntity(pos) instanceof ChestBlockEntity chest)) continue;
            for (int slot = 0; slot < CHEST_SLOTS && next < stacks.size(); slot++) chest.setItem(slot, stacks.get(next++));
            placed++;
        }
        return placed;
    }
}
