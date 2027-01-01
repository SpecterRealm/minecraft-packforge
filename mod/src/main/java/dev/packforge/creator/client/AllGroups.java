package dev.packforge.creator.client;

import dev.packforge.creator.Groups;
import dev.packforge.creator.adapter.GroupAdapter;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.world.item.ItemStack;

import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;
import java.util.Set;
import java.util.stream.Collectors;

/** Every group there is: those made here, and those the grouping mods have from elsewhere. */
final class AllGroups {
    enum Source { MINE, PACK, BUILT_IN }

    /** {@code slug} and {@code replaces} are set for groups made here only. */
    record Info(String id, String slug, String name, Source source, Set<String> items, String replaces) {}

    private AllGroups() {}

    static List<Info> load(Groups groups, List<ItemStack> all) {
        List<Info> out = new ArrayList<>();
        List<Groups.Group> mine = groups.mine();
        mine.forEach(g -> out.add(new Info(Groups.id(g.slug()), g.slug(), g.name(), Source.MINE, g.items(), g.replaces())));
        Set<String> replaced = mine.stream().map(Groups.Group::replaces).collect(Collectors.toSet());
        for (GroupAdapter adapter : groups.adapters()) {
            adapter.read(all).stream().filter(g -> !replaced.contains(g.id())).forEach(g -> out.add(
                new Info(g.id(), "", g.name(), g.fromPack() ? Source.PACK : Source.BUILT_IN, g.items(), "")));
        }
        out.sort(Comparator.<Info, Boolean>comparing(g -> g.source() != Source.MINE)
            .thenComparing(g -> g.name().toLowerCase(java.util.Locale.ROOT)));
        return out;
    }

    static String id(ItemStack stack) { return BuiltInRegistries.ITEM.getKey(stack.getItem()).toString(); }
}
