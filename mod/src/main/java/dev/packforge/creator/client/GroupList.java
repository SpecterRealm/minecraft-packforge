package dev.packforge.creator.client;

import net.minecraft.client.gui.Font;
import net.minecraft.client.gui.GuiGraphics;
import net.minecraft.client.gui.components.EditBox;
import net.minecraft.network.chat.Component;

import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.Set;

/** The drop-down of all groups. */
final class GroupList {
    private static final int LINE = 12, LINES = 10, FIRST = 42;
    static final int WIDTH = 224, HEIGHT = FIRST + LINES * LINE + 16;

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
    private int x, y, top;

    GroupList(Font font) {
        search = new EditBox(font, 0, 0, 100, 16, Component.literal("Search groups"));
        search.setHint(Component.literal("Search groups by name"));
        search.setResponder(text -> top = 0);
    }

    void place(int x, int y) {
        this.x = x;
        this.y = y;
        search.setX(x + 6);
        search.setY(y + 5);
        search.setWidth(WIDTH - 12);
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
        CrateScreen.panel(graphics, x, y, WIDTH, HEIGHT);
        CrateScreen.flat(graphics, font, x + 6, y + 23, WIDTH - 12, "Show: " + filter.label, mouseX, mouseY);
        search.render(graphics, mouseX, mouseY, partial);
        List<AllGroups.Info> found = matches();
        top = Math.max(0, Math.min(top, found.size() - LINES));
        for (int i = 0; i < LINES && top + i < found.size(); i++) {
            AllGroups.Info g = found.get(top + i);
            int line = y + FIRST + i * LINE;
            boolean over = mouseX >= x + 4 && mouseX < x + WIDTH - 4 && mouseY >= line && mouseY < line + LINE;
            if (over) graphics.fill(x + 4, line, x + WIDTH - 4, line + LINE, 0xFF8034C4);
            boolean completed = done.contains(g.id());
            String from = switch (g.source()) {
                case MINE -> g.replaces().isEmpty() ? "made here" : "edited";
                case PACK -> "pack";
                case BUILT_IN -> "built in";
            } + ", " + g.items().size();
            int color = over ? 0xFFFFFF : completed ? 0x1E7A1E : 0x202020;
            graphics.drawString(font, font.plainSubstrByWidth((completed ? "✔ " : "") + g.name(),
                WIDTH - 22 - font.width(from)), x + 8, line + 2, color, false);
            graphics.drawString(font, from, x + WIDTH - 8 - font.width(from), line + 2,
                over ? 0xFFFFFF : 0x666666, false);
        }
        if (found.isEmpty()) graphics.drawString(font, "Nothing to show here", x + 8, y + FIRST + 2, 0x202020, false);
        long finished = groups.stream().filter(g -> done.contains(g.id())).count();
        graphics.drawString(font, finished + " of " + groups.size() + " completed", x + 8, y + HEIGHT - 12, 0x404040,
            false);
    }

    /** The group this click picked, or null. */
    AllGroups.Info clicked(double mouseX, double mouseY) {
        if (mouseX < x || mouseX >= x + WIDTH || mouseY < y || mouseY >= y + HEIGHT) {
            open = false;
        } else if (mouseY >= y + 23 && mouseY < y + 39) {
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
