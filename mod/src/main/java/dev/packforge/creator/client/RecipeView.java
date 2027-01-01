package dev.packforge.creator.client;

import dev.packforge.creator.Recipes;
import net.minecraft.client.gui.Font;
import net.minecraft.client.gui.GuiGraphics;
import net.minecraft.network.chat.Component;
import net.minecraft.world.item.ItemStack;

import java.util.List;

/** One recipe laid out: three by three, an arrow, and what comes out. */
final class RecipeView {
    private static final int RESULT_X = 90;

    private RecipeView() {}

    static void render(GuiGraphics graphics, Font font, Recipes.Use recipe, int left, int top, int mouseX, int mouseY,
                       List<Component> tip) {
        for (int i = 0; i < Recipes.SLOTS; i++) {
            int x = left + i % 3 * 18, y = top + i / 3 * 18;
            CrateScreen.slot(graphics, x, y);
            item(graphics, font, turnOf(recipe.slots().get(i)), x, y, mouseX, mouseY, tip);
        }
        graphics.drawString(font, "->", left + 66, top + 23, 0x404040, false);
        CrateScreen.slot(graphics, left + RESULT_X, top + 18);
        item(graphics, font, recipe.result(), left + RESULT_X, top + 18, mouseX, mouseY, tip);
    }

    /** The item of the layout under the mouse, empty where there is none. */
    static ItemStack at(Recipes.Use recipe, int left, int top, double mouseX, double mouseY) {
        for (int i = 0; i < Recipes.SLOTS; i++) {
            if (over(mouseX, mouseY, left + i % 3 * 18, top + i / 3 * 18)) return turnOf(recipe.slots().get(i));
        }
        return over(mouseX, mouseY, left + RESULT_X, top + 18) ? recipe.result() : ItemStack.EMPTY;
    }

    /** Of the items that fit a slot, the one showing now: they take turns. */
    private static ItemStack turnOf(List<ItemStack> fits) {
        return fits.isEmpty() ? ItemStack.EMPTY : fits.get((int) (System.currentTimeMillis() / 1000 % fits.size()));
    }

    private static boolean over(double mouseX, double mouseY, int x, int y) {
        return mouseX >= x && mouseX < x + 18 && mouseY >= y && mouseY < y + 18;
    }

    private static void item(GuiGraphics graphics, Font font, ItemStack stack, int x, int y, int mouseX, int mouseY,
                             List<Component> tip) {
        if (stack.isEmpty()) return;
        graphics.renderItem(stack, x + 1, y + 1);
        graphics.renderItemDecorations(font, stack, x + 1, y + 1);
        if (over(mouseX, mouseY, x, y)) tip.add(stack.getHoverName());
    }
}
