package dev.packforge.creator;

import dev.packforge.PackForge;
import net.minecraft.core.HolderLookup;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.core.registries.Registries;
import net.minecraft.nbt.CompoundTag;
import net.minecraft.nbt.ListTag;
import net.minecraft.nbt.Tag;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.tags.TagKey;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import net.neoforged.fml.loading.FMLPaths;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import java.util.stream.Stream;

/** The pack's quests, as far as test kits need them. FTB Library reads the files; without it there are none. */
public final class Quests {
    private static final Pattern FILTER = Pattern.compile("(item_tag|item)\\(([a-z0-9_.:/-]+)\\)");

    public record Quest(String id, String chapter, String file, Component title, List<ItemStack> asked,
                        List<String> after) {}

    private Quests() {}

    static Path folder() { return FMLPaths.CONFIGDIR.get().resolve("ftbquests/quests"); }

    private static CompoundTag read(Path file) {
        if (!Files.isRegularFile(file)) return new CompoundTag();
        try {
            Object read = Class.forName("dev.ftb.mods.ftblibrary.snbt.SNBT")
                .getMethod("read", Path.class).invoke(null, file);
            return read == null ? new CompoundTag() : (CompoundTag) read;
        } catch (ReflectiveOperationException e) {
            PackForge.LOG.warn("[PACKFORGE] could not read {}", file, e);
            return new CompoundTag();
        }
    }

    /** Every quest by id, in the order of the quest book. */
    public static Map<String, Quest> load(Path folder, HolderLookup.Provider registries) {
        Map<String, Quest> out = new LinkedHashMap<>();
        Path chapters = folder.resolve("chapters");
        if (!Files.isDirectory(chapters)) return out;
        CompoundTag lang = read(folder.resolve("lang/en_us.snbt"));
        List<String> groups = new ArrayList<>();
        for (Tag g : read(folder.resolve("chapter_groups.snbt")).getList("chapter_groups", Tag.TAG_COMPOUND)) {
            groups.add(((CompoundTag) g).getString("id"));
        }
        record Chapter(Path file, CompoundTag tag) {}
        List<Chapter> found = new ArrayList<>();
        try (Stream<Path> files = Files.list(chapters)) {
            files.filter(f -> f.toString().endsWith(".snbt")).sorted().forEach(f -> found.add(new Chapter(f, read(f))));
        } catch (IOException e) {
            PackForge.LOG.warn("[PACKFORGE] could not list {}", chapters, e);
        }
        found.sort(Comparator.<Chapter>comparingInt(c -> groups.indexOf(c.tag().getString("group")))
            .thenComparingInt(c -> c.tag().getInt("order_index")));
        for (Chapter chapter : found) {
            String file = chapter.file().getFileName().toString().replace(".snbt", "");
            String name = plain(lang.getString("chapter." + chapter.tag().getString("id") + ".title"));
            if (name.isEmpty()) name = file;
            for (Tag entry : chapter.tag().getList("quests", Tag.TAG_COMPOUND)) {
                CompoundTag quest = (CompoundTag) entry;
                String id = quest.getString("id");
                List<ItemStack> asked = asked(quest, registries);
                String written = plain(lang.getString("quest." + id + ".title"));
                Component title = !written.isEmpty() ? Component.literal(written)
                    : !asked.isEmpty() ? asked.get(0).getHoverName() : Component.literal(id);
                List<String> after = new ArrayList<>();
                ListTag needs = quest.getList("dependencies", Tag.TAG_STRING);
                for (int i = 0; i < needs.size(); i++) after.add(needs.getString(i));
                out.put(id, new Quest(id, name, file, title, asked, after));
            }
        }
        return out;
    }

    /** The quests that have to be done before this one, directly or through others. */
    public static List<Quest> before(Map<String, Quest> quests, Quest quest) {
        Map<String, Quest> seen = new LinkedHashMap<>();
        var queue = new ArrayDeque<>(quest.after());
        while (!queue.isEmpty()) {
            Quest earlier = quests.get(queue.poll());
            if (earlier != null && earlier != quest && seen.putIfAbsent(earlier.id(), earlier) == null) {
                queue.addAll(earlier.after());
            }
        }
        return new ArrayList<>(seen.values());
    }

    private static String plain(String text) { return text.replaceAll("[&§][0-9a-fk-or]", "").trim(); }

    private static List<ItemStack> asked(CompoundTag quest, HolderLookup.Provider registries) {
        List<ItemStack> out = new ArrayList<>();
        for (Tag entry : quest.getList("tasks", Tag.TAG_COMPOUND)) {
            CompoundTag task = (CompoundTag) entry;
            if (!task.getString("type").equals("item")) continue;
            CompoundTag written = task.getCompound("item");
            ItemStack item = written.getString("id").equals("ftbfiltersystem:smart_filter")
                ? filtered(written.getCompound("components").getString("ftbfiltersystem:filter"))
                : ItemStack.parseOptional(registries, written);
            if (!item.isEmpty()) Kits.add(out, item, (int) Math.max(1, task.getLong("count")));
        }
        return out;
    }

    /** One item a smart filter accepts: the first tag or item it names. */
    private static ItemStack filtered(String filter) {
        Matcher named = FILTER.matcher(filter);
        while (named.find()) {
            ResourceLocation id = ResourceLocation.tryParse(named.group(2));
            if (id == null) continue;
            if (named.group(1).equals("item")) {
                var item = BuiltInRegistries.ITEM.getOptional(id);
                if (item.isPresent()) return new ItemStack(item.get());
            } else {
                TagKey<Item> tag = TagKey.create(Registries.ITEM, id);
                for (var holder : BuiltInRegistries.ITEM.getTagOrEmpty(tag)) return new ItemStack(holder);
            }
        }
        return ItemStack.EMPTY;
    }
}
