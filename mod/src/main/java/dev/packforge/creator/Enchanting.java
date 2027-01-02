package dev.packforge.creator;

import net.minecraft.core.BlockPos;
import net.minecraft.core.Holder;
import net.minecraft.core.HolderLookup;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.core.registries.Registries;
import net.minecraft.network.chat.Component;
import net.minecraft.tags.EnchantmentTags;
import net.minecraft.util.RandomSource;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.Items;
import net.minecraft.world.item.enchantment.Enchantment;
import net.minecraft.world.item.enchantment.EnchantmentHelper;
import net.minecraft.world.item.enchantment.EnchantmentInstance;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.LevelReader;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.block.state.BlockState;
import net.neoforged.fml.ModList;

import java.util.ArrayList;
import java.util.Collection;
import java.util.Collections;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.function.BiFunction;

/**
 * What the enchanting table would offer with an item and blocks of one's choosing, as odds: the game's own selection is
 * run for many seeds. It never reads the player's seed, so it tells nothing about their next enchant. Apothic
 * Enchanting replaces the table, and is asked in its place where it is there; it is reached by name, so nothing here
 * needs it.
 */
public final class Enchanting {
    public static final String TYPE = "minecraft:enchanting";
    /** The places around a table that a block can count from. */
    public static final int PLACES = 32;
    private static final int SEEDS = 600;

    private Enchanting() {}

    public static boolean apothic() {
        return ModList.get().isLoaded("apothic_enchanting");
    }

    public static Machines.Job job() {
        return new Machines.Job(TYPE, List.of(new ItemStack(Items.ENCHANTING_TABLE)),
            List.of(new ItemStack(Items.ENCHANTED_BOOK)));
    }

    /** Stands in the list of what the table does; the view itself is worked out as it is looked at. */
    public static Recipes.Use use() {
        List<List<ItemStack>> slots = new ArrayList<>(Collections.nCopies(Recipes.SLOTS, List.of()));
        return new Recipes.Use("enchanting", TYPE, "enchanting", "", new ItemStack(Items.ENCHANTING_TABLE),
            new ItemStack(Items.ENCHANTED_BOOK), slots, false, 1, List.of());
    }

    /** One enchantment a slot may give: how often in a hundred, and between which levels. */
    public record Chance(Component name, double percent, int low, int high) {}

    /** One of the three offers: the levels it asks for, and what may come of it. */
    public record Offer(int low, int high, List<Chance> chances) {}

    /** {@code facts} say what the blocks add up to. */
    public record Result(List<String> facts, List<Offer> offers) {}

    /** The blocks worth setting around a table, the bookshelf first, and how many of each can count. */
    public static List<Block> blocks(Level level, BlockPos at) {
        if (!apothic()) return List.of(Blocks.BOOKSHELF);
        var out = new ArrayList<>(BuiltInRegistries.BLOCK.stream().filter(b -> b != Blocks.BOOKSHELF)
            .filter(b -> Apothic.counts(b.defaultBlockState(), level, at))
            .sorted(Comparator.comparing(b -> b.getName().getString(), String.CASE_INSENSITIVE_ORDER)).toList());
        out.add(0, Blocks.BOOKSHELF);
        return out;
    }

    public static int most() {
        return apothic() ? PLACES : 15;
    }

    public static Result work(Player player, ItemStack stack, Map<Block, Integer> set) {
        var lookup = player.level().registryAccess().lookupOrThrow(Registries.ENCHANTMENT);
        return apothic() ? Apothic.work(player, stack, set, lookup) : vanilla(stack, set, lookup);
    }

    private static Result vanilla(ItemStack stack, Map<Block, Integer> set,
                                  HolderLookup.RegistryLookup<Enchantment> lookup) {
        int shelves = Math.min(15, set.getOrDefault(Blocks.BOOKSHELF, 0));
        RandomSource random = RandomSource.create();
        List<Holder<Enchantment>> table = lookup.get(EnchantmentTags.IN_ENCHANTING_TABLE)
            .map(t -> t.stream().toList()).orElse(List.of());
        List<Offer> offers = sample(random, (seed, costs) -> {
            for (int slot = 0; slot < 3; slot++) {
                costs[slot] = EnchantmentHelper.getEnchantmentCost(random, slot, shelves, stack);
                if (costs[slot] < slot + 1) costs[slot] = 0;
            }
            return costs;
        }, (slot, cost) -> {
            var list = EnchantmentHelper.selectEnchantment(random, stack, cost, table.stream());
            // a book is given one fewer than was rolled
            if (stack.is(Items.BOOK) && list.size() > 1) list.remove(random.nextInt(list.size()));
            return list;
        });
        return new Result(List.of("Bookshelves that count: " + shelves + " of 15"), offers);
    }

    /** Runs the table for one seed after another, in the order the game does, and counts what comes out. */
    private static List<Offer> sample(RandomSource random, BiFunction<Integer, int[], int[]> costs,
                                      BiFunction<Integer, Integer, List<EnchantmentInstance>> select) {
        int[] low = {Integer.MAX_VALUE, Integer.MAX_VALUE, Integer.MAX_VALUE}, high = new int[3];
        List<Map<Holder<Enchantment>, int[]>> seen = List.of(new LinkedHashMap<>(), new LinkedHashMap<>(),
            new LinkedHashMap<>());
        RandomSource seeds = RandomSource.create(1);
        for (int i = 0; i < SEEDS; i++) {
            int seed = seeds.nextInt();
            random.setSeed(seed);
            int[] cost = costs.apply(seed, new int[3]);
            for (int slot = 0; slot < 3; slot++) {
                low[slot] = Math.min(low[slot], cost[slot]);
                high[slot] = Math.max(high[slot], cost[slot]);
                if (cost[slot] <= 0) continue;
                random.setSeed(seed + slot);
                for (var one : select.apply(slot, cost[slot])) {
                    // times seen, lowest level, highest level
                    int[] count = seen.get(slot).computeIfAbsent(one.enchantment, k -> new int[] {0, one.level, one.level});
                    count[0]++;
                    count[1] = Math.min(count[1], one.level);
                    count[2] = Math.max(count[2], one.level);
                }
            }
        }
        List<Offer> offers = new ArrayList<>();
        for (int slot = 0; slot < 3; slot++) {
            offers.add(new Offer(low[slot], high[slot], seen.get(slot).entrySet().stream()
                .map(e -> new Chance(e.getKey().value().description(), 100.0 * e.getValue()[0] / SEEDS,
                    e.getValue()[1], e.getValue()[2]))
                .sorted(Comparator.comparingDouble(Chance::percent).reversed()
                    .thenComparing(c -> c.name().getString())).toList()));
        }
        return offers;
    }

    /** Apothic Enchanting's own table, by name. */
    private static final class Apothic {
        private static final String ROOT = "dev.shadowsoffire.apothic_enchanting.";

        private static Class<?> type(String name) throws ClassNotFoundException {
            return Class.forName(ROOT + name);
        }

        private static Object stat(String method, BlockState state, Level level, BlockPos pos) {
            try {
                return type("table.EnchantingStatRegistry")
                    .getMethod(method, BlockState.class, LevelReader.class, BlockPos.class)
                    .invoke(null, state, level, pos);
            } catch (ReflectiveOperationException e) {
                throw new IllegalStateException("Apothic Enchanting has changed: " + method, e);
            }
        }

        private static Object asked(String method, BlockState state, Level level, BlockPos pos) {
            try {
                return type("api.EnchantmentStatBlock")
                    .getMethod(method, BlockState.class, LevelReader.class, BlockPos.class)
                    .invoke(state.getBlock(), state, level, pos);
            } catch (ReflectiveOperationException e) {
                throw new IllegalStateException("Apothic Enchanting has changed: " + method, e);
            }
        }

        private static float number(String method, BlockState state, Level level, BlockPos pos) {
            return ((Number) stat(method, state, level, pos)).floatValue();
        }

        static boolean counts(BlockState state, Level level, BlockPos pos) {
            if (state.isAir()) return false;
            try {
                for (String method : new String[] {"getEterna", "getQuanta", "getArcana", "getBonusClues"}) {
                    if (number(method, state, level, pos) != 0) return true;
                }
                return (boolean) asked("allowsTreasure", state, level, pos)
                    || (boolean) asked("providesStability", state, level, pos);
            } catch (IllegalStateException e) {
                // a block that needs to stand somewhere to say what it does
                return false;
            }
        }

        static Result work(Player player, ItemStack stack, Map<Block, Integer> set,
                           HolderLookup.RegistryLookup<Enchantment> lookup) {
            Level level = player.level();
            BlockPos pos = player.blockPosition();
            try {
                Class<?> stats = type("table.EnchantmentTableStats"), helper = type("table.ApothEnchantmentHelper");
                Class<?> building = type("table.EnchantmentTableStats$Builder");
                Object builder = building.getConstructor().newInstance();
                for (var entry : set.entrySet()) {
                    BlockState state = entry.getKey().defaultBlockState();
                    for (int i = 0; i < entry.getValue(); i++) {
                        building.getMethod("addEterna", float.class, float.class).invoke(builder,
                            number("getEterna", state, level, pos), number("getMaxEterna", state, level, pos));
                        building.getMethod("addQuanta", float.class).invoke(builder, number("getQuanta", state, level, pos));
                        building.getMethod("addArcana", float.class).invoke(builder, number("getArcana", state, level, pos));
                        building.getMethod("addClues", int.class).invoke(builder,
                            ((Number) stat("getBonusClues", state, level, pos)).intValue());
                        for (Object ench : (Collection<?>) asked("getBlacklistedEnchantments", state, level, pos)) {
                            building.getMethod("blacklistEnchant", Holder.class).invoke(builder, ench);
                        }
                        if ((boolean) asked("allowsTreasure", state, level, pos)) {
                            building.getMethod("setAllowsTreasure", boolean.class).invoke(builder, true);
                        }
                        if ((boolean) asked("providesStability", state, level, pos)) {
                            building.getMethod("setStable", boolean.class).invoke(builder, true);
                        }
                    }
                }
                Object built = building.getMethod("build").invoke(builder);
                float eterna = Math.max(1.5F, (float) stats.getMethod("eterna", Player.class).invoke(built, player));
                var cost = helper.getMethod("getEnchantmentCost", RandomSource.class, int.class, float.class,
                    ItemStack.class);
                var select = helper.getMethod("selectEnchantment", RandomSource.class, ItemStack.class, int.class, stats,
                    HolderLookup.RegistryLookup.class);
                RandomSource random = RandomSource.create();
                List<Offer> offers = sample(random, (seed, costs) -> {
                    for (int slot = 0; slot < 3; slot++) {
                        costs[slot] = (int) call(cost, random, slot, eterna, stack);
                        if (costs[slot] < slot + 1) costs[slot]++;
                    }
                    return costs;
                }, (slot, asks) -> {
                    @SuppressWarnings("unchecked")
                    var list = (List<EnchantmentInstance>) call(select, random, stack, asks, built, lookup);
                    return list;
                });
                List<String> facts = new ArrayList<>();
                facts.add("Eterna (level): " + stats.getMethod("eterna", Player.class).invoke(built, player));
                facts.add("Quanta (spread): " + stats.getMethod("quanta").invoke(built));
                facts.add("Arcana (rare ones): " + stats.getMethod("arcana").invoke(built));
                facts.add("Clues shown: " + stats.getMethod("clues").invoke(built));
                if ((boolean) stats.getMethod("treasure").invoke(built)) facts.add("Can give treasure");
                if ((boolean) stats.getMethod("stable").invoke(built)) facts.add("Stable");
                return new Result(facts, offers);
            } catch (ReflectiveOperationException e) {
                throw new IllegalStateException("Apothic Enchanting has changed", e);
            }
        }

        private static Object call(java.lang.reflect.Method method, Object... with) {
            try {
                return method.invoke(null, with);
            } catch (ReflectiveOperationException e) {
                throw new IllegalStateException("Apothic Enchanting has changed: " + method.getName(), e);
            }
        }
    }
}
