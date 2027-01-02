package dev.packforge.creator.client;

import dev.packforge.creator.CrateMenu;
import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.Font;
import net.minecraft.client.gui.GuiGraphics;
import net.minecraft.world.item.CreativeModeTabs;
import net.minecraft.world.item.ItemStack;

import java.util.List;

/** Every item the creative menu offers, variants included, in the place of the storage slots, searched and scrolled. */
final class ItemList {
    private static final int COLUMNS = 13, ROWS = 9, X = 8, Y = 36;

    private List<ItemStack> every = List.of(), found = List.of();
    private int row;

    void search(String text) {
        if (every.isEmpty()) {
            var client = Minecraft.getInstance();
            CreativeModeTabs.tryRebuildTabContents(client.level.enabledFeatures(),
                client.options.operatorItemsTab().get() && client.player.canUseGameMasterBlocks(),
                client.level.registryAccess());
            every = List.copyOf(CreativeModeTabs.searchTab().getDisplayItems());
        }
        String wanted = text.strip();
        found = every.stream().filter(s -> wanted.isEmpty() || CrateMenu.matches(s, wanted)).toList();
        row = 0;
    }

    int count() { return found.size(); }

    void scroll(double amount) {
        row = Math.max(0, Math.min(row - (int) Math.signum(amount), (found.size() + COLUMNS - 1) / COLUMNS - ROWS));
    }

    boolean over(double mouseX, double mouseY, int left, int top) {
        double across = mouseX - left - X + 1, down = mouseY - top - Y + 1;
        return across >= 0 && across < COLUMNS * 18 && down >= 0 && down < ROWS * 18;
    }

    /** The item under the mouse, empty where there is none. */
    ItemStack at(double mouseX, double mouseY, int left, int top) {
        if (!over(mouseX, mouseY, left, top)) return ItemStack.EMPTY;
        int at = (row + (int) ((mouseY - top - Y + 1) / 18)) * COLUMNS + (int) ((mouseX - left - X + 1) / 18);
        return at < found.size() ? found.get(at) : ItemStack.EMPTY;
    }

    void render(GuiGraphics graphics, Font font, int left, int top, int mouseX, int mouseY) {
        for (int i = 0; i < COLUMNS * ROWS; i++) {
            int x = left + X + i % COLUMNS * 18, y = top + Y + i / COLUMNS * 18, at = row * COLUMNS + i;
            if (at < found.size()) {
                graphics.renderItem(found.get(at), x, y);
                graphics.renderItemDecorations(font, found.get(at), x, y);
            }
            if (mouseX >= x - 1 && mouseX < x + 17 && mouseY >= y - 1 && mouseY < y + 17) {
                graphics.pose().pushPose();
                graphics.pose().translate(0, 0, 200);
                graphics.fill(x, y, x + 16, y + 16, 0x80FFFFFF);
                graphics.pose().popPose();
            }
        }
    }
}
