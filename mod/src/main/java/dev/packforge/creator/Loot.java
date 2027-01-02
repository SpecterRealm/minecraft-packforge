package dev.packforge.creator;

import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.mojang.serialization.JsonOps;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.core.registries.Registries;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.ResourceKey;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.server.MinecraftServer;
import net.minecraft.tags.TagKey;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.Items;
import net.minecraft.world.level.storage.loot.LootTable;

import java.util.ArrayList;
import java.util.Comparator;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.WeakHashMap;

/**
 * Where an item drops from: chests, creatures, blocks, fishing and the rest, read from the world's loot tables. Only
 * the server has them. Chances and conditions are not worked out. A block that only drops itself is left out.
 */
public final class Loot {
    public static final String TYPE = "packforge:loot";
    private static final Map<Object, List<Recipes.Use>> READ = new WeakHashMap<>();

    private Loot() {}

    /** None without a server, as when playing on someone else's. */
    public static synchronized List<Recipes.Use> all(MinecraftServer server) {
        return server == null ? List.of() : READ.computeIfAbsent(server.reloadableRegistries(), k -> read(server));
    }

    public static Machines.Job job(MinecraftServer server) {
        return new Machines.Job(TYPE, List.of(new ItemStack(Items.CHEST)),
            all(server).stream().map(Recipes.Use::result).toList());
    }

    private static List<Recipes.Use> read(MinecraftServer server) {
        var ops = server.registryAccess().createSerializationContext(JsonOps.INSTANCE);
        List<Recipes.Use> out = new ArrayList<>();
        server.reloadableRegistries().getKeys(Registries.LOOT_TABLE).stream()
            .sorted(Comparator.comparing(ResourceLocation::toString)).forEach(id -> {
                Set<ItemStack> drops = new LinkedHashSet<>();
                Set<net.minecraft.world.item.Item> items = new LinkedHashSet<>();
                items(server, ops, written(server, ops, id), items, 0);
                String path = id.getPath();
                if (path.startsWith("blocks/")) {
                    var block = BuiltInRegistries.BLOCK.get(id.withPath(path.substring(7)));
                    items.remove(block.asItem());
                }
                if (items.isEmpty()) return;
                ItemStack from = source(id);
                String name = from.getHoverName().getString();
                for (var item : items) {
                    drops.add(new ItemStack(item));
                }
                for (ItemStack drop : drops) {
                    out.add(Worked.use(TYPE, id + "/" + BuiltInRegistries.ITEM.getKey(drop.getItem()), List.of(from),
                        List.of(), drop, "1\n" + name + "\nHow often is not worked out"));
                }
            });
        return out;
    }

    private static JsonElement written(MinecraftServer server, com.mojang.serialization.DynamicOps<JsonElement> ops,
                                       ResourceLocation id) {
        var table = server.reloadableRegistries().getLootTable(ResourceKey.create(Registries.LOOT_TABLE, id));
        return LootTable.DIRECT_CODEC.encodeStart(ops, table).result().orElse(null);
    }

    /** Every item a table's entries name, through the tags and other tables they point at. */
    private static void items(MinecraftServer server, com.mojang.serialization.DynamicOps<JsonElement> ops,
                              JsonElement at, Set<net.minecraft.world.item.Item> out, int depth) {
        if (at == null || depth > 24) return;
        if (at.isJsonArray()) {
            at.getAsJsonArray().forEach(e -> items(server, ops, e, out, depth + 1));
            return;
        }
        if (!at.isJsonObject()) return;
        JsonObject object = at.getAsJsonObject();
        String type = object.has("type") && object.get("type").isJsonPrimitive() ? object.get("type").getAsString() : "";
        switch (type) {
            case "minecraft:item" -> BuiltInRegistries.ITEM.getOptional(ResourceLocation.parse(
                object.get("name").getAsString())).filter(i -> i != Items.AIR).ifPresent(out::add);
            case "minecraft:tag" -> BuiltInRegistries.ITEM.getTagOrEmpty(TagKey.create(Registries.ITEM,
                ResourceLocation.parse(object.get("name").getAsString()))).forEach(h -> out.add(h.value()));
            case "minecraft:loot_table" -> {
                var value = object.get("value");
                items(server, ops, value.isJsonPrimitive()
                    ? written(server, ops, ResourceLocation.parse(value.getAsString())) : value, out, depth + 1);
            }
            default -> {
                // only pools and entries hold more entries; conditions and functions name items that do not drop
                for (String key : List.of("pools", "entries", "children")) {
                    if (object.has(key)) items(server, ops, object.get(key), out, depth + 1);
                }
            }
        }
    }

    /** What stands for a table: the block, the creature's egg, or a book with its name. */
    private static ItemStack source(ResourceLocation id) {
        String path = id.getPath();
        int slash = path.indexOf('/');
        String kind = slash < 0 ? "" : path.substring(0, slash), rest = path.substring(slash + 1);
        if (kind.equals("blocks")) {
            var item = BuiltInRegistries.BLOCK.get(id.withPath(rest)).asItem();
            if (item != Items.AIR) return new ItemStack(item);
        }
        String word = switch (kind) {
            case "chests" -> "Chest";
            case "entities" -> "Mob";
            case "blocks" -> "Block";
            case "gameplay" -> "From play";
            case "archaeology" -> "Brushing";
            case "" -> "Table";
            default -> kind.substring(0, 1).toUpperCase() + kind.substring(1);
        };
        String name = word + ": " + rest.replace('_', ' ').replace('/', ' ');
        var egg = kind.equals("entities")
            ? BuiltInRegistries.ITEM.getOptional(id.withPath(rest + "_spawn_egg")) : java.util.Optional
                .<net.minecraft.world.item.Item>empty();
        return Brewing.named(new ItemStack(egg.orElse(Items.KNOWLEDGE_BOOK)), Component.literal(name));
    }
}
