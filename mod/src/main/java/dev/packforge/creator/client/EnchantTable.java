package dev.packforge.creator.client;

import dev.packforge.PackForge;
import dev.packforge.creator.Enchanting;
import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.Font;
import net.minecraft.client.gui.GuiGraphics;
import net.minecraft.network.chat.Component;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.Items;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.Blocks;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * What if: pick an item and the blocks around the table, and see what each of the three offers asks and may give.
 */
final class EnchantTable {
    private static final int LEFT = 170, ROW = 18, BLOCKS = 8, LINE = 13, LINES = 15;
    private static final String[] OFFERS = {"Top", "Middle", "Bottom"};

    private final List<ItemStack> items = new ArrayList<>(List.of(Items.DIAMOND_SWORD, Items.DIAMOND_PICKAXE,
        Items.DIAMOND_AXE, Items.DIAMOND_SHOVEL, Items.BOW, Items.CROSSBOW, Items.TRIDENT, Items.MACE,
        Items.FISHING_ROD, Items.DIAMOND_HELMET, Items.DIAMOND_CHESTPLATE, Items.DIAMOND_LEGGINGS,
        Items.DIAMOND_BOOTS, Items.BOOK).stream().map(ItemStack::new).toList());
    private final Map<Block, Integer> set = new LinkedHashMap<>(Map.of(Blocks.BOOKSHELF, 15));
    private List<Block> blocks;
    private Enchanting.Result result;
    private String failed;
    private int item, offer = 2, blockTop, top;

    /** Puts the item looked at before this among those to try. */
    void offer(ItemStack looked) {
        if (!looked.isEnchantable() || looked.is(Items.ENCHANTING_TABLE)) return;
        for (int i = 0; i < items.size(); i++) {
            if (items.get(i).is(looked.getItem())) {
                item = i;
                result = null;
                return;
            }
        }
        items.add(0, new ItemStack(looked.getItem()));
        item = 0;
        result = null;
    }

    private void work() {
        var player = Minecraft.getInstance().player;
        if (blocks == null) blocks = Enchanting.blocks(player.level(), player.blockPosition());
        if (result != null || failed != null) return;
        try {
            result = Enchanting.work(player, items.get(item), set);
        } catch (RuntimeException e) {
            PackForge.LOG.warn("[PACKFORGE] could not work out the enchanting table", e);
            failed = "Could not ask the table; see the log";
        }
    }

    private int placed() { return set.values().stream().mapToInt(i -> i).sum(); }

    void scroll(double mouseX, int by) {
        if (mouseX < left + LEFT) {
            int size = blocks == null ? 0 : blocks.size();
            blockTop = Math.max(0, Math.min(size - BLOCKS, blockTop + by));
        } else if (result != null) {
            top = Math.max(0, Math.min(result.offers().get(offer).chances().size() - LINES, top + by));
        }
    }

    private int left;

    void render(GuiGraphics graphics, Font font, int left, int y, int mouseX, int mouseY, List<Component> tip) {
        this.left = left;
        work();
        int x = left + 6;
        ItemStack stack = items.get(item);
        CrateScreen.flat(graphics, font, x, y + 28, 20, "<", mouseX, mouseY);
        CrateScreen.flat(graphics, font, x + LEFT - 30, y + 28, 20, ">", mouseX, mouseY);
        graphics.renderItem(stack, x + 24, y + 28);
        graphics.drawString(font, font.plainSubstrByWidth(stack.getHoverName().getString(), LEFT - 76), x + 44, y + 32,
            0x202020, false);
        graphics.drawString(font, "Around the table " + placed() + " of " + Enchanting.most(), x, y + 50, 0x8034C4, false);
        for (int i = blockTop; i < Math.min(blocks.size(), blockTop + BLOCKS); i++) {
            Block block = blocks.get(i);
            int line = y + 62 + (i - blockTop) * ROW;
            ItemStack shown = new ItemStack(block);
            graphics.renderItem(shown, x, line);
            graphics.drawString(font, font.plainSubstrByWidth(block.getName().getString(), LEFT - 82), x + 19, line + 5,
                0x202020, false);
            CrateScreen.flat(graphics, font, x + LEFT - 60, line, 16, "-", mouseX, mouseY);
            String count = String.valueOf(set.getOrDefault(block, 0));
            graphics.drawString(font, count, x + LEFT - 35 - font.width(count) / 2, line + 5, 0x202020, false);
            CrateScreen.flat(graphics, font, x + LEFT - 26, line, 16, "+", mouseX, mouseY);
            if (mouseX >= x && mouseX < x + LEFT - 62 && mouseY >= line && mouseY < line + ROW) {
                tip.add(block.getName());
            }
        }
        if (blocks.size() > BLOCKS) {
            graphics.drawString(font, "Scroll for more blocks", x, y + 62 + BLOCKS * ROW + 1, 0x707070, false);
        }
        if (failed != null) {
            graphics.drawString(font, failed, left + LEFT + 8, y + 32, 0x8A1C12, false);
            return;
        }
        int line = y + 62 + BLOCKS * ROW + 13;
        for (String fact : result.facts()) {
            if (line > y + SieveTable.HEIGHT - 10) break;
            graphics.drawString(font, fact, x, line, 0x404040, false);
            line += 10;
        }

        int right = left + LEFT + 8, width = SieveTable.WIDTH - LEFT - 14;
        var offers = result.offers();
        for (int i = 0; i < 3; i++) {
            int sx = right + i * (width / 3);
            var one = offers.get(i);
            CrateScreen.flat(graphics, font, sx, y + 28, width / 3 - 2, OFFERS[i] + " " + (one.high() == 0 ? "-"
                : one.low() == one.high() ? String.valueOf(one.high()) : one.low() + "-" + one.high()), mouseX, mouseY);
            if (i == offer) graphics.fill(sx, y + 43, sx + width / 3 - 2, y + 45, 0xFFB676F0);
        }
        var chances = offers.get(offer).chances();
        top = Math.max(0, Math.min(chances.size() - LINES, top));
        graphics.drawString(font, "May give", right, y + 50, 0x8034C4, false);
        graphics.drawString(font, "Level", right + width - 90, y + 50, 0x8034C4, false);
        graphics.drawString(font, "Chance", right + width - font.width("Chance"), y + 50, 0x8034C4, false);
        if (chances.isEmpty()) graphics.drawString(font, "Nothing", right, y + 64, 0x404040, false);
        for (int i = top; i < Math.min(chances.size(), top + LINES); i++) {
            var one = chances.get(i);
            int row = y + 62 + (i - top) * LINE;
            if (i % 2 == 1) graphics.fill(right - 2, row - 2, right + width, row + LINE - 2, 0x18000000);
            graphics.drawString(font, font.plainSubstrByWidth(one.name().getString(), width - 96), right, row, 0x202020,
                false);
            graphics.drawString(font, one.low() == one.high() ? String.valueOf(one.low()) : one.low() + "-" + one.high(),
                right + width - 90, row, 0x202020, false);
            String percent = one.percent() < 1 ? "<1%" : Math.round(one.percent()) + "%";
            graphics.drawString(font, percent, right + width - font.width(percent), row, 0x202020, false);
        }
        int foot = y + SieveTable.HEIGHT - 20;
        if (chances.size() > LINES) graphics.drawString(font, "Scroll for more", right, foot - 10, 0x707070, false);
        graphics.drawString(font, "Odds, not your next offer. Levels top to bottom.", right, foot, 0x707070, false);
    }

    void clicked(int left, int y, double mouseX, double mouseY) {
        int x = left + 6;
        if (over(mouseX, mouseY, x, y + 28, 20) || over(mouseX, mouseY, x + LEFT - 30, y + 28, 20)) {
            item = Math.floorMod(item + (mouseX < x + 20 ? -1 : 1), items.size());
            changed();
            return;
        }
        for (int i = blockTop; blocks != null && i < Math.min(blocks.size(), blockTop + BLOCKS); i++) {
            Block block = blocks.get(i);
            int line = y + 62 + (i - blockTop) * ROW, have = set.getOrDefault(block, 0);
            if (over(mouseX, mouseY, x + LEFT - 60, line, 16) && have > 0) {
                set.put(block, have - 1);
                changed();
            } else if (over(mouseX, mouseY, x + LEFT - 26, line, 16) && placed() < Enchanting.most()) {
                set.put(block, have + 1);
                changed();
            }
        }
        int right = left + LEFT + 8, width = SieveTable.WIDTH - LEFT - 14;
        for (int i = 0; i < 3; i++) {
            if (over(mouseX, mouseY, right + i * (width / 3), y + 28, width / 3 - 2)) {
                offer = i;
                top = 0;
            }
        }
    }

    private void changed() {
        result = null;
        failed = null;
        top = 0;
    }

    private static boolean over(double mouseX, double mouseY, int x, int y, int width) {
        return mouseX >= x && mouseX < x + width && mouseY >= y && mouseY < y + 16;
    }
}
