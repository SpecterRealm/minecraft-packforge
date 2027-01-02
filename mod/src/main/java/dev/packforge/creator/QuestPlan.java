package dev.packforge.creator;

import com.google.gson.Gson;
import com.google.gson.GsonBuilder;
import dev.packforge.PackForge;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;

/**
 * The quests being planned, in the pack's own file: an item each, maybe a chapter, and what comes before. With them,
 * what the player starts with, which is what everything else has to be reached from. Nothing is written to a quest mod.
 */
public final class QuestPlan {
    public static final class Quest {
        public String id, item, chapter = "";
        public List<String> after = new ArrayList<>();
    }

    private static final class Written {
        List<String> start = new ArrayList<>(List.of("minecraft:dirt", "minecraft:oak_sapling"));
        List<String> chapters = new ArrayList<>();
        List<Quest> quests = new ArrayList<>();
    }

    private final Path file;
    private Written plan = new Written();

    public QuestPlan(Path config) {
        file = config.resolve("packforge/quests.json");
        if (!Files.isRegularFile(file)) return;
        try {
            Written read = new Gson().fromJson(Files.readString(file), Written.class);
            if (read != null) plan = read;
        } catch (IOException | RuntimeException e) {
            PackForge.LOG.warn("[PACKFORGE] could not read {}", file, e);
        }
    }

    public List<String> start() { return plan.start; }

    public List<String> chapters() { return plan.chapters; }

    public List<Quest> quests() { return plan.quests; }

    public Quest quest(String id) {
        return plan.quests.stream().filter(q -> q.id.equals(id)).findFirst().orElse(null);
    }

    /** A quest for the item, in no chapter yet. */
    public Quest add(String item) {
        int next = plan.quests.stream().mapToInt(q -> Integer.parseInt(q.id.substring(5))).max().orElse(0) + 1;
        Quest quest = new Quest();
        quest.id = "plan-" + next;
        quest.item = item;
        plan.quests.add(quest);
        write();
        return quest;
    }

    public void remove(Quest quest) {
        plan.quests.remove(quest);
        plan.quests.forEach(q -> q.after.remove(quest.id));
        write();
    }

    /** Puts the quest in a chapter of this name, which is made if there is none; empty takes it out of any. */
    public void move(Quest quest, String chapter) {
        if (!chapter.isEmpty() && !plan.chapters.contains(chapter)) plan.chapters.add(chapter);
        quest.chapter = chapter;
        write();
    }

    /** Makes the other come before this one, or stops it. A quest cannot come before itself, by any way round. */
    public boolean link(Quest quest, String other) {
        if (quest.after.remove(other)) {
            write();
            return true;
        }
        if (quest.id.equals(other) || comesAfter(other, quest.id, new ArrayList<>())) return false;
        quest.after.add(other);
        write();
        return true;
    }

    private boolean comesAfter(String id, String earlier, List<String> seen) {
        Quest quest = quest(id);
        if (quest == null || seen.contains(id)) return false;
        seen.add(id);
        return quest.after.contains(earlier) || quest.after.stream().anyMatch(a -> comesAfter(a, earlier, seen));
    }

    public void toggleStart(String item) {
        if (!plan.start.remove(item)) plan.start.add(item);
        write();
    }

    private void write() {
        try {
            Files.createDirectories(file.getParent());
            Files.writeString(file,
                new GsonBuilder().setPrettyPrinting().disableHtmlEscaping().create().toJson(plan) + "\n");
        } catch (IOException e) {
            PackForge.LOG.warn("[PACKFORGE] could not write {}", file, e);
        }
    }
}
