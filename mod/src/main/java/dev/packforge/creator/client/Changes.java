package dev.packforge.creator.client;

import dev.packforge.creator.SignOffs;
import net.minecraft.client.gui.Font;
import net.minecraft.client.gui.GuiGraphics;
import net.minecraft.network.chat.Component;
import net.neoforged.fml.loading.FMLPaths;

import java.util.List;

/**
 * Marks what changed on the screen until the developer accepts it: a dot on the page in the menu, a dashed box around
 * the area, and a tick on the box that accepts it. A change to the screen adds a line to {@link #ALL}; an area that
 * changes again gets a new id.
 */
final class Changes {
    /** {@code page} is the menu entry; the box is measured from the page's top left corner. */
    private record Change(String id, int page, int x, int y, int width, int height, String note) {}

    private static final List<Change> ALL = List.of(
        new Change("gear-takeoff-1", CrateScreen.GEAR, 2, 188, 86, 48,
            "Take off is centered and works for what is in the hand; Take off all is new"),
        new Change("gear-gives-1", CrateScreen.GEAR, 210, 20, 144, 218,
            "What each modifier does, under the stats; Unbreaking and Sharpness now show in the numbers"),
        new Change("gear-pages-1", CrateScreen.GEAR, 92, 20, 114, 112,
            "Items come a page at a time; clicking what you are wearing or holding takes it off"),
        new Change("gear-explain-1", CrateScreen.GEAR, 92, 132, 114, 106,
            "Point at a modifier to read what it does; what cannot go together is greyed out"),
        new Change("search-shared-1", CrateScreen.GROUPS, 0, 0, 356, 18,
            "The search keeps what you typed when you change pages"),
        new Change("search-clear-2", CrateScreen.INVENTORY, 319, 0, 37, 18,
            "Clear is inside the search bar; X now only means close"),
        new Change("inventory-all-items-1", CrateScreen.INVENTORY, 0, 18, 176, 126,
            "Storage or every item; take from it as from the creative menu"),
        new Change("inventory-empty-1", CrateScreen.INVENTORY, 59, 142, 114, 15,
            "Empty the hotbar, the inventory, or everything you have"),
        new Change("items-merged-1", CrateScreen.ITEMS, 0, 18, 356, 222,
            "Items and Machines are one page, with Set machines in the left column"),
        new Change("items-makes-1", CrateScreen.ITEMS, 210, 20, 144, 218,
            "Makes lists what a machine makes; tooltips name the mod"),
        new Change("items-sieve-1", CrateScreen.ITEMS, 2, 60, 88, 132,
            "Sieve kinds, with an orange ? where no machine is named"),
        new Change("items-loot-4", CrateScreen.ITEMS, 0, 18, 356, 222,
            "Drops by name, the best column outlined in blue, a scroll bar, whole block names"),
        new Change("items-loot-tools-6", CrateScreen.ITEMS, 2, 20, 352, 218,
            "Brewing has one row per potion, click its ingredients; a potion searches JEI; the anvil, composter and fuel"),
        new Change("items-history-1", CrateScreen.ITEMS, 0, 0, 38, 18,
            "Back and forward moved up beside the search"));

    private static final int ORANGE = 0xFFFF8A00;
    private static SignOffs signOffs;
    /** Whether the loot table stands over the page, which hides the boxes of what is under it. */
    static boolean tabled;

    private static boolean shown(Change c, int page) {
        return c.page() == page && !signOffs().accepted(c.id())
            && !(tabled && page == CrateScreen.ITEMS && c.y() >= 18 && !c.id().startsWith("items-loot"));
    }

    private Changes() {}

    private static SignOffs signOffs() {
        if (signOffs == null) signOffs = new SignOffs(FMLPaths.CONFIGDIR.get());
        return signOffs;
    }

    static boolean open(int page) {
        return ALL.stream().anyMatch(c -> c.page() == page && !signOffs().accepted(c.id()));
    }

    static void dot(GuiGraphics graphics, int x, int y) {
        graphics.fill(x + 1, y, x + 4, y + 5, ORANGE);
        graphics.fill(x, y + 1, x + 5, y + 4, ORANGE);
    }

    static void render(GuiGraphics graphics, Font font, int page, int left, int top, int mouseX, int mouseY) {
        graphics.pose().pushPose();
        graphics.pose().translate(0, 0, 300);
        for (Change c : ALL) {
            if (!shown(c, page)) continue;
            int x = left + c.x(), y = top + c.y(), right = x + c.width() - 1, bottom = y + c.height() - 1;
            for (int i = x; i <= right; i += 6) {
                graphics.fill(i, y, Math.min(i + 3, right + 1), y + 1, ORANGE);
                graphics.fill(i, bottom, Math.min(i + 3, right + 1), bottom + 1, ORANGE);
            }
            for (int i = y; i <= bottom; i += 6) {
                graphics.fill(x, i, x + 1, Math.min(i + 3, bottom + 1), ORANGE);
                graphics.fill(right, i, right + 1, Math.min(i + 3, bottom + 1), ORANGE);
            }
            boolean over = tick(c, left, top, mouseX, mouseY);
            graphics.fill(right - 5, y - 5, right + 6, y + 6, over ? 0xFFFFFFFF : ORANGE);
            graphics.drawString(font, "✔", right - 3, y - 3, over ? 0xB05800 : 0xFFFFFF, false);
            if (over) {
                graphics.renderComponentTooltip(font, List.of(Component.literal("Changed. Click to sign off"),
                    Component.literal(c.note()).withColor(0x999999)), mouseX, mouseY);
            }
        }
        graphics.pose().popPose();
    }

    private static boolean tick(Change c, int left, int top, double mouseX, double mouseY) {
        int x = left + c.x() + c.width() - 1, y = top + c.y();
        return mouseX >= x - 5 && mouseX < x + 6 && mouseY >= y - 5 && mouseY < y + 6;
    }

    /** Signs off the change whose tick was clicked. */
    static boolean clicked(int page, int left, int top, double mouseX, double mouseY) {
        for (Change c : ALL) {
            if (shown(c, page) && tick(c, left, top, mouseX, mouseY)) {
                signOffs().accept(c.id());
                return true;
            }
        }
        return false;
    }
}
