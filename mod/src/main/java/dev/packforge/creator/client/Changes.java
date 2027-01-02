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
    private record Change(String id, int page, int x, int y, int width, int height, String note, String kind) {
        Change(String id, int page, int x, int y, int width, int height, String note) {
            this(id, page, x, y, width, height, note, "");
        }
    }

    /** A change to one kind's table: boxed while that table is open, and marked in the list of kinds until then. */
    private static Change kind(String id, String type, String note) {
        return new Change(id, CrateScreen.ITEMS, 0, 18, ItemsTab.WIDTH, ItemsTab.HEIGHT - 18, note, type);
    }

    private static final List<Change> ALL = List.of(
        new Change("gear-takeoff-1", CrateScreen.GEAR, 2, 248, 96, 48,
            "Take off is centered and works for what is in the hand; Take off all is new"),
        new Change("gear-gives-1", CrateScreen.GEAR, 276, 20, 162, 276,
            "What each modifier does, under the stats; Unbreaking and Sharpness now show in the numbers"),
        new Change("gear-pages-1", CrateScreen.GEAR, 102, 20, 168, 148,
            "Items come a page at a time; clicking what you are wearing or holding takes it off"),
        new Change("gear-explain-1", CrateScreen.GEAR, 102, 168, 168, 130,
            "Point at a modifier to read what it does; what cannot go together is greyed out"),
        new Change("gear-beacon-1", CrateScreen.GEAR, 20, 217, 60, 40,
            "Beacon effects: click to switch one on, again for II; the totals follow"),
        new Change("gear-mines-1", CrateScreen.GEAR, 276, 120, 162, 60,
            "With a tool in hand, click Digs to see every block it gets and does not"),
        new Change("quests-page-1", CrateScreen.QUESTS, 0, 18, ItemsTab.WIDTH, ItemsTab.HEIGHT - 18,
            "New page: add quests, give them chapters and order, and see which cannot be done from the start"),
        kind("kind-reclaiming-1", "create_reclamation:reclaiming",
            "What the Reclaimer gives back, on average, before the machine's own loss"),
        kind("kind-crushing-1", "create:crushing", "Everything Create's wheels give, with how much on average"),
        new Change("search-shared-1", CrateScreen.GROUPS, 0, 0, ItemsTab.WIDTH, 18,
            "The search keeps what you typed when you change pages"),
        new Change("search-clear-2", CrateScreen.INVENTORY, ItemsTab.WIDTH - 37, 0, 37, 18,
            "Clear is inside the search bar; X now only means close"),
        new Change("inventory-all-items-1", CrateScreen.INVENTORY, 0, 18, 246, 186,
            "Storage or every item; take from it as from the creative menu"),
        new Change("inventory-empty-1", CrateScreen.INVENTORY, 93, 204, 114, 15,
            "Empty the hotbar, the inventory, or everything you have"),
        new Change("items-bigger-1", CrateScreen.ITEMS, 0, 18, ItemsTab.WIDTH, ItemsTab.HEIGHT - 18,
            "A bigger page; the list of kinds is alphabetical; kinds to look at are marked orange"),
        kind("kind-anvil-1", "minecraft:anvil", "What mends what, and what the anvil does with any item"),
        kind("kind-brewing-3", "minecraft:brewing", "One row for each potion; click the ingredients to see them all"),
        kind("kind-enchanting-1", "minecraft:enchanting",
            "What if: pick the item and the blocks, and see each offer's levels and odds"),
        kind("kind-fuel-1", "minecraft:fuel", "What burns, by how many items it smelts"),
        kind("kind-grindstone-1", "minecraft:grindstone", "Repair two into one, or take enchantments off"),
        kind("kind-loom-1", "minecraft:loom", "Each banner pattern and what it takes, shown in black"),
        kind("kind-cartography-1", "minecraft:cartography", "Zoom, copy and lock a map"),
        kind("kind-stripping-1", "minecraft:stripping", "What an axe strips; pick any axe to see it too"),
        kind("kind-waxing-1", "minecraft:waxing", "What honeycomb waxes"),
        kind("kind-scraping-1", "minecraft:scraping", "What an axe scrapes: wax and weathering"),
        kind("kind-trading-1", "packforge:trading", "What villagers offer, by job and level"),
        kind("kind-loot-1", "packforge:loot", "Where things drop from; hover for the chest or mob"),
        kind("kind-tool-action-1", "silentgear:tool_action", "What Silent Gear's hammer and knife make"),
        new Change("items-history-1", CrateScreen.ITEMS, 0, 0, 38, 18,
            "Back and forward moved up beside the search"));

    private static final int ORANGE = 0xFFFF8A00;
    private static SignOffs signOffs;
    /** The kind whose table stands over the page, which hides the boxes of what is under it; null with none. */
    static String table;

    private static boolean shown(Change c, int page) {
        if (c.page() != page || signOffs().accepted(c.id())) return false;
        if (!c.kind().isEmpty()) return c.kind().equals(table);
        return table == null || page != CrateScreen.ITEMS || c.y() < 18;
    }

    private Changes() {}

    private static SignOffs signOffs() {
        if (signOffs == null) signOffs = new SignOffs(FMLPaths.CONFIGDIR.get());
        return signOffs;
    }

    static boolean openKind(String type) {
        return ALL.stream().anyMatch(c -> c.kind().equals(type) && !signOffs().accepted(c.id()));
    }

    static void outline(GuiGraphics graphics, int x, int y, int right, int bottom) {
        for (int i = x; i <= right; i += 6) {
            graphics.fill(i, y, Math.min(i + 3, right + 1), y + 1, ORANGE);
            graphics.fill(i, bottom, Math.min(i + 3, right + 1), bottom + 1, ORANGE);
        }
        for (int i = y; i <= bottom; i += 6) {
            graphics.fill(x, i, x + 1, Math.min(i + 3, bottom + 1), ORANGE);
            graphics.fill(right, i, right + 1, Math.min(i + 3, bottom + 1), ORANGE);
        }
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
            outline(graphics, x, y, right, bottom);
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
