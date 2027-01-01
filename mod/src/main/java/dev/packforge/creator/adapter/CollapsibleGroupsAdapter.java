package dev.packforge.creator.adapter;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import dev.packforge.PackForge;
import dev.packforge.creator.Groups;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.core.registries.Registries;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.server.packs.resources.ResourceManager;
import net.minecraft.tags.TagKey;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import net.neoforged.fml.ModList;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

/** Collapsible Groups, which folds items in JEI. */
public final class CollapsibleGroupsAdapter implements GroupAdapter {
    private static final String REPOSITORY = "com.starskyxiii.collapsible_groups.group.GroupRepository";

    private final Path copies, overrides;

    public CollapsibleGroupsAdapter(Path config) {
        copies = config.resolve("collapsiblegroups/groups");
        overrides = config.resolve("collapsiblegroups/enabled_overrides.json");
    }

    /** An item goes to the highest of the groups that name it, so ours stand above the pack's and the built-in. */
    private static final int PRIORITY = 100;

    @Override
    public void publish(Groups.Group group, Set<String> items) throws IOException {
        switchOff(group.replaces(), true);
        if (items.isEmpty()) {
            Files.deleteIfExists(file(group));
            return;
        }
        JsonArray nodes = new JsonArray();
        for (String id : items) {
            JsonObject node = new JsonObject();
            node.addProperty("type", "item");
            node.addProperty("id", id);
            nodes.add(node);
        }
        JsonObject copy = new JsonObject();
        copy.addProperty("schema_version", 1);
        copy.addProperty("id", Groups.id(group.slug()));
        JsonObject name = new JsonObject();
        name.addProperty("fallback", group.name());
        copy.add("name", name);
        copy.addProperty("enabled", true);
        copy.addProperty("priority", PRIORITY);
        if (nodes.size() == 1) {
            copy.add("filter", nodes.get(0));
        } else {
            JsonObject any = new JsonObject();
            any.add("any", nodes);
            copy.add("filter", any);
        }
        Groups.write(file(group), copy);
    }

    @Override
    public void withdraw(Groups.Group group) throws IOException {
        Files.deleteIfExists(file(group));
        switchOff(group.replaces(), false);
    }

    private Path file(Groups.Group group) { return copies.resolve(Groups.id(group.slug()) + ".json"); }

    /**
     * Switches a group off or back on. A group from a file in the groups folder says so in that file. The mod reads
     * its override list only for the groups that come from elsewhere.
     */
    private void switchOff(String id, boolean off) throws IOException {
        if (id.isEmpty()) return;
        for (Path path : Groups.json(copies)) {
            JsonObject g = JsonParser.parseString(Files.readString(path)).getAsJsonObject();
            if (g.has("id") && g.get("id").getAsString().equals(id)) {
                g.addProperty("enabled", !off);
                Groups.write(path, g);
                return;
            }
        }
        JsonObject file = Files.isRegularFile(overrides)
            ? JsonParser.parseString(Files.readString(overrides)).getAsJsonObject() : new JsonObject();
        if (!file.has("overrides")) file.add("overrides", new JsonObject());
        JsonObject list = file.getAsJsonObject("overrides");
        if (off) list.addProperty(id, false);
        else list.remove(id);
        Groups.write(overrides, file);
    }

    @Override
    public List<Found> read(List<ItemStack> all) {
        Map<String, String> files = new LinkedHashMap<>(); // id to the name written in the file, or empty
        List<JsonObject> written = new ArrayList<>();
        for (Path path : Groups.json(copies)) {
            try {
                JsonObject g = JsonParser.parseString(Files.readString(path)).getAsJsonObject();
                String id = g.get("id").getAsString();
                if (id.startsWith(Groups.id(""))) continue;
                var name = g.getAsJsonObject("name");
                files.put(id, name != null && name.has("fallback") ? name.get("fallback").getAsString() : "");
                written.add(g);
            } catch (IOException | RuntimeException e) {
                PackForge.LOG.warn("[PACKFORGE] could not read {}", path, e);
            }
        }
        if (ModList.get() != null && ModList.get().isLoaded("collapsible_groups")) {
            try {
                return loaded(files);
            } catch (ReflectiveOperationException e) {
                PackForge.LOG.warn("[PACKFORGE] could not list the groups of Collapsible Groups", e);
            }
        }
        // without the mod, the pack's files are all there is to show
        List<Found> out = new ArrayList<>();
        for (JsonObject g : written) {
            Set<String> items = new LinkedHashSet<>();
            all.stream().filter(s -> takes(g.get("filter"), s)).forEach(s -> items.add(id(s)));
            String id = g.get("id").getAsString();
            out.add(new Found(id, files.get(id).isEmpty() ? id : files.get(id), true, items));
        }
        return out;
    }

    private static List<Found> loaded(Map<String, String> files) throws ReflectiveOperationException {
        Class<?> registry = Class.forName("com.starskyxiii.collapsible_groups.compat.jei.runtime.GroupRegistry");
        Class<?> definition = Class.forName("com.starskyxiii.collapsible_groups.group.GroupDefinition");
        Class<?> shown = Class.forName("com.starskyxiii.collapsible_groups.group.GroupDisplayName");
        var items = registry.getMethod("resolveItems", definition);
        List<Found> out = new ArrayList<>();
        for (Object group : (List<?>) registry.getMethod("getAll").invoke(null)) {
            String id = (String) definition.getMethod("id").invoke(group);
            if (id.startsWith(Groups.id("")) || !(boolean) definition.getMethod("enabled").invoke(group)) continue;
            Object display = definition.getMethod("displayName").invoke(group);
            String name = (String) shown.getMethod("resolveClientDisplayText").invoke(display);
            // a name with no translation key comes out empty; its written fallback is what JEI shows
            if (name == null || name.isBlank()) name = (String) shown.getMethod("fallback").invoke(display);
            if (name == null || name.isBlank() || name.equals(id)) name = files.getOrDefault(id, "");
            if (name.isEmpty()) name = id;
            Set<String> ids = new LinkedHashSet<>();
            for (Object stack : (List<?>) items.invoke(null, group)) ids.add(id((ItemStack) stack));
            out.add(new Found(id, name, files.containsKey(id), ids));
        }
        return out;
    }

    @Override
    public boolean reload(ResourceManager resources) {
        if (!ModList.get().isLoaded("collapsible_groups")) return false;
        try {
            // reload reads the files again and tells JEI; its shorter "load" keeps the ones already read
            Class.forName(REPOSITORY).getMethod("reload", ResourceManager.class).invoke(null, resources);
            return true;
        } catch (ReflectiveOperationException e) {
            PackForge.LOG.warn("[PACKFORGE] could not reload Collapsible Groups", e);
            return false;
        }
    }

    /** Whether a filter takes the item; kinds of filter this does not know take nothing. */
    public static boolean takes(JsonElement filter, ItemStack item) {
        if (filter == null || !filter.isJsonObject()) return false;
        JsonObject f = filter.getAsJsonObject();
        if (f.has("any")) return f.getAsJsonArray("any").asList().stream().anyMatch(n -> takes(n, item));
        if (f.has("all")) return f.getAsJsonArray("all").asList().stream().allMatch(n -> takes(n, item));
        ResourceLocation key = BuiltInRegistries.ITEM.getKey(item.getItem());
        if (f.has("id")) return f.get("id").getAsString().equals(key.toString());
        if (f.has("namespace")) return f.get("namespace").getAsString().equals(key.getNamespace());
        if (f.has("tag")) {
            ResourceLocation tag = ResourceLocation.tryParse(f.get("tag").getAsString());
            return tag != null && item.is(TagKey.<Item>create(Registries.ITEM, tag));
        }
        return false;
    }

    private static String id(ItemStack stack) { return BuiltInRegistries.ITEM.getKey(stack.getItem()).toString(); }
}
