package dev.packforge.creator;

import net.minecraft.core.HolderLookup;
import net.minecraft.core.component.DataComponents;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.core.registries.Registries;
import net.minecraft.network.chat.Component;
import net.minecraft.tags.BannerPatternTags;
import net.minecraft.world.item.AxeItem;
import net.minecraft.world.item.BannerPatternItem;
import net.minecraft.world.item.DyeColor;
import net.minecraft.world.item.HoneycombItem;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.Items;
import net.minecraft.world.item.alchemy.PotionBrewing;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.WeatheringCopper;
import net.minecraft.world.level.block.entity.BannerPattern;
import net.minecraft.world.level.block.entity.BannerPatternLayers;
import net.neoforged.neoforge.common.ItemAbilities;
import net.neoforged.neoforge.common.ItemAbility;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Map;
import java.util.WeakHashMap;

/**
 * What the grindstone, loom and cartography table do, and what an axe or honeycomb does to a block in the world. None
 * of these is a recipe, so each is asked of the game's own code and data.
 */
public final class Worked {
    public static final String GRINDSTONE = "minecraft:grindstone", LOOM = "minecraft:loom",
        CARTOGRAPHY = "minecraft:cartography", STRIPPING = "minecraft:stripping", WAXING = "minecraft:waxing",
        SCRAPING = "minecraft:scraping";
    public static final List<String> TYPES = List.of(GRINDSTONE, LOOM, CARTOGRAPHY, STRIPPING, WAXING, SCRAPING);

    // keyed on the brewing rules only because they too are made anew when the game's data is loaded again
    private static final Map<PotionBrewing, Map<String, List<Recipes.Use>>> READ = new WeakHashMap<>();

    private Worked() {}

    public static synchronized List<Recipes.Use> of(String type, PotionBrewing loaded, HolderLookup.Provider registries) {
        return READ.computeIfAbsent(loaded, k -> new java.util.HashMap<>()).computeIfAbsent(type, t -> switch (t) {
            case GRINDSTONE -> grindstone();
            case LOOM -> loom(registries);
            case CARTOGRAPHY -> cartography();
            case STRIPPING -> stripping();
            case WAXING -> waxing();
            case SCRAPING -> scraping();
            default -> List.of();
        });
    }

    /** The kinds, as the list of what makes things has them. */
    public static List<Machines.Job> jobs(PotionBrewing loaded, HolderLookup.Provider registries) {
        return TYPES.stream().map(type -> new Machines.Job(type, machines(type),
            of(type, loaded, registries).stream().map(Recipes.Use::result)
                .filter(s -> !s.is(Items.KNOWLEDGE_BOOK)).toList())).toList();
    }

    private static List<ItemStack> machines(String type) {
        return switch (type) {
            case GRINDSTONE -> List.of(new ItemStack(Items.GRINDSTONE));
            case LOOM -> List.of(new ItemStack(Items.LOOM));
            case CARTOGRAPHY -> List.of(new ItemStack(Items.CARTOGRAPHY_TABLE));
            case WAXING -> List.of(new ItemStack(Items.HONEYCOMB));
            case STRIPPING -> tools(ItemAbilities.AXE_STRIP);
            default -> tools(ItemAbilities.AXE_SCRAPE);
        };
    }

    private static List<ItemStack> tools(ItemAbility can) {
        return BuiltInRegistries.ITEM.stream().map(ItemStack::new).filter(s -> !s.isEmpty() && s.canPerformAction(can))
            .toList();
    }

    private static List<Recipes.Use> grindstone() {
        var items = BuiltInRegistries.ITEM.stream().map(ItemStack::new).filter(s -> !s.isEmpty()).toList();
        var worn = items.stream().filter(ItemStack::isDamageableItem).toList();
        var enchantable = items.stream().filter(s -> s.isEnchantable()).toList();
        return List.of(
            use(GRINDSTONE, "same", worn, List.of(words("Another the same")), words("Both lots of wear left"),
                "1\nAnd a twentieth more; enchantments come off"),
            use(GRINDSTONE, "strip", enchantable, List.of(), words("No enchantments"),
                "1\nGives back some experience; curses stay"),
            use(GRINDSTONE, "book", List.of(new ItemStack(Items.ENCHANTED_BOOK)), List.of(), new ItemStack(Items.BOOK),
                "1\nGives back some experience"));
    }

    private static List<Recipes.Use> loom(HolderLookup.Provider registries) {
        var patterns = registries.lookupOrThrow(Registries.BANNER_PATTERN);
        List<Recipes.Use> out = new ArrayList<>();
        patterns.get(BannerPatternTags.NO_ITEM_REQUIRED).ifPresent(set -> set.forEach(pattern ->
            out.add(banner(pattern, new ItemStack(Items.WHITE_BANNER), "1\nAny banner and any dye"))));
        for (Item item : BuiltInRegistries.ITEM) {
            if (!(item instanceof BannerPatternItem held)) continue;
            patterns.get(held.getBannerPattern()).ifPresent(set -> set.forEach(pattern ->
                out.add(banner(pattern, new ItemStack(item), "1\nOn any banner; the pattern item stays"))));
        }
        return out;
    }

    private static Recipes.Use banner(net.minecraft.core.Holder<BannerPattern> pattern, ItemStack in, String note) {
        ItemStack made = new ItemStack(Items.WHITE_BANNER);
        made.set(DataComponents.BANNER_PATTERNS,
            new BannerPatternLayers(List.of(new BannerPatternLayers.Layer(pattern, DyeColor.BLACK))));
        made = Brewing.named(made, Component.translatable(pattern.value().translationKey() + ".black"));
        return use(LOOM, pattern.getRegisteredName(), List.of(in), List.of(new ItemStack(Items.BLACK_DYE)), made, note);
    }

    private static List<Recipes.Use> cartography() {
        var map = List.of(new ItemStack(Items.FILLED_MAP));
        return List.of(
            use(CARTOGRAPHY, "zoom", map, List.of(new ItemStack(Items.PAPER)),
                Brewing.named(new ItemStack(Items.FILLED_MAP), Component.literal("Map zoomed out")), "1\nFour times at most"),
            use(CARTOGRAPHY, "copy", map, List.of(new ItemStack(Items.MAP)), new ItemStack(Items.FILLED_MAP, 2),
                "2\nBoth show the same place"),
            use(CARTOGRAPHY, "lock", map, List.of(new ItemStack(Items.GLASS_PANE)),
                Brewing.named(new ItemStack(Items.FILLED_MAP), Component.literal("Locked map")),
                "1\nIt no longer changes"));
    }

    private static List<Recipes.Use> stripping() {
        List<Recipes.Use> out = new ArrayList<>();
        for (Block block : BuiltInRegistries.BLOCK) {
            var stripped = AxeItem.getAxeStrippingState(block.defaultBlockState());
            if (stripped != null) pair(out, STRIPPING, block, stripped.getBlock(), "1\nUse an axe on the placed block");
        }
        return out;
    }

    private static List<Recipes.Use> waxing() {
        List<Recipes.Use> out = new ArrayList<>();
        for (Block block : BuiltInRegistries.BLOCK) {
            HoneycombItem.getWaxed(block.defaultBlockState()).ifPresent(waxed -> pair(out, WAXING, block,
                waxed.getBlock(), "1\nUse honeycomb on the placed block; it stops weathering"));
        }
        return out;
    }

    private static List<Recipes.Use> scraping() {
        List<Recipes.Use> out = new ArrayList<>();
        var unwaxed = HoneycombItem.WAX_OFF_BY_BLOCK.get();
        for (Block block : BuiltInRegistries.BLOCK) {
            Block bare = unwaxed.get(block);
            if (bare != null) pair(out, SCRAPING, block, bare, "1\nAn axe takes the wax off");
            WeatheringCopper.getPrevious(block).ifPresent(younger -> pair(out, SCRAPING, block, younger,
                "1\nAn axe takes one stage of weathering off"));
        }
        return out;
    }

    private static void pair(List<Recipes.Use> out, String type, Block from, Block to, String note) {
        if (from.asItem() == Items.AIR || to.asItem() == Items.AIR) return;
        out.add(use(type, BuiltInRegistries.BLOCK.getKey(from).toString(), List.of(new ItemStack(from.asItem())),
            List.of(), new ItemStack(to.asItem()), note));
    }

    static ItemStack words(String words) {
        return Brewing.named(new ItemStack(Items.KNOWLEDGE_BOOK), Component.literal(words));
    }

    /** A row of a kind that is in no recipe list: what goes in, what is added, what comes out. */
    static Recipes.Use use(String type, String id, List<ItemStack> in, List<ItemStack> add, ItemStack result,
                           String note) {
        List<List<ItemStack>> slots = new ArrayList<>(Collections.nCopies(Recipes.SLOTS, List.of()));
        slots.set(0, List.copyOf(in));
        slots.set(1, List.copyOf(add));
        String path = type.substring(type.indexOf(':') + 1);
        var machine = type.startsWith("packforge:") ? new ItemStack(Items.CHEST) : machines(type).stream().findFirst()
            .orElse(ItemStack.EMPTY);
        return new Recipes.Use(path + "/" + id, type, path.replace('_', ' '), note, machine, result, slots, false, 1,
            List.of(result));
    }
}
