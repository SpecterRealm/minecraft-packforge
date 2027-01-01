package dev.packforge.creator.client;

import dev.packforge.creator.CrateMenu;
import dev.packforge.creator.Progress;
import net.minecraft.client.gui.Font;
import net.minecraft.client.gui.GuiGraphics;
import net.minecraft.client.gui.components.EditBox;
import net.minecraft.network.chat.Component;

import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/** The list laid over the crate to pick a quest, a whole chapter or a kit, filtered by how far it is. */
final class QuestList {
    private static final int LINE = 12, LINES = 16, FIRST = 44;

    private enum Filter {
        OPEN("Open now"), NOT_DONE("Not done"), ALL("All quests");

        final String label;

        Filter(String label) { this.label = label; }

        boolean shows(Progress.State state) {
            return switch (this) {
                case OPEN -> state == Progress.State.OPEN || state == Progress.State.NONE;
                case NOT_DONE -> state != Progress.State.DONE;
                case ALL -> true;
            };
        }
    }

    private static Filter filter = Filter.OPEN;
    private static String chapter = "";

    private final CrateMenu menu;
    final EditBox search;
    private int x, y, width, height, top;
    boolean open;

    QuestList(CrateMenu menu, Font font) {
        this.menu = menu;
        search = new EditBox(font, 0, 0, 100, 16, Component.literal("Search quests"));
        search.setHint(Component.literal("Search quests"));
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

    void show() {
        open = true;
        top = 0;
        search.setValue("");
    }

    private List<String> chapters() {
        return menu.entries.stream().map(CrateMenu.Entry::chapter).distinct().toList();
    }

    private List<CrateMenu.Entry> matches() {
        String wanted = search.getValue().toLowerCase(Locale.ROOT);
        List<CrateMenu.Entry> out = new ArrayList<>();
        if (!chapter.isEmpty() && !chapter.equals("Kits") && wanted.isEmpty()) {
            out.add(whole(chapter));
        }
        menu.entries.stream()
            .filter(e -> chapter.isEmpty() || e.chapter().equals(chapter))
            .filter(e -> filter.shows(e.state()))
            .filter(e -> (e.chapter() + " " + e.title().getString()).toLowerCase(Locale.ROOT).contains(wanted))
            .forEach(out::add);
        return out;
    }

    private static CrateMenu.Entry whole(String chapter) {
        return new CrateMenu.Entry("chapter:" + chapter, chapter, Component.literal("Whole chapter: " + chapter),
            Progress.State.NONE);
    }

    CrateMenu.Entry find(String id) {
        if (id.startsWith("chapter:")) return whole(id.substring(8));
        return menu.entries.stream().filter(e -> e.id().equals(id)).findFirst().orElse(null);
    }

    /** The next quest open to the player after this one, in the chosen chapter; null for none. */
    CrateMenu.Entry next(String after) {
        List<CrateMenu.Entry> all = menu.entries;
        int from = 0;
        for (int i = 0; i < all.size(); i++) {
            if (all.get(i).id().equals(after)) from = i + 1;
        }
        for (int i = 0; i < all.size(); i++) {
            CrateMenu.Entry e = all.get((from + i) % all.size());
            if (e.state() == Progress.State.OPEN && !e.id().equals(after)
                    && (chapter.isEmpty() || e.chapter().equals(chapter))) {
                return e;
            }
        }
        return null;
    }

    static int color(Progress.State state) {
        return switch (state) {
            case DONE -> 0x1E7A1E;
            case LOCKED -> 0x777777;
            default -> 0x202020;
        };
    }

    static String mark(Progress.State state) {
        return switch (state) {
            case DONE -> "✔ ";
            case OPEN -> "• ";
            case LOCKED -> "- ";
            case NONE -> "";
        };
    }

    void render(GuiGraphics graphics, Font font, int mouseX, int mouseY, float partial) {
        CrateScreen.panel(graphics, x, y, width, height);
        int half = (width - 20) / 2;
        CrateScreen.flat(graphics, font, x + 8, y + 5, half, "Show: " + filter.label, mouseX, mouseY);
        CrateScreen.flat(graphics, font, x + 12 + half, y + 5, half,
            chapter.isEmpty() ? "All chapters" : chapter, mouseX, mouseY);
        search.render(graphics, mouseX, mouseY, partial);
        List<CrateMenu.Entry> found = matches();
        top = Math.max(0, Math.min(top, found.size() - LINES));
        for (int i = 0; i < LINES && top + i < found.size(); i++) {
            CrateMenu.Entry e = found.get(top + i);
            int line = y + FIRST + i * LINE;
            boolean over = mouseX >= x + 6 && mouseX < x + width - 6 && mouseY >= line && mouseY < line + LINE;
            if (over) graphics.fill(x + 6, line, x + width - 6, line + LINE, 0xFF8034C4);
            String text = mark(e.state()) + (chapter.isEmpty() ? e.chapter() + " > " : "") + e.title().getString();
            graphics.drawString(font, font.plainSubstrByWidth(text, width - 20), x + 10, line + 2,
                over ? 0xFFFFFF : color(e.state()), false);
        }
        if (found.isEmpty()) {
            graphics.drawString(font, menu.entries.isEmpty() ? "No quests or kits in this pack" : "Nothing to show here",
                x + 10, y + FIRST + 2, 0x202020, false);
        }
    }

    /** Returns the id picked by this click, or null. */
    String clicked(double mouseX, double mouseY, int button) {
        int half = (width - 20) / 2;
        if (mouseX < x || mouseX >= x + width || mouseY < y || mouseY >= y + height) {
            open = false;
        } else if (mouseY >= y + 5 && mouseY < y + 21) {
            if (mouseX < x + 8 + half) {
                filter = Filter.values()[(filter.ordinal() + 1) % Filter.values().length];
            } else {
                List<String> all = new ArrayList<>(List.of(""));
                all.addAll(chapters());
                chapter = all.get(Math.floorMod(all.indexOf(chapter) + (button == 1 ? -1 : 1), all.size()));
            }
            top = 0;
        } else if (mouseY >= y + FIRST) {
            List<CrateMenu.Entry> found = matches();
            int line = top + (int) ((mouseY - y - FIRST) / LINE);
            if (line < found.size() && line < top + LINES) {
                open = false;
                return found.get(line).id();
            }
        }
        return null;
    }

    void scroll(double amount) {
        top = Math.max(0, Math.min(top - (int) Math.signum(amount) * 3, matches().size() - LINES));
    }
}
