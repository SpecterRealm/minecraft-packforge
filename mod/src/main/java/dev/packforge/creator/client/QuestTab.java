package dev.packforge.creator.client;

import dev.packforge.creator.CrateMenu;
import dev.packforge.creator.Loot;
import dev.packforge.creator.Machines;
import dev.packforge.creator.QuestPlan;
import dev.packforge.creator.Quests;
import dev.packforge.creator.Reach;
import dev.packforge.creator.RecipeChanges;
import dev.packforge.creator.Removals;
import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.Font;
import net.minecraft.client.gui.GuiGraphics;
import net.minecraft.client.gui.components.AbstractWidget;
import net.minecraft.client.gui.components.EditBox;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.Items;
import net.neoforged.fml.loading.FMLPaths;

import java.util.ArrayList;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.stream.Collectors;

/**
 * Planning quests: on the left, items to make a quest for, or what the player starts with; on the right, every quest by
 * chapter, each marked where its item cannot be got from the start; under it, what can be done with the chosen one.
 */
final class QuestTab {
    private static final int LEFT = 150, WIDTH = ItemsTab.WIDTH, ROW = 18, TOP = 44;
    private static final int LEFT_ROWS = 13, RIGHT_ROWS = 10, FOOT = TOP + RIGHT_ROWS * ROW + 4;

    /** A line on the right: a chapter's name, a planned quest, or one already in the quest book. */
    private record Line(String heading, QuestPlan.Quest planned, Quests.Quest booked) {}

    private final Font font;
    private final List<Item> all = BuiltInRegistries.ITEM.stream().filter(i -> i != Items.AIR).toList();
    private List<Item> found = List.of();
    private QuestPlan plan;
    private Map<String, Quests.Quest> book = Map.of();
    private Reach reach;
    /** What each item lacks, asked once and kept until the next check: the list asks every frame. */
    private final Map<Item, List<Item>> lacking = new java.util.HashMap<>();
    private List<Line> lines = List.of();
    private String chosen = "";
    private boolean starting, linking;
    private String said = "";
    private int x, y, leftTop, rightTop;
    final EditBox search;
    private final EditBox chapter;

    QuestTab(Font font) {
        this.font = font;
        search = new EditBox(font, 0, 0, WIDTH, 16, Component.literal("Search items"));
        search.setHint(Component.literal("Search items to add"));
        search.setResponder(text -> filter());
        chapter = new EditBox(font, 0, 0, 120, 16, Component.literal("Chapter"));
        chapter.setHint(Component.literal("Chapter name"));
    }

    List<AbstractWidget> place(int x, int y) {
        this.x = x;
        this.y = y;
        search.setX(x);
        search.setY(y + 1);
        chapter.setX(x + LEFT + 6);
        chapter.setY(y + FOOT + 44);
        return List.of(search, chapter);
    }

    void show(boolean visible) {
        search.visible = visible;
        chapter.visible = false;
        linking = false;
        if (!visible) return;
        plan = new QuestPlan(FMLPaths.CONFIGDIR.get());
        book = Quests.load(FMLPaths.CONFIGDIR.get().resolve("ftbquests/quests"),
            Minecraft.getInstance().level.registryAccess());
        filter();
        check();
    }

    private void filter() {
        String wanted = search.getValue().strip().toLowerCase(Locale.ROOT);
        found = wanted.isEmpty() ? List.of()
            : all.stream().filter(i -> CrateMenu.matches(new ItemStack(i), wanted)).toList();
        leftTop = 0;
    }

    /** Works out again what can be got, and lists the quests. */
    private void check() {
        var client = Minecraft.getInstance();
        var server = client.getSingleplayerServer();
        var recipes = server != null ? RecipeChanges.originals(server) : client.level.getRecipeManager().getRecipes();
        Set<Item> removed = new Removals(FMLPaths.CONFIGDIR.get()).all().keySet().stream()
            .map(key -> BuiltInRegistries.ITEM.get(ResourceLocation.parse(key))).collect(Collectors.toSet());
        reach = new Reach(recipes, client.level.registryAccess(), new Machines(FMLPaths.CONFIGDIR.get()),
            Loot.all(server), client.level.potionBrewing(), plan.start(), removed);
        lacking.clear();
        list();
    }

    private void list() {
        List<Line> out = new ArrayList<>();
        out.add(new Line("To do: not in a chapter yet", null, null));
        plan.quests().stream().filter(q -> q.chapter.isEmpty()).forEach(q -> out.add(new Line("", q, null)));
        Set<String> chapters = new LinkedHashSet<>(plan.chapters());
        book.values().forEach(q -> chapters.add(q.chapter()));
        for (String name : chapters) {
            out.add(new Line(name, null, null));
            book.values().stream().filter(q -> q.chapter().equals(name))
                .forEach(q -> out.add(new Line("", null, q)));
            plan.quests().stream().filter(q -> q.chapter.equals(name)).forEach(q -> out.add(new Line("", q, null)));
        }
        lines = out;
    }

    private static Item item(String id) { return BuiltInRegistries.ITEM.get(ResourceLocation.parse(id)); }

    private static String name(Item item) { return new ItemStack(item).getHoverName().getString(); }

    /** The first thing the quest asks for that cannot be got, with the way back to why; empty where all can be. */
    private List<Item> stuck(Line line) {
        if (line.planned() != null) return missing(item(line.planned().item));
        for (ItemStack asked : line.booked().asked()) {
            var missing = missing(asked.getItem());
            if (!missing.isEmpty()) return missing;
        }
        return List.of();
    }

    private List<Item> missing(Item item) { return lacking.computeIfAbsent(item, reach::missing); }

    private String title(String id) {
        QuestPlan.Quest planned = plan.quest(id);
        if (planned != null) return name(item(planned.item));
        Quests.Quest booked = book.get(id);
        return booked == null ? id : booked.title().getString();
    }

    void render(GuiGraphics graphics, int mouseX, int mouseY) {
        CrateScreen.panel(graphics, x, y + 18, LEFT, ItemsTab.HEIGHT - 18);
        CrateScreen.panel(graphics, x + LEFT, y + 18, WIDTH - LEFT, ItemsTab.HEIGHT - 18);
        List<Component> tip = new ArrayList<>();
        left(graphics, mouseX, mouseY, tip);
        right(graphics, mouseX, mouseY, tip);
        foot(graphics, mouseX, mouseY);
        if (!tip.isEmpty()) graphics.renderComponentTooltip(font, tip, mouseX, mouseY);
    }

    /** What the left column lists: the search's matches, or with nothing typed the start. */
    private List<Item> listed() {
        if (!search.getValue().isBlank()) return found;
        return starting ? plan.start().stream().map(QuestTab::item).toList() : List.of();
    }

    private void left(GuiGraphics graphics, int mouseX, int mouseY, List<Component> tip) {
        CrateScreen.flat(graphics, font, x + 6, y + 23, 68, starting ? "Add quests" : "> Add quests", mouseX, mouseY);
        CrateScreen.flat(graphics, font, x + 76, y + 23, 68, starting ? "> Start" : "Start", mouseX, mouseY);
        var items = listed();
        leftTop = Math.max(0, Math.min(leftTop, items.size() - LEFT_ROWS));
        if (items.isEmpty() && !starting) {
            int line = y + TOP + 4;
            for (var part : font.split(Component.literal(
                    "Type in the search bar, then click an item to make a quest for it."), LEFT - 14)) {
                graphics.drawString(font, part, x + 7, line, 0x666666, false);
                line += 10;
            }
        }
        for (int i = 0; i < LEFT_ROWS && leftTop + i < items.size(); i++) {
            Item item = items.get(leftTop + i);
            int top = y + TOP + i * ROW;
            boolean over = over(mouseX, mouseY, x + 5, top, LEFT - 10);
            if (over) graphics.fill(x + 5, top, x + LEFT - 5, top + ROW - 1, 0x40000000);
            graphics.renderItem(new ItemStack(item), x + 6, top);
            graphics.drawString(font, font.plainSubstrByWidth(name(item), LEFT - 34), x + 25, top + 5, 0x202020, false);
            if (over) {
                tip.add(Component.literal(name(item)));
                tip.add(Component.literal(!starting ? "Click to make a quest for this"
                    : plan.start().contains(BuiltInRegistries.ITEM.getKey(item).toString())
                        ? "Click to take it off the start" : "Click to start with it").withColor(0xAAAAAA));
            }
        }
    }

    private void right(GuiGraphics graphics, int mouseX, int mouseY, List<Component> tip) {
        long bad = lines.stream().filter(l -> l.heading().isEmpty() && !stuck(l).isEmpty()).count();
        long quests = lines.stream().filter(l -> l.heading().isEmpty()).count();
        graphics.drawString(font, quests + " quests, " + bad + " cannot be done from the start", x + LEFT + 8, y + 27,
            bad > 0 ? 0xB02A20 : 0x202020, false);
        rightTop = Math.max(0, Math.min(rightTop, lines.size() - RIGHT_ROWS));
        QuestPlan.Quest picked = plan.quest(chosen);
        for (int i = 0; i < RIGHT_ROWS && rightTop + i < lines.size(); i++) {
            Line line = lines.get(rightTop + i);
            int left = x + LEFT + 5, top = y + TOP + i * ROW, right = x + WIDTH - 5;
            if (!line.heading().isEmpty()) {
                graphics.drawString(font, font.plainSubstrByWidth(line.heading(), right - left - 4), left + 2, top + 6,
                    0x8034C4, false);
                continue;
            }
            String id = line.planned() != null ? line.planned().id : line.booked().id();
            boolean over = over(mouseX, mouseY, left, top, right - left);
            boolean before = picked != null && picked.after.contains(id);
            if (id.equals(chosen)) graphics.fill(left, top, right, top + ROW - 1, 0xFFB676F0);
            else if (before) graphics.fill(left, top, right, top + ROW - 1, 0xFFD9A441);
            else if (over) graphics.fill(left, top, right, top + ROW - 1, 0x40000000);
            ItemStack icon = line.planned() != null ? new ItemStack(item(line.planned().item))
                : line.booked().asked().isEmpty() ? new ItemStack(Items.BOOK) : line.booked().asked().get(0);
            graphics.renderItem(icon, left + 1, top);
            graphics.drawString(font, font.plainSubstrByWidth(title(id), right - left - 40), left + 20, top + 5,
                line.planned() != null ? 0x202020 : 0x606060, false);
            var missing = stuck(line);
            graphics.drawString(font, missing.isEmpty() ? "✔" : "✖", right - 12, top + 5,
                missing.isEmpty() ? 0x1E7A1E : 0xB02A20, false);
            if (over) {
                tip.add(Component.literal(title(id)));
                if (line.booked() != null) tip.add(Component.literal("In the quest book already").withColor(0x999999));
                var after = line.planned() != null ? line.planned().after : line.booked().after();
                if (!after.isEmpty()) {
                    tip.add(Component.literal("After: " + after.stream().limit(6).map(this::title)
                        .collect(Collectors.joining(", "))).withColor(0xD9A441));
                }
                why(missing).forEach(w -> tip.add(Component.literal(w).withColor(0xFF7777)));
            }
        }
    }

    private static List<String> why(List<Item> missing) {
        if (missing.isEmpty()) return List.of();
        List<String> out = new ArrayList<>();
        out.add("Cannot get " + name(missing.get(0)));
        for (int i = 1; i < Math.min(6, missing.size()); i++) out.add("  needs " + name(missing.get(i)));
        out.add("No way found to " + name(missing.get(missing.size() - 1)));
        return out;
    }

    /** What can be done with the chosen planned quest. */
    private void foot(GuiGraphics graphics, int mouseX, int mouseY) {
        QuestPlan.Quest picked = plan.quest(chosen);
        chapter.visible = picked != null;
        int left = x + LEFT + 6, top = y + FOOT;
        graphics.fill(left, top, x + WIDTH - 6, top + 1, 0xFF8B8B8B);
        if (picked == null) {
            graphics.drawString(font, "Click a quest you added to give it a chapter", left, top + 8, 0x666666, false);
            graphics.drawString(font, "and say what comes before it.", left, top + 18, 0x666666, false);
            return;
        }
        var missing = missing(item(picked.item));
        String status = !said.isEmpty() ? said : missing.isEmpty() ? "Can be done from the start"
            : "Needs " + name(missing.get(missing.size() - 1)) + ", which has no way to it";
        graphics.drawString(font, font.plainSubstrByWidth(name(item(picked.item)), WIDTH - LEFT - 12), left, top + 5,
            0x202020, false);
        graphics.drawString(font, font.plainSubstrByWidth(status, WIDTH - LEFT - 12), left, top + 15,
            missing.isEmpty() && said.isEmpty() ? 0x1E7A1E : 0xB02A20, false);
        CrateScreen.flat(graphics, font, left, top + 26, 130, linking ? "Done picking" : "Pick what comes before",
            mouseX, mouseY);
        CrateScreen.flat(graphics, font, x + WIDTH - 66, top + 26, 60, "Remove", mouseX, mouseY);
        CrateScreen.flat(graphics, font, left + 124, top + 44, 60, "Set", mouseX, mouseY);
        CrateScreen.flat(graphics, font, left + 188, top + 44, 90, "Next chapter", mouseX, mouseY);
        String in = picked.chapter.isEmpty() ? "No chapter" : "In " + picked.chapter;
        graphics.drawString(font, font.plainSubstrByWidth(in, 76), left + 136, top + 30, 0x404040, false);
    }

    private static boolean over(double mouseX, double mouseY, int x, int y, int width) {
        return mouseX >= x && mouseX < x + width && mouseY >= y && mouseY < y + ROW;
    }

    private static boolean button(double mouseX, double mouseY, int x, int y, int width) {
        return mouseX >= x && mouseX < x + width && mouseY >= y && mouseY < y + 16;
    }

    boolean clicked(double mouseX, double mouseY) {
        if (button(mouseX, mouseY, x + 6, y + 23, 68)) { starting = false; return true; }
        if (button(mouseX, mouseY, x + 76, y + 23, 68)) { starting = true; linking = false; return true; }
        var items = listed();
        for (int i = 0; i < LEFT_ROWS && leftTop + i < items.size(); i++) {
            if (!over(mouseX, mouseY, x + 5, y + TOP + i * ROW, LEFT - 10)) continue;
            String id = BuiltInRegistries.ITEM.getKey(items.get(leftTop + i)).toString();
            said = "";
            if (starting) {
                plan.toggleStart(id);
                check();
            } else {
                chosen = plan.add(id).id;
                list();
                reveal();
            }
            return true;
        }
        for (int i = 0; i < RIGHT_ROWS && rightTop + i < lines.size(); i++) {
            Line line = lines.get(rightTop + i);
            if (!line.heading().isEmpty() || !over(mouseX, mouseY, x + LEFT + 5, y + TOP + i * ROW, WIDTH - LEFT - 10)) {
                continue;
            }
            String id = line.planned() != null ? line.planned().id : line.booked().id();
            QuestPlan.Quest picked = plan.quest(chosen);
            said = "";
            if (linking && picked != null && !id.equals(chosen)) {
                if (!plan.link(picked, id)) said = "That would make the quests wait on each other";
            } else if (line.planned() != null) {
                chosen = id;
                linking = false;
                chapter.setValue(line.planned().chapter);
            }
            return true;
        }
        QuestPlan.Quest picked = plan.quest(chosen);
        if (picked == null) return false;
        int left = x + LEFT + 6, top = y + FOOT;
        if (button(mouseX, mouseY, left, top + 26, 130)) {
            linking = !linking;
        } else if (button(mouseX, mouseY, x + WIDTH - 66, top + 26, 60)) {
            plan.remove(picked);
            chosen = "";
            linking = false;
        } else if (button(mouseX, mouseY, left + 124, top + 44, 60)) {
            plan.move(picked, chapter.getValue().strip());
        } else if (button(mouseX, mouseY, left + 188, top + 44, 90)) {
            List<String> names = new ArrayList<>(List.of(""));
            Set<String> every = new LinkedHashSet<>(plan.chapters());
            book.values().forEach(q -> every.add(q.chapter()));
            names.addAll(every);
            String next = names.get((names.indexOf(picked.chapter) + 1) % names.size());
            plan.move(picked, next);
            chapter.setValue(next);
        } else {
            return false;
        }
        said = "";
        list();
        reveal();
        return true;
    }

    /** Scrolls the chosen quest into view. */
    private void reveal() {
        for (int i = 0; i < lines.size(); i++) {
            var planned = lines.get(i).planned();
            if (planned == null || !planned.id.equals(chosen)) continue;
            if (i < rightTop || i >= rightTop + RIGHT_ROWS) rightTop = Math.max(0, i - RIGHT_ROWS / 2);
        }
    }

    void scroll(double mouseX, double amount) {
        int step = -(int) Math.signum(amount) * 2;
        if (mouseX < x + LEFT) leftTop += step;
        else rightTop += step;
    }
}
