package dev.packforge.creator.client;

import dev.packforge.creator.CrateMenu;
import dev.packforge.creator.CratePackets;
import dev.packforge.creator.Kits;
import net.minecraft.client.gui.GuiGraphics;
import net.minecraft.client.gui.components.Button;
import net.minecraft.client.gui.components.CycleButton;
import net.minecraft.client.gui.components.EditBox;
import net.minecraft.client.gui.components.Tooltip;
import net.minecraft.client.gui.screens.inventory.AbstractContainerScreen;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.world.entity.player.Inventory;
import net.minecraft.world.inventory.Slot;
import net.neoforged.neoforge.network.PacketDistributor;

import java.util.List;
import java.util.Locale;

/** The crate's six scrolling rows, with a panel for the quest list, filling, clearing and crafting. */
public class CrateScreen extends AbstractContainerScreen<CrateMenu> {
    private static final ResourceLocation CHEST =
        ResourceLocation.withDefaultNamespace("textures/gui/container/generic_54.png");
    private static final int CHEST_WIDTH = 176, PANEL = 112, LINE = 12, LINES = 15;
    private static String pickedId = "";
    private static Kits.Mode mode = Kits.Mode.FINISH;

    private Button pick, fill;
    private EditBox search;
    private boolean picking;
    private int top;

    public CrateScreen(CrateMenu menu, Inventory inventory, Component title) {
        super(menu, inventory, title);
        imageWidth = CHEST_WIDTH + PANEL;
        imageHeight = 222;
        inventoryLabelY = imageHeight - 94;
    }

    @Override
    protected void init() {
        super.init();
        int x = leftPos + CHEST_WIDTH + 6, width = PANEL - 12;
        pick = addRenderableWidget(Button.builder(label(), b -> {
            picking = true;
            search.setValue("");
            top = 0;
        }).bounds(x, topPos + 6, width, 18).build());
        addRenderableWidget(CycleButton.<Kits.Mode>builder(m -> Component.literal(switch (m) {
                case FINISH -> "Finish quest";
                case CRAFT -> "Craft quest";
                case CATCH_UP -> "Catch up";
            }))
            .withValues(Kits.Mode.values()).withInitialValue(mode).displayOnlyValue()
            .withTooltip(m -> Tooltip.create(Component.literal(switch (m) {
                case FINISH -> "The items the quest asks for";
                case CRAFT -> "Raw materials and machines to make them";
                case CATCH_UP -> "What earlier quests asked for, plus raw materials for this one";
            })))
            .create(x, topPos + 28, width, 18, Component.literal("Fill"), (button, value) -> mode = value));
        fill = addRenderableWidget(Button.builder(Component.literal("Fill"), b -> PacketDistributor.sendToServer(
                new CratePackets.Fill(menu.containerId, pickedId, mode.ordinal())))
            .bounds(x, topPos + 50, width / 2 - 1, 18)
            .tooltip(Tooltip.create(Component.literal("Empties the crate first"))).build());
        addRenderableWidget(Button.builder(Component.literal("Clear"), b -> press(CrateMenu.CLEAR))
            .bounds(x + width / 2 + 1, topPos + 50, width / 2 - 1, 18).build());
        search = new EditBox(font, leftPos + 8, topPos + 8, imageWidth - 16, 16, Component.literal("Search"));
        search.setHint(Component.literal("Search quests"));
        search.setResponder(text -> top = 0);
        search.setFocused(true);
        fill.active = entry() != null;
    }

    private void press(int button) {
        minecraft.gameMode.handleInventoryButtonClick(menu.containerId, button);
    }

    private CrateMenu.Entry entry() {
        return menu.entries.stream().filter(e -> e.id().equals(pickedId)).findFirst().orElse(null);
    }

    private Component label() {
        CrateMenu.Entry picked = entry();
        if (picked == null) return Component.literal("Pick a quest...");
        return Component.literal(font.plainSubstrByWidth(picked.title().getString(), PANEL - 24));
    }

    private List<CrateMenu.Entry> matches() {
        String wanted = search.getValue().toLowerCase(Locale.ROOT);
        return menu.entries.stream()
            .filter(e -> (e.chapter() + " " + e.title().getString()).toLowerCase(Locale.ROOT).contains(wanted))
            .toList();
    }

    @Override
    public void render(GuiGraphics graphics, int mouseX, int mouseY, float partial) {
        // while the list is open, nothing under it reacts to the mouse
        super.render(graphics, picking ? -1 : mouseX, picking ? -1 : mouseY, partial);
        if (!picking) {
            renderTooltip(graphics, mouseX, mouseY);
            return;
        }
        graphics.pose().pushPose();
        graphics.pose().translate(0, 0, 400);
        panel(graphics, leftPos, topPos, imageWidth, imageHeight);
        search.render(graphics, mouseX, mouseY, partial);
        List<CrateMenu.Entry> found = matches();
        for (int i = 0; i < LINES && top + i < found.size(); i++) {
            CrateMenu.Entry e = found.get(top + i);
            int y = topPos + 30 + i * LINE;
            boolean over = mouseX >= leftPos + 6 && mouseX < leftPos + imageWidth - 6 && mouseY >= y && mouseY < y + LINE;
            if (over) graphics.fill(leftPos + 6, y, leftPos + imageWidth - 6, y + LINE, 0xFF8034C4);
            String line = e.chapter() + " > " + e.title().getString();
            graphics.drawString(font, font.plainSubstrByWidth(line, imageWidth - 20), leftPos + 10, y + 2,
                over ? 0xFFFFFF : 0x202020, false);
        }
        if (found.isEmpty()) {
            graphics.drawString(font, menu.entries.isEmpty() ? "No quests or kits in this pack" : "Nothing matches",
                leftPos + 10, topPos + 32, 0x202020, false);
        }
        graphics.pose().popPose();
    }

    @Override
    protected void renderBg(GuiGraphics graphics, float partial, int mouseX, int mouseY) {
        graphics.blit(CHEST, leftPos, topPos, 0, 0, CHEST_WIDTH, 6 * 18 + 17);
        graphics.blit(CHEST, leftPos, topPos + 6 * 18 + 17, 0, 126, CHEST_WIDTH, 96);
        panel(graphics, leftPos + CHEST_WIDTH, topPos, PANEL, imageHeight);
        for (Slot slot : menu.slots) {
            if (slot.index >= CrateMenu.GRID && slot.index < CrateMenu.PLAYER) {
                slot(graphics, leftPos + slot.x - 1, topPos + slot.y - 1);
            }
        }
        graphics.drawString(font, "v", leftPos + 229, topPos + 145, 0x404040, false);
    }

    private static void panel(GuiGraphics graphics, int x, int y, int width, int height) {
        graphics.fill(x, y, x + width, y + height, 0xFF000000);
        graphics.fill(x + 1, y + 1, x + width - 1, y + height - 1, 0xFFFFFFFF);
        graphics.fill(x + 3, y + 3, x + width - 1, y + height - 1, 0xFF555555);
        graphics.fill(x + 3, y + 3, x + width - 3, y + height - 3, 0xFFC6C6C6);
    }

    private static void slot(GuiGraphics graphics, int x, int y) {
        graphics.fill(x, y, x + 18, y + 18, 0xFFFFFFFF);
        graphics.fill(x, y, x + 17, y + 17, 0xFF373737);
        graphics.fill(x + 1, y + 1, x + 17, y + 17, 0xFF8B8B8B);
    }

    @Override
    protected void renderLabels(GuiGraphics graphics, int mouseX, int mouseY) {
        graphics.drawString(font, title, titleLabelX, titleLabelY, 0x404040, false);
        graphics.drawString(font, playerInventoryTitle, inventoryLabelX, inventoryLabelY, 0x404040, false);
        String count = menu.stored() + (menu.stored() == 1 ? " stack" : " stacks");
        if (menu.firstRow() > 0) count = "row " + (menu.firstRow() + 1) + ", " + count;
        graphics.drawString(font, count, CHEST_WIDTH - 8 - font.width(count), titleLabelY, 0x404040, false);
        graphics.drawString(font, "Crafting", CHEST_WIDTH + 8, 76, 0x404040, false);
        graphics.drawString(font, "JEI + fills it", CHEST_WIDTH + 8, 184, 0x606060, false);
    }

    @Override
    public boolean mouseScrolled(double mouseX, double mouseY, double scrollX, double scrollY) {
        int step = scrollY > 0 ? -1 : 1;
        if (picking) {
            top = Math.max(0, Math.min(top + step * 3, matches().size() - LINES));
            return true;
        }
        if (mouseX >= leftPos && mouseX < leftPos + CHEST_WIDTH && mouseY < topPos + 6 * 18 + 17) {
            int row = Math.max(0, Math.min(CrateMenu.ROWS, menu.firstRow() + step));
            press(CrateMenu.SCROLL + row);
            return true;
        }
        return super.mouseScrolled(mouseX, mouseY, scrollX, scrollY);
    }

    @Override
    public boolean mouseClicked(double mouseX, double mouseY, int button) {
        if (!picking) return super.mouseClicked(mouseX, mouseY, button);
        List<CrateMenu.Entry> found = matches();
        int line = (int) ((mouseY - topPos - 30) / LINE);
        if (mouseY >= topPos + 30 && line < LINES && top + line < found.size()
                && mouseX >= leftPos + 6 && mouseX < leftPos + imageWidth - 6) {
            pickedId = found.get(top + line).id();
            pick.setMessage(label());
            fill.active = true;
            picking = false;
        } else if (mouseX < leftPos || mouseX >= leftPos + imageWidth || mouseY < topPos || mouseY >= topPos + imageHeight) {
            picking = false;
        } else {
            search.mouseClicked(mouseX, mouseY, button);
        }
        return true;
    }

    @Override
    public boolean mouseReleased(double mouseX, double mouseY, int button) {
        return picking || super.mouseReleased(mouseX, mouseY, button);
    }

    @Override
    public boolean mouseDragged(double mouseX, double mouseY, int button, double dragX, double dragY) {
        return picking || super.mouseDragged(mouseX, mouseY, button, dragX, dragY);
    }

    @Override
    public boolean keyPressed(int key, int scan, int modifiers) {
        if (!picking) return super.keyPressed(key, scan, modifiers);
        if (key == 256) picking = false; // Escape closes the list, not the crate
        else search.keyPressed(key, scan, modifiers);
        return true;
    }

    @Override
    public boolean charTyped(char typed, int modifiers) {
        return picking ? search.charTyped(typed, modifiers) : super.charTyped(typed, modifiers);
    }
}
