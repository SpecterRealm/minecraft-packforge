package dev.packforge.creator.client;

import net.minecraft.client.gui.Font;
import net.minecraft.client.gui.GuiGraphics;
import net.minecraft.client.gui.components.EditBox;
import net.minecraft.network.chat.Component;

import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.Set;

/** The drop-down of all groups, laid over the screen. */
final class GroupList {
    private static final int LINE = 12, LINES = 15, FIRST = 44;

    private enum Filter {
        ALL("All groups"), OPEN("Not completed"), MINE("Made here");

        final String label;

        Filter(String label) { this.label = label; }
    }

    private static Filter filter = Filter.ALL;

    final EditBox search;
    boolean open;
    private List<AllGroups.Info> groups = List.of();
    private Set<String> done = Set.of();
    private int x, y, width, height, top;

    GroupList(Font font) {
        search = new EditBox(font, 0, 0, 100, 16, Component.literal("Search groups"));
        search.setHint(Component.literal("Search groups by name"));
        search.setResponder(text -> top = 0);
    }

    void place(int x, int y, int width, int height) {
        this.x = x;
        this.y = y;
        this.width = width;
        this.height = height;
        search.setX(x + 8);
        search.setY(y + 24);
        search.setWidth(width - 16);
    }

    void show(List<AllGroups.Info> all, Set<String> completed) {
        groups = all;
        done = completed;
        open = true;
        top = 0;
        search.setValue("");
    }

    private List<AllGroups.Info> matches() {
        String wanted = search.getValue().toLowerCase(Locale.ROOT);
        return groups.stream()
            .filter(g -> filter != Filter.OPEN || !done.contains(g.id()))
            .filter(g -> filter != Filter.MINE || g.source() == AllGroups.Source.MINE)
            .filter(g -> g.name().toLowerCase(Locale.ROOT).contains(wanted))
            .toList();
    }

    void render(GuiGraphics graphics, Font font, int mouseX, int mouseY, float partial) {
        CrateScreen.panel(graphics, x, y, width, height);
        int half = (width - 20) / 2;
        CrateScreen.flat(graphics, font, x + 8, y + 5, half, "+ New group", mouseX, mouseY);
        CrateScreen.flat(graphics, font, x + 12 + half, y + 5, half, "Show: " + filter.label, mouseX, mouseY);
        search.render(graphics, mouseX, mouseY, partial);
        List<AllGroups.Info> found = matches();
        top = Math.max(0, Math.min(top, found.size() - LINES));
        for (int i = 0; i < LINES && top + i < found.size(); i++) {
            AllGroups.Info g = found.get(top + i);
            int line = y + FIRST + i * LINE;
            boolean over = mouseX >= x + 6 && mouseX < x + width - 6 && mouseY >= line && mouseY < line + LINE;
            if (over) graphics.fill(x + 6, line, x + width - 6, line + LINE, 0xFF8034C4);
            boolean completed = done.contains(g.id());
            String from = switch (g.source()) {
                case MINE -> g.replaces().isEmpty() ? "made here" : "edited";
                case PACK -> "pack";
                case BUILT_IN -> "built in";
            } + ", " + g.items().size();
            int color = over ? 0xFFFFFF : completed ? 0x1E7A1E : 0x202020;
            graphics.drawString(font, font.plainSubstrByWidth((completed ? "✔ " : "") + g.name(),
                width - 30 - font.width(from)), x + 10, line + 2, color, false);
            graphics.drawString(font, from, x + width - 10 - font.width(from), line + 2,
                over ? 0xFFFFFF : 0x666666, false);
        }
        if (found.isEmpty()) graphics.drawString(font, "Nothing to show here", x + 10, y + FIRST + 2, 0x202020, false);
        long finished = groups.stream().filter(g -> done.contains(g.id())).count();
        graphics.drawString(font, finished + " of " + groups.size() + " completed", x + 10, y + height - 12, 0x404040,
            false);
    }

    /** What a click picked: a group, {@code "new"}, or nothing (null). */
    Object clicked(double mouseX, double mouseY) {
        int half = (width - 20) / 2;
        if (mouseX < x || mouseX >= x + width || mouseY < y || mouseY >= y + height) {
            open = false;
        } else if (mouseY >= y + 5 && mouseY < y + 21) {
            if (mouseX < x + 8 + half) {
                open = false;
                return "new";
            }
            filter = Filter.values()[(filter.ordinal() + 1) % Filter.values().length];
            top = 0;
        } else if (mouseY >= y + FIRST) {
            List<AllGroups.Info> found = matches();
            int line = top + (int) ((mouseY - y - FIRST) / LINE);
            if (line < found.size() && line < top + LINES) {
                open = false;
                return found.get(line);
            }
        }
        return null;
    }

    void scroll(double amount) {
        top = Math.max(0, Math.min(top - (int) Math.signum(amount) * 3, matches().size() - LINES));
    }
}
