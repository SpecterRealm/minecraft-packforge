package dev.packforge.creator.client;

import dev.packforge.creator.Anvil;
import dev.packforge.creator.Brewing;
import dev.packforge.creator.Fed;
import dev.packforge.creator.Loot;
import dev.packforge.creator.Reading;
import dev.packforge.creator.Scripted;
import dev.packforge.creator.Trades;
import dev.packforge.creator.Worked;
import dev.packforge.creator.Recipes;
import net.minecraft.core.component.DataComponents;
import net.minecraft.world.item.Items;
import net.minecraft.client.gui.Font;
import net.minecraft.client.gui.GuiGraphics;
import net.minecraft.network.chat.Component;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.alchemy.PotionContents;

import java.util.Comparator;
import java.util.List;
import java.util.function.Consumer;

/**
 * What a tool turns into what, as a hammer or a crook does: a row for each recipe, what goes in, what comes out and how
 * many, or how likely. A blue name is the item looked at.
 */
final class ConversionTable {
    private static final int IN = 180, OUT = 150, ARROW = 14, HEADS_Y = 28, ROWS_Y = 40, ROW = 18, ROWS = 13;
    private static final int BAR = SieveTable.WIDTH - 12, TRACK = ROWS * ROW;

    /** Up to this many things that can go in stand side by side; more take turns under one name. */
    private static final int BESIDE = 6;

    /** The row at the top of what is in view, and the furthest it can go. */
    private int first, most;
    private boolean dragging;

    /** The potion last clicked: potions are one item, so they are told apart by what is in them. */
    private ItemStack potion = ItemStack.EMPTY;

    /** Everything that fits the place last clicked, laid over the rows; empty when none is open. */
    private List<ItemStack> choices = List.of();
    private int choice;
    private List<Recipes.Use> unsorted, sorted;

    private static final int NAMED = 39, WIDE = 23;

    private final Consumer<String> search;

    ConversionTable(Consumer<String> search) { this.search = search; }

    private static boolean potion(ItemStack stack) {
        return stack.getOrDefault(DataComponents.POTION_CONTENTS, PotionContents.EMPTY).potion().isPresent();
    }

    /** Whether the rows are brews or anvil work: a thing, what is added to it, and what that gives. */
    private static boolean added(List<Recipes.Use> rows) {
        return brewing(rows) || !rows.isEmpty() && (rows.get(0).type().equals(Anvil.TYPE)
            || rows.get(0).type().equals("silentgear:tool_action") || rows.get(0).type().equals(Trades.TYPE)
            || rows.get(0).type().equals(Loot.TYPE) || Worked.TYPES.contains(rows.get(0).type()));
    }

    /** Rows that stand for many things going in: brews, anvil work, and what the composter and a fire take. */
    private static boolean grouped(List<Recipes.Use> rows) {
        return added(rows) || fed(rows);
    }

    private static boolean fed(List<Recipes.Use> rows) {
        return !rows.isEmpty()
            && (rows.get(0).type().equals(Fed.COMPOST) || rows.get(0).type().equals(Fed.FUEL));
    }

    /** The one looked at where it is among them, else each in turn. */
    private ItemStack showing(List<ItemStack> fits, ItemStack chosen) {
        return fits.stream().filter(s -> looked(s, chosen)).findFirst().orElse(SieveTable.turnOf(fits));
    }

    private boolean looked(ItemStack stack, ItemStack chosen) {
        return potion(stack) ? ItemStack.isSameItemSameComponents(stack, potion) : stack.is(chosen.getItem());
    }

    /** Marks the potion and scrolls to how it is made. */
    void pick(List<Recipes.Use> all, ItemStack stack) {
        if (!potion(stack)) return;
        potion = stack.copy();
        // JEI knows the potion by the game's name for it, not by the one written here
        ItemStack plain = stack.copy();
        plain.remove(DataComponents.CUSTOM_NAME);
        search.accept(plain.getHoverName().getString());
        var rows = rows(all);
        for (int i = 0; i < rows.size(); i++) {
            if (ItemStack.isSameItemSameComponents(rows.get(i).result(), potion)) {
                first = Math.max(0, Math.min(i, rows.size() - ROWS));
                return;
            }
        }
    }

    private static boolean brewing(List<Recipes.Use> rows) {
        return !rows.isEmpty() && rows.get(0).type().equals(Brewing.TYPE);
    }

    void reset() {
        potion = ItemStack.EMPTY;
        choices = List.of();
        first = 0;
        dragging = false;
    }

    void scroll(int by) {
        if (choices.isEmpty()) first = Math.max(0, Math.min(most, first + by));
        else choice = Math.max(0, Math.min(Math.max(0, (choices.size() + WIDE - 1) / WIDE - ROWS), choice + by));
    }

    boolean dragged(int top, double mouseY) {
        if (!dragging) return false;
        int thumb = thumb();
        double at = (mouseY - top - ROWS_Y - thumb / 2.0) / Math.max(1, TRACK - thumb);
        first = (int) Math.round(Math.max(0, Math.min(1, at)) * most);
        return true;
    }

    void released() { dragging = false; }

    private int thumb() { return Math.max(12, TRACK * ROWS / (ROWS + most)); }

    private static List<ItemStack> in(Recipes.Use recipe) { return recipe.slots().get(0); }

    private static String name(Recipes.Use recipe) {
        return in(recipe).isEmpty() ? "" : in(recipe).get(0).getHoverName().getString();
    }

    /** By what goes in, then by what comes out; a brew by what it makes, which is what one looks for. */
    private List<Recipes.Use> rows(List<Recipes.Use> all) {
        // loot alone is thousands of rows, too many to sort again every frame
        if (all != unsorted) {
            unsorted = all;
            sorted = sorted(all);
        }
        return sorted;
    }

    private static List<Recipes.Use> sorted(List<Recipes.Use> all) {
        if (brewing(all)) {
            return all.stream().sorted(Comparator.comparing((Recipes.Use r) -> r.result().getHoverName().getString(),
                String.CASE_INSENSITIVE_ORDER).thenComparing(Recipes.Use::id)).toList();
        }
        if (fed(all)) return all.stream().sorted(Comparator.comparing(Recipes.Use::id)).toList();
        return all.stream().sorted(Comparator.comparing(ConversionTable::name, String.CASE_INSENSITIVE_ORDER)
            .thenComparing(r -> r.result().getHoverName().getString()).thenComparing(Recipes.Use::id)).toList();
    }

    private static boolean beside(Recipes.Use recipe) {
        int size = in(recipe).size();
        return size > 1 && size <= BESIDE;
    }

    /** What the mouse points at in the first column; empty between icons. */
    private static ItemStack going(Recipes.Use recipe, double across) {
        if (!beside(recipe)) return SieveTable.turnOf(in(recipe));
        int at = (int) (across / ROW);
        return at >= 0 && at < in(recipe).size() ? in(recipe).get(at) : ItemStack.EMPTY;
    }

    /** What stands beside what goes in: a fluid, or a block under the barrel. */
    private static ItemStack with(Recipes.Use recipe) {
        var fits = recipe.slots().get(1);
        return fits.isEmpty() ? ItemStack.EMPTY : fits.get(0);
    }

    private static String many(Recipes.Use recipe) {
        String note = recipe.shape().split("\n", 2)[0];
        int chance = note.indexOf(" chance");
        return chance < 0 ? note.replace(" each time", "") : note.substring(0, chance);
    }

    private static boolean gives(Recipes.Use recipe, ItemStack item) {
        return recipe.results().stream().anyMatch(r -> r.is(item.getItem()));
    }

    /** A salvager gives several things back, so theirs is a list of what and how many instead of one thing. */
    private static boolean salvaging(List<Recipes.Use> rows) {
        return !rows.isEmpty() && (rows.get(0).type().equals("silentgear:salvaging")
            || Reading.BY_CHANCE.contains(rows.get(0).type()));
    }

    /** What the mouse points at among several things given back; empty between them. */
    private static ItemStack back(Recipes.Use recipe, double across) {
        if (recipe.results().size() == 1) return recipe.result();
        int at = (int) Math.floor(across / ROW);
        return at >= 0 && at < recipe.results().size() ? recipe.results().get(at) : ItemStack.EMPTY;
    }

    /** Scrolls so that the item looked at is in view. */
    void find(List<Recipes.Use> all, ItemStack item) {
        if (brewing(all) && item.is(Items.POTION)) return;
        var rows = rows(all);
        for (int i = rows.size() - 1; i >= 0; i--) {
            var row = rows.get(i);
            if (gives(row, item) || with(row).is(item.getItem())
                    || in(row).stream().anyMatch(s -> s.is(item.getItem()))) {
                first = Math.max(0, Math.min(i, rows.size() - ROWS));
            }
        }
    }

    private static void cell(GuiGraphics graphics, Font font, ItemStack stack, int x, int y, int width, boolean chosen) {
        graphics.renderItem(stack, x + 1, y);
        graphics.renderItemDecorations(font, stack, x + 1, y);
        var lines = font.split(stack.getHoverName(), width - 20);
        int shown = Math.min(2, lines.size());
        for (int i = 0; i < shown; i++) {
            graphics.drawString(font, lines.get(i), x + 19, y + (shown == 1 ? 5 : i * 9), chosen ? 0x2F6FD0 : 0x202020,
                false);
        }
    }

    void render(GuiGraphics graphics, Font font, List<Recipes.Use> all, ItemStack chosen, int left, int top, int mouseX,
                int mouseY, List<Component> tip) {
        var rows = rows(all);
        most = Math.max(0, rows.size() - ROWS);
        first = Math.min(first, most);
        int x = left + 6;
        // a heat source goes into nothing: it stands under what makes the lava
        boolean heat = !rows.isEmpty() && rows.get(0).type().equals("exdeorum:crucible_heat_source");
        graphics.drawString(font, heat ? "Heat source" : brewing(rows) ? "Bottle" : "Goes in", x + 1, top + HEADS_Y, 0x8034C4, false);
        graphics.drawString(font, heat ? "Warms" : salvaging(rows) ? "You get back" : added(rows) ? "You get" : "Comes out", x + IN + ARROW + 1, top + HEADS_Y, 0x8034C4, false);
        if (added(rows) && rows.stream().anyMatch(r -> !with(r).isEmpty())) graphics.drawString(font, "Add", x + IN - 20, top + HEADS_Y, 0x8034C4, false);
        if (!salvaging(rows) && !added(rows)) graphics.drawString(font, "How much", left + BAR - 4 - font.width("How much"), top + HEADS_Y, 0x8034C4, false);
        for (int at = first; at < Math.min(rows.size(), first + ROWS); at++) {
            var row = rows.get(at);
            int y = top + ROWS_Y + (at - first) * ROW;
            if (at % 2 == 1) graphics.fill(x, y, left + BAR - 2, y + 17, 0x18000000);
            ItemStack second = grouped(rows) && !with(row).isEmpty() ? showing(row.slots().get(1), chosen) : with(row);
            if (grouped(rows)) {
                if (!second.isEmpty()) {
                    graphics.drawString(font, "+", x + IN - 26, y + 5, 0x606060, false);
                    if (looked(second, chosen)) graphics.fill(x + IN - 19, y, x + IN - 1, y + 17, 0xFFB676F0);
                    graphics.renderItem(second, x + IN - 18, y);
                    int fit = row.slots().get(1).size();
                    graphics.renderItemDecorations(font, second, x + IN - 18, y, fit > 1 ? String.valueOf(fit) : null);
                }
                if (in(row).size() > 1) {
                    ItemStack goes = showing(in(row), chosen);
                    graphics.renderItem(goes, x + 1, y);
                    graphics.drawString(font, in(row).size() + " items", x + 19, y + 5,
                        looked(goes, chosen) ? 0x2F6FD0 : 0x202020, false);
                } else {
                    cell(graphics, font, in(row).get(0), x, y, IN - 28, looked(in(row).get(0), chosen));
                }
            } else if (!second.isEmpty()) {
                graphics.drawString(font, "+", x + IN - 26, y + 5, 0x606060, false);
                if (looked(second, chosen)) graphics.fill(x + IN - 19, y, x + IN - 1, y + 17, 0xFFB676F0);
                graphics.renderItem(second, x + IN - 18, y);
                cell(graphics, font, in(row).get(0), x, y, IN - 28, looked(in(row).get(0), chosen));
            } else if (beside(row)) {
                for (int i = 0; i < in(row).size(); i++) {
                    if (in(row).get(i).is(chosen.getItem())) {
                        graphics.fill(x + i * ROW, y, x + i * ROW + 18, y + 17, 0xFFB676F0);
                    }
                    graphics.renderItem(in(row).get(i), x + i * ROW + 1, y);
                }
            } else {
                ItemStack goes = SieveTable.turnOf(in(row));
                boolean picked = in(row).stream().anyMatch(s -> s.is(chosen.getItem()));
                if (in(row).size() > 1) {
                    graphics.renderItem(goes, x + 1, y);
                    int colour = picked ? 0x2F6FD0 : 0x202020;
                    graphics.drawString(font, font.plainSubstrByWidth(goes.getHoverName().getString(), IN - 20), x + 19, y,
                        colour, false);
                    graphics.drawString(font, "or " + (in(row).size() - 1) + " others", x + 19, y + 9, 0x707070, false);
                } else {
                    cell(graphics, font, goes, x, y, IN, picked);
                }
            }
            graphics.drawString(font, ">", x + IN + 3, y + 5, 0x808080, false);
            int out = x + IN + ARROW;
            if (row.results().size() > 1) {
                for (int i = 0; i < row.results().size(); i++) {
                    ItemStack one = row.results().get(i);
                    if (one.is(chosen.getItem())) graphics.fill(out + i * ROW, y, out + i * ROW + 18, y + 17, 0xFFB676F0);
                    graphics.renderItem(one, out + i * ROW + 1, y);
                    graphics.renderItemDecorations(font, one, out + i * ROW + 1, y);
                }
            } else {
                int count = row.result().getCount();
                if (salvaging(rows) && count > 1) {
                    graphics.renderItem(row.result(), out + 1, y);
                    graphics.drawString(font, count + " x " + row.result().getHoverName().getString(), out + 21, y + 5,
                        row.result().is(chosen.getItem()) ? 0x2F6FD0 : 0x202020, false);
                } else {
                    // a brew has no amount to leave room for
                    cell(graphics, font, row.result(), out, y, added(rows) ? left + BAR - 2 - out : OUT,
                        looked(row.result(), chosen));
                }
            }
            String many = salvaging(rows) || added(rows) ? "" : many(row);
            graphics.drawString(font, many, left + BAR - 4 - font.width(many), y + 5, 0x202020, false);
            if (choices.isEmpty() && mouseY >= y && mouseY < y + ROW && mouseX >= x && mouseX < left + BAR - 2) {
                List<ItemStack> many2 = grouped(rows) ? several(row, mouseX - x) : List.of();
                if (!many2.isEmpty()) {
                    tip.add(Component.literal("Any of " + many2.size()));
                    tip.add(Component.literal("Click to see them all").withColor(0xAAAAAA));
                } else if (mouseX < x + IN) {
                    ItemStack under = !second.isEmpty() && mouseX >= x + IN - 20 ? second : going(row, mouseX - x);
                    if (!under.isEmpty()) tip.addAll(Tips.item(under));
                } else if (!back(row, mouseX - out).isEmpty()) {
                    ItemStack under = back(row, mouseX - out);
                    tip.addAll(Tips.item(under));
                    if (salvaging(rows) && under.getCount() > 1) {
                        tip.add(Component.literal(under.getCount() + " of them").withColor(0xAAAAAA));
                    }
                    // an amount of one says nothing that its explanation does not
                    String script = Scripted.of(net.minecraft.client.Minecraft.getInstance().getSingleplayerServer())
                        .note(row.id());
                    if (!script.isEmpty()) tip.add(Component.literal(script).withColor(0xD9A441));
                    for (String line : row.shape().split("\n")) {
                        if (!line.equals("1") && !line.isEmpty()) tip.add(Component.literal(line).withColor(0xAAAAAA));
                    }
                }
            }
        }
        if (most > 0) {
            int bar = left + BAR, from = top + ROWS_Y + (TRACK - thumb()) * first / most;
            graphics.fill(bar, top + ROWS_Y, bar + 6, top + ROWS_Y + TRACK, 0xFF555555);
            graphics.fill(bar, from, bar + 6, from + thumb(), 0xFF8034C4);
        }
        if (!choices.isEmpty()) choose(graphics, font, chosen, left, top, mouseX, mouseY, tip);
    }

    /** The several things that fit where a row is pointed at; none where only one does. */
    private static List<ItemStack> several(Recipes.Use row, double across) {
        List<ItemStack> fits = across < IN - 28 ? in(row) : across >= IN - 19 && across < IN ? row.slots().get(1)
            : List.of();
        return fits.size() > 1 ? fits : List.of();
    }

    /** Few enough are named; more stand as pictures. */
    private void choose(GuiGraphics graphics, Font font, ItemStack chosen, int left, int top, int mouseX, int mouseY,
                        List<Component> tip) {
        graphics.pose().pushPose();
        graphics.pose().translate(0, 0, 300);
        graphics.fill(left + 2, top + HEADS_Y - 4, left + SieveTable.WIDTH - 2, top + ROWS_Y + TRACK, 0xFFC6C6C6);
        graphics.drawString(font, "Any one of these " + choices.size(), left + 5, top + HEADS_Y, 0x8034C4, false);
        CrateScreen.flat(graphics, font, left + SieveTable.WIDTH - 40, top + HEADS_Y - 3, 36, "Back", mouseX, mouseY);
        for (int i = 0; i < choices.size(); i++) {
            int[] at = place(i);
            if (at == null) continue;
            int sx = left + at[0], sy = top + at[1];
            ItemStack one = choices.get(i);
            if (looked(one, chosen)) graphics.fill(sx, sy, sx + 18, sy + 17, 0xFFB676F0);
            if (choices.size() <= NAMED) cell(graphics, font, one, sx, sy, at[2], looked(one, chosen));
            else graphics.renderItem(one, sx + 1, sy);
            if (mouseX >= sx && mouseX < sx + at[2] && mouseY >= sy && mouseY < sy + ROW) tip.addAll(Tips.item(one));
        }
        graphics.pose().popPose();
    }

    /** Where a choice stands from the table's corner, and how wide it is; null when scrolled out of view. */
    private int[] place(int i) {
        boolean named = choices.size() <= NAMED;
        int columns = named ? 3 : WIDE, width = named ? 142 : ROW;
        int row = i / columns - (named ? 0 : choice);
        return row < 0 || row >= ROWS ? null : new int[] {4 + i % columns * width, ROWS_Y + row * ROW, width};
    }

    /** An item clicked to look up; empty where the click hit nothing. */
    ItemStack clicked(List<Recipes.Use> all, int left, int top, double mouseX, double mouseY) {
        if (!choices.isEmpty()) {
            ItemStack hit = ItemStack.EMPTY;
            for (int i = 0; i < choices.size(); i++) {
                int[] at = place(i);
                if (at != null && mouseX >= left + at[0] && mouseX < left + at[0] + at[2]
                        && mouseY >= top + at[1] && mouseY < top + at[1] + ROW) {
                    hit = choices.get(i);
                }
            }
            choices = List.of();
            return look(all, hit);
        }
        if (mouseY < top + ROWS_Y || mouseY >= top + ROWS_Y + TRACK) return ItemStack.EMPTY;
        if (most > 0 && mouseX >= left + BAR - 1) {
            dragging = true;
            dragged(top, mouseY);
            return ItemStack.EMPTY;
        }
        var rows = rows(all);
        int at = first + (int) ((mouseY - top - ROWS_Y) / ROW), x = left + 4;
        if (at >= rows.size() || mouseX < x || mouseX >= left + BAR - 2) return ItemStack.EMPTY;
        var row = rows.get(at);
        if (grouped(rows) && !several(row, mouseX - x).isEmpty()) {
            choices = several(row, mouseX - x);
            choice = 0;
            return ItemStack.EMPTY;
        }
        return look(all, mouseX >= x + IN ? back(row, mouseX - x - IN - ARROW)
            : !with(row).isEmpty() && mouseX >= x + IN - 20 ? with(row) : going(row, mouseX - x));
    }

    /** A potion stays in this table, and the click goes to how it is made; anything else is looked up. */
    private ItemStack look(List<Recipes.Use> all, ItemStack hit) {
        if (potion(hit)) {
            pick(all, hit);
            return ItemStack.EMPTY;
        }
        // the books only stand for words, as in "Any item", and a bottle with nothing named in it is no one potion
        boolean words = hit.is(Items.KNOWLEDGE_BOOK)
            || hit.has(DataComponents.CUSTOM_NAME) && hit.has(DataComponents.POTION_CONTENTS);
        return words ? ItemStack.EMPTY : hit;
    }
}
