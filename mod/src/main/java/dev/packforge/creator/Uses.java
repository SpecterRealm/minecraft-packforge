package dev.packforge.creator;

import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.tags.BlockTags;
import net.minecraft.tags.TagKey;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.Items;
import net.minecraft.world.level.block.Block;
import net.neoforged.neoforge.common.ItemAbility;
import net.neoforged.neoforge.common.Tags;

import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;
import java.util.Map;

/**
 * What a tool is for, as the game answers for it, so that a mod's tools are read like the game's own: the kinds of
 * block it digs faster, the tiers of block that drop for it, and the actions it performs.
 */
public record Uses(List<String> digs, List<Tier> tiers, List<String> actions) {
    /** Blocks that need at least this tier: whether the tool gets them, and some of them by name. */
    public record Tier(String name, boolean gets, String examples, List<ItemStack> blocks) {}

    private static final List<Map.Entry<String, TagKey<Block>>> KINDS = List.of(
        Map.entry("pickaxe", BlockTags.MINEABLE_WITH_PICKAXE), Map.entry("axe", BlockTags.MINEABLE_WITH_AXE),
        Map.entry("shovel", BlockTags.MINEABLE_WITH_SHOVEL), Map.entry("hoe", BlockTags.MINEABLE_WITH_HOE));

    private static final List<Map.Entry<String, TagKey<Block>>> TIERS = List.of(
        Map.entry("Stone", BlockTags.NEEDS_STONE_TOOL), Map.entry("Iron", BlockTags.NEEDS_IRON_TOOL),
        Map.entry("Diamond", BlockTags.NEEDS_DIAMOND_TOOL), Map.entry("Netherite", Tags.Blocks.NEEDS_NETHERITE_TOOL));

    public static Uses of(ItemStack stack) {
        List<String> digs = new ArrayList<>();
        for (var kind : KINDS) {
            // by blocks of this kind alone: one that takes a pickaxe or an axe says nothing about which the tool is
            if (blocks(kind.getValue()).stream().filter(b -> KINDS.stream()
                    .filter(k -> b.defaultBlockState().is(k.getValue())).count() == 1)
                    .anyMatch(b -> stack.getDestroySpeed(b.defaultBlockState()) > 1)) {
                digs.add(kind.getKey());
            }
        }
        List<Tier> tiers = new ArrayList<>();
        if (!digs.isEmpty()) {
            for (var tier : TIERS) {
                // only blocks of a kind the tool digs: a pickaxe says nothing about a block that wants an axe
                List<Block> mine = blocks(tier.getValue()).stream().filter(b -> KINDS.stream().anyMatch(
                    k -> digs.contains(k.getKey()) && b.defaultBlockState().is(k.getValue()))).toList();
                if (mine.isEmpty()) continue;
                boolean gets = mine.stream().anyMatch(b -> stack.isCorrectToolForDrops(b.defaultBlockState()));
                tiers.add(new Tier(tier.getKey(), gets, String.join(", ", mine.stream()
                    .map(b -> b.getName().getString()).filter(n -> !n.startsWith("Deepslate")).limit(3).toList()),
                    mine.stream().filter(b -> b.asItem() != Items.AIR).map(b -> new ItemStack(b.asItem())).toList()));
            }
        }
        List<String> actions = ItemAbility.getActions().stream().filter(stack::canPerformAction)
            .map(ItemAbility::name).filter(n -> !n.endsWith("_dig"))
            .sorted(Comparator.naturalOrder()).map(Uses::said).toList();
        return new Uses(List.copyOf(digs), List.copyOf(tiers), actions);
    }

    /** The highest tier the tool gets drops from, "Wood" for a digging tool that gets none of them. */
    public String tier() {
        String best = "Wood";
        for (Tier tier : tiers) {
            if (tier.gets()) best = tier.name();
        }
        return best;
    }

    public boolean none() { return digs.isEmpty() && actions.isEmpty(); }

    private static List<Block> blocks(TagKey<Block> tag) {
        return BuiltInRegistries.BLOCK.getTag(tag).map(set -> set.stream().map(h -> h.value()).toList())
            .orElse(List.of());
    }

    private static String said(String action) {
        return switch (action) {
            case "axe_strip" -> "strips logs";
            case "axe_scrape" -> "scrapes copper";
            case "axe_wax_off" -> "takes wax off";
            case "hoe_till" -> "tills soil";
            case "shovel_flatten" -> "makes paths";
            case "shovel_douse" -> "puts out campfires";
            case "sword_sweep" -> "sweeping hit";
            case "shield_block" -> "blocks attacks";
            case "fishing_rod_cast" -> "fishes";
            default -> action.replace('_', ' ');
        };
    }
}
