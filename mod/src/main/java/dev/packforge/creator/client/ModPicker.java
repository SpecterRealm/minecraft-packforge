package dev.packforge.creator.client;

import dev.packforge.creator.CrateMenu;
import net.minecraft.client.gui.Font;
import net.minecraft.client.gui.GuiGraphics;
import net.minecraft.client.gui.components.EditBox;
import net.minecraft.network.chat.Component;

import java.util.Comparator;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.TreeSet;

/** The drop-down of mods. Any number can be ticked; none ticked means every mod. It stays open while ticking. */
final class ModPicker {
    private static final int LINE = 12, LINES = 10, FIRST = 42;
    static final int WIDTH = 224, HEIGHT = FIRST + LINES * LINE + 16;

    final EditBox search;
    final Set<String> chosen;
    boolean open;
    private final Map<String, Long> items;
    private final List<String> mods;
    private final Runnable changed;
    private int x, y, top;

    ModPicker(Font font, Map<String, Long> items, Set<String> chosen, Runnable changed) {
        this.items = items;
        this.chosen = chosen;
        this.changed = changed;
        mods = items.keySet().stream()
            .sorted(Comparator.comparing(m -> CrateMenu.modName(m).toLowerCase(Locale.ROOT))).toList();
        search = new EditBox(font, 0, 0, 100, 16, Component.literal("Search mods"));
        search.setHint(Component.literal("Search mods by name"));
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

    /** What the button that opens this says. */
    String label() {
        if (chosen.isEmpty()) return "Every mod";
        return chosen.size() == 1 ? CrateMenu.modName(new TreeSet<>(chosen).first()) : chosen.size() + " mods";
    }

    private List<String> matches() {
        String wanted = search.getValue().strip().toLowerCase(Locale.ROOT).replace("@", "");
        return mods.stream().filter(m -> m.contains(wanted)
            || CrateMenu.modName(m).toLowerCase(Locale.ROOT).contains(wanted)).toList();
    }

    void render(GuiGraphics graphics, Font font, int mouseX, int mouseY, float partial) {
        CrateScreen.panel(graphics, x, y, WIDTH, HEIGHT);
        CrateScreen.flat(graphics, font, x + 6, y + 23, WIDTH - 12, "Clear: show every mod", mouseX, mouseY);
        search.render(graphics, mouseX, mouseY, partial);
        List<String> found = matches();
        top = Math.max(0, Math.min(top, found.size() - LINES));
        for (int i = 0; i < LINES && top + i < found.size(); i++) {
            String mod = found.get(top + i);
            int line = y + FIRST + i * LINE;
            boolean over = mouseX >= x + 4 && mouseX < x + WIDTH - 4 && mouseY >= line && mouseY < line + LINE;
            boolean ticked = chosen.contains(mod);
            if (over || ticked) graphics.fill(x + 4, line, x + WIDTH - 4, line + LINE, over ? 0xFF8034C4 : 0xFFB676F0);
            String count = String.valueOf(items.get(mod));
            int color = over ? 0xFFFFFF : 0x202020;
            graphics.drawString(font, font.plainSubstrByWidth((ticked ? "✔ " : "") + CrateMenu.modName(mod),
                WIDTH - 24 - font.width(count)), x + 8, line + 2, color, false);
            graphics.drawString(font, count, x + WIDTH - 8 - font.width(count), line + 2, color, false);
        }
        if (found.isEmpty()) graphics.drawString(font, "No mod by that name", x + 8, y + FIRST + 2, 0x202020, false);
        graphics.drawString(font, chosen.size() + " of " + mods.size() + " picked", x + 8, y + HEIGHT - 12, 0x404040,
            false);
        CrateScreen.flat(graphics, font, x + WIDTH - 46, y + HEIGHT - 16, 40, "Done", mouseX, mouseY);
    }

    void clicked(double mouseX, double mouseY) {
        boolean inside = mouseX >= x && mouseX < x + WIDTH && mouseY >= y && mouseY < y + HEIGHT;
        if (!inside || mouseX >= x + WIDTH - 46 && mouseY >= y + HEIGHT - 16) {
            open = false;
            return;
        }
        if (mouseY >= y + 23 && mouseY < y + 39) {
            chosen.clear();
        } else if (mouseY >= y + FIRST) {
            List<String> found = matches();
            int line = (int) ((mouseY - y - FIRST) / LINE);
            if (line >= LINES || top + line >= found.size()) return;
            String mod = found.get(top + line);
            if (!chosen.remove(mod)) chosen.add(mod);
        } else {
            return;
        }
        changed.run();
    }

    void scroll(double amount) {
        top = Math.max(0, Math.min(top - (int) Math.signum(amount) * 3, matches().size() - LINES));
    }
}
