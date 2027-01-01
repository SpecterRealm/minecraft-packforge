package dev.packforge.creator.client;

import com.google.gson.JsonObject;
import dev.packforge.PackForge;
import dev.packforge.creator.Groups;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.world.item.ItemStack;
import net.neoforged.fml.ModList;

import java.util.ArrayList;
import java.util.Comparator;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.function.Function;
import java.util.stream.Collectors;

/** Every group the game has: those made here, the pack's group files and the grouping mod's built-in ones. */
final class AllGroups {
    enum Source { MINE, PACK, BUILT_IN }

    /** {@code slug} is set for groups made here only. */
    record Info(String id, String slug, String name, Source source, Set<String> items) {}

    private AllGroups() {}

    static List<Info> load(Groups groups, List<ItemStack> all) {
        Map<String, Groups.Group> mine = groups.mine().stream()
            .collect(Collectors.toMap(g -> Groups.id(g.slug()), Function.identity()));
        Map<String, JsonObject> files = groups.others().stream().filter(g -> g.has("id"))
            .collect(Collectors.toMap(g -> g.get("id").getAsString(), Function.identity(), (a, b) -> a));
        List<Info> out = new ArrayList<>();
        mine.forEach((id, g) -> out.add(new Info(id, g.slug(), g.name(), Source.MINE, g.items())));
        if (!loaded(out, mine.keySet(), files.keySet())) {
            // without the grouping mod, the pack's files are all there is to show
            files.forEach((id, file) -> {
                Set<String> items = new LinkedHashSet<>();
                all.stream().filter(s -> Groups.takes(file.get("filter"), s)).forEach(s -> items.add(id(s)));
                var name = file.getAsJsonObject("name");
                out.add(new Info(id, "", name != null && name.has("fallback") ? name.get("fallback").getAsString() : id,
                    Source.PACK, items));
            });
        }
        out.sort(Comparator.<Info, Boolean>comparing(g -> g.source() != Source.MINE)
            .thenComparing(g -> g.name().toLowerCase(java.util.Locale.ROOT)));
        return out;
    }

    /** Adds what Collapsible Groups has loaded, other than the groups made here. */
    private static boolean loaded(List<Info> out, Set<String> mine, Set<String> files) {
        if (!ModList.get().isLoaded("collapsible_groups")) return false;
        try {
            Class<?> registry = Class.forName("com.starskyxiii.collapsible_groups.compat.jei.runtime.GroupRegistry");
            Class<?> definition = Class.forName("com.starskyxiii.collapsible_groups.group.GroupDefinition");
            Class<?> shown = Class.forName("com.starskyxiii.collapsible_groups.group.GroupDisplayName");
            var items = registry.getMethod("resolveItems", definition);
            for (Object group : (List<?>) registry.getMethod("getAll").invoke(null)) {
                String id = (String) definition.getMethod("id").invoke(group);
                if (mine.contains(id) || !(boolean) definition.getMethod("enabled").invoke(group)) continue;
                Object display = definition.getMethod("displayName").invoke(group);
                String name = (String) shown.getMethod("resolveClientDisplayText").invoke(display);
                // a name with no translation key comes out empty; its written fallback is what JEI shows
                if (name == null || name.isBlank()) name = (String) shown.getMethod("fallback").invoke(display);
                if (name == null || name.isBlank()) name = id;
                Set<String> ids = new LinkedHashSet<>();
                for (Object stack : (List<?>) items.invoke(null, group)) ids.add(id((ItemStack) stack));
                out.add(new Info(id, "", name, files.contains(id) ? Source.PACK : Source.BUILT_IN, ids));
            }
            return true;
        } catch (ReflectiveOperationException e) {
            PackForge.LOG.warn("[PACKFORGE] could not list the groups of Collapsible Groups", e);
            return false;
        }
    }

    static String id(ItemStack stack) { return BuiltInRegistries.ITEM.getKey(stack.getItem()).toString(); }
}
