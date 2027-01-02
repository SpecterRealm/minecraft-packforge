package dev.packforge.creator.client;

import dev.packforge.creator.CrateMenu;
import dev.packforge.creator.Progress;
import net.minecraft.client.gui.Font;
import net.minecraft.client.gui.GuiGraphics;
import net.minecraft.client.gui.components.EditBox;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.world.item.ItemStack;

import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/**
 * The drop-down that picks a quest, a whole chapter or a kit. Typing searches every quest, by its name, its chapter or
 * an item it asks for, whatever the "Show" filter says.
 */
final class QuestList {
    private static final int LINE = 12, LINES = 10, FIRST = 42;
    static final int WIDTH = 224, HEIGHT = FIRST + LINES * LINE + 4;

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
    private int x, y, top;
    boolean open;

    QuestList(CrateMenu menu, Font font) {
        this.menu = menu;
        search = new EditBox(font, 0, 0, 100, 16, Component.literal("Search quests"));
        search.setHint(Component.literal("Search quests"));
        search.setResponder(text -> top = 0);
    }

    void place(int x, int y) {
        this.x = x;
        this.y = y;
        search.setX(x + 6);
        search.setY(y + 5);
        search.setWidth(WIDTH - 12);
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
            .filter(e -> wanted.isEmpty() ? filter.shows(e.state())
                : named(e, wanted) || item(e, wanted) != null)
            .forEach(out::add);
        return out;
    }

    private static boolean named(CrateMenu.Entry e, String wanted) {
        return (e.chapter() + " " + e.title().getString()).toLowerCase(Locale.ROOT).contains(wanted);
    }

    /** The name of the item the quest asks for that the search finds, or null. */
    private static String item(CrateMenu.Entry e, String wanted) {
        for (String id : e.items()) {
            var stack = BuiltInRegistries.ITEM.getOptional(ResourceLocation.parse(id)).map(ItemStack::new).orElse(null);
            if (stack != null && CrateMenu.matches(stack, wanted)) return stack.getHoverName().getString();
        }
        return null;
    }

    private static CrateMenu.Entry whole(String chapter) {
        return new CrateMenu.Entry("chapter:" + chapter, chapter, Component.literal("Whole chapter: " + chapter),
            Progress.State.NONE, List.of());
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
        CrateScreen.panel(graphics, x, y, WIDTH, HEIGHT);
        search.render(graphics, mouseX, mouseY, partial);
        int half = (WIDTH - 16) / 2;
        CrateScreen.flat(graphics, font, x + 6, y + 23, half, "Show: " + filter.label, mouseX, mouseY);
        CrateScreen.flat(graphics, font, x + 10 + half, y + 23, half,
            chapter.isEmpty() ? "All chapters" : chapter, mouseX, mouseY);
        List<CrateMenu.Entry> found = matches();
        top = Math.max(0, Math.min(top, found.size() - LINES));
        String wanted = search.getValue().toLowerCase(Locale.ROOT);
        for (int i = 0; i < LINES && top + i < found.size(); i++) {
            CrateMenu.Entry e = found.get(top + i);
            int line = y + FIRST + i * LINE;
            boolean over = mouseX >= x + 4 && mouseX < x + WIDTH - 4 && mouseY >= line && mouseY < line + LINE;
            if (over) graphics.fill(x + 4, line, x + WIDTH - 4, line + LINE, 0xFF8034C4);
            // the right column says why a search found it: the item, and otherwise the chapter
            String why = wanted.isEmpty() || named(e, wanted) ? null : item(e, wanted);
            String right = font.plainSubstrByWidth(why != null ? why : chapter.isEmpty() ? e.chapter() : "", 80);
            graphics.drawString(font, font.plainSubstrByWidth(mark(e.state()) + e.title().getString(),
                WIDTH - 22 - font.width(right)), x + 8, line + 2, over ? 0xFFFFFF : color(e.state()), false);
            graphics.drawString(font, right, x + WIDTH - 8 - font.width(right), line + 2,
                over ? 0xFFFFFF : why != null ? 0x6A2A9E : 0x666666, false);
        }
        if (found.isEmpty()) {
            graphics.drawString(font, menu.entries.isEmpty() ? "No quests or kits in this pack" : "Nothing to show here",
                x + 8, y + FIRST + 2, 0x202020, false);
        }
    }

    /** Returns the id picked by this click, or null. */
    String clicked(double mouseX, double mouseY, int button) {
        int half = (WIDTH - 16) / 2;
        if (mouseX < x || mouseX >= x + WIDTH || mouseY < y || mouseY >= y + HEIGHT) {
            open = false;
        } else if (mouseY >= y + 23 && mouseY < y + 39) {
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
