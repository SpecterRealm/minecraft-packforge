package dev.packforge.creator.client;

import dev.packforge.creator.CrateMenu;
import dev.packforge.creator.CratePackets;
import dev.packforge.creator.Kits;
import dev.packforge.creator.Progress;
import net.minecraft.client.gui.Font;
import net.minecraft.client.gui.GuiGraphics;
import net.minecraft.client.gui.components.AbstractWidget;
import net.minecraft.client.gui.components.Button;
import net.minecraft.client.gui.components.CycleButton;
import net.minecraft.client.gui.components.EditBox;
import net.minecraft.client.gui.components.Tooltip;
import net.minecraft.client.gui.screens.inventory.AbstractContainerScreen;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.world.entity.player.Inventory;
import net.minecraft.world.inventory.Slot;
import net.neoforged.fml.ModList;
import net.neoforged.neoforge.network.PacketDistributor;

import java.util.ArrayList;
import java.util.List;

/** The crate's screen. The Crate tab has the stores, quest filling and crafting; the Groups tab sorts items. */
public class CrateScreen extends AbstractContainerScreen<CrateMenu> {
    private static final ResourceLocation CHEST =
        ResourceLocation.withDefaultNamespace("textures/gui/container/generic_54.png");
    private static final int CHEST_WIDTH = 176, PANEL = 140, HEADER = 18;
    private static String pickedId = "";
    private static Kits.Mode mode = Kits.Mode.FINISH;
    private static boolean grouping;

    private final JeiSearch jei = new JeiSearch();
    private final List<AbstractWidget> crateWidgets = new ArrayList<>();
    private QuestList quests;
    private GroupTab groups;
    private EditBox search;
    private Button pick, fill, book, next, crateTab, groupTab;

    public CrateScreen(CrateMenu menu, Inventory inventory, Component title) {
        super(menu, inventory, title);
        imageWidth = CHEST_WIDTH + PANEL;
        imageHeight = 240;
        titleLabelY = HEADER + 6;
        inventoryLabelY = imageHeight - 94;
    }

    @Override
    protected void init() {
        super.init();
        if (quests == null) {
            quests = new QuestList(menu, font);
            groups = new GroupTab(font);
        }
        quests.place(leftPos, topPos, imageWidth, imageHeight);
        crateWidgets.clear();
        int x = leftPos + CHEST_WIDTH + 6, width = PANEL - 12;

        crateTab = addRenderableWidget(Button.builder(Component.literal("Crate"), b -> tab(false))
            .bounds(leftPos, topPos, 50, HEADER).build());
        groupTab = addRenderableWidget(Button.builder(Component.literal("Groups"), b -> tab(true))
            .bounds(leftPos + 52, topPos, 50, HEADER).build());
        String typed = search == null ? "" : search.getValue();
        search = addRenderableWidget(new EditBox(font, leftPos + 106, topPos + 1, imageWidth - 108, HEADER - 2,
            Component.literal("Search")));
        search.setHint(Component.literal("Search (@mod), JEI follows"));
        search.setValue(typed);
        search.setResponder(this::searched);

        pick = crate(Button.builder(Component.empty(), b -> {
            quests.show();
            setFocused(quests.search);
            quests.search.setFocused(true);
        }).bounds(x, topPos + 22, width, 18).build());
        crate(CycleButton.<Kits.Mode>builder(m -> Component.literal(switch (m) {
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
            .create(x, topPos + 54, width, 18, Component.literal("Fill"), (button, value) -> mode = value));
        fill = crate(Button.builder(Component.literal("Fill"), b -> PacketDistributor.sendToServer(
                new CratePackets.Fill(menu.containerId, pickedId, mode.ordinal())))
            .bounds(x, topPos + 74, width / 2 - 1, 18)
            .tooltip(Tooltip.create(Component.literal("Empties the crate first. Needs cheats."))).build());
        crate(Button.builder(Component.literal("Clear"), b -> press(CrateMenu.CLEAR))
            .bounds(x + width / 2 + 1, topPos + 74, width / 2 - 1, 18).build());
        book = crate(Button.builder(Component.literal("In book"), b -> openBook())
            .bounds(x, topPos + 94, width / 2 - 1, 18)
            .tooltip(Tooltip.create(Component.literal("Show this quest in the quest book"))).build());
        next = crate(Button.builder(Component.literal("Next open"), b -> {
            CrateMenu.Entry found = quests.next(pickedId);
            if (found != null) pickedId = found.id();
        }).bounds(x + width / 2 + 1, topPos + 94, width / 2 - 1, 18).build());

        groups.place(leftPos, topPos).forEach(this::addRenderableWidget);
        tab(grouping);
        searched(typed);
    }

    private <T extends AbstractWidget> T crate(T widget) {
        crateWidgets.add(widget);
        return addRenderableWidget(widget);
    }

    private void tab(boolean groupsTab) {
        grouping = groupsTab;
        menu.hidden = groupsTab;
        crateWidgets.forEach(w -> w.visible = !groupsTab);
        groups.show(groupsTab);
        crateTab.active = groupsTab;
        groupTab.active = !groupsTab;
    }

    private void searched(String text) {
        menu.search(text);
        PacketDistributor.sendToServer(new CratePackets.Search(menu.containerId, text));
        groups.search(text);
        jei.set(text);
    }

    private void press(int button) {
        minecraft.gameMode.handleInventoryButtonClick(menu.containerId, button);
    }

    private void openBook() {
        try {
            long id = Long.parseUnsignedLong(pickedId, 16);
            var file = Class.forName("dev.ftb.mods.ftbquests.client.ClientQuestFile");
            minecraft.player.closeContainer();
            file.getMethod("openBookToQuestObject", long.class).invoke(null, id);
        } catch (ReflectiveOperationException | NumberFormatException e) {
            dev.packforge.PackForge.LOG.warn("[PACKFORGE] could not open the quest book", e);
        }
    }

    @Override
    public void removed() {
        jei.restore();
        super.removed();
    }

    @Override
    public void containerTick() {
        CrateMenu.Entry picked = quests.find(pickedId);
        pick.setMessage(Component.literal(picked == null ? "Pick a quest..."
            : font.plainSubstrByWidth(picked.title().getString(), PANEL - 24)));
        fill.active = picked != null;
        book.active = picked != null && ModList.get().isLoaded("ftbquests") && pickedId.matches("[0-9A-F]{16}");
        next.active = quests.next(pickedId) != null;
    }

    @Override
    public void render(GuiGraphics graphics, int mouseX, int mouseY, float partial) {
        // while the quest list is open, nothing under it reacts to the mouse
        super.render(graphics, quests.open ? -1 : mouseX, quests.open ? -1 : mouseY, partial);
        if (quests.open) {
            graphics.pose().pushPose();
            graphics.pose().translate(0, 0, 400);
            quests.render(graphics, font, mouseX, mouseY, partial);
            graphics.pose().popPose();
        } else if (!grouping) {
            renderTooltip(graphics, mouseX, mouseY);
        }
    }

    @Override
    protected void renderBg(GuiGraphics graphics, float partial, int mouseX, int mouseY) {
        if (grouping) {
            groups.render(graphics, mouseX, mouseY);
            return;
        }
        graphics.blit(CHEST, leftPos, topPos + HEADER, 0, 0, CHEST_WIDTH, 6 * 18 + 17);
        graphics.blit(CHEST, leftPos, topPos + HEADER + 6 * 18 + 17, 0, 126, CHEST_WIDTH, 96);
        panel(graphics, leftPos + CHEST_WIDTH, topPos + HEADER, PANEL, imageHeight - HEADER);
        for (Slot slot : menu.slots) {
            if (slot.index >= CrateMenu.GRID && slot.index < CrateMenu.PLAYER) {
                slot(graphics, leftPos + slot.x - 1, topPos + slot.y - 1);
            }
        }
        graphics.drawString(font, "v", leftPos + 244, topPos + 187, 0x404040, false);
        CrateMenu.Entry picked = quests.find(pickedId);
        if (picked != null && picked.state() != Progress.State.NONE) {
            String state = switch (picked.state()) {
                case DONE -> "✔ Completed";
                case OPEN -> "Open now";
                default -> "Locked";
            };
            graphics.drawString(font, state, leftPos + CHEST_WIDTH + 8, topPos + 43, QuestList.color(picked.state()),
                false);
        }
    }

    static void panel(GuiGraphics graphics, int x, int y, int width, int height) {
        graphics.fill(x, y, x + width, y + height, 0xFF000000);
        graphics.fill(x + 1, y + 1, x + width - 1, y + height - 1, 0xFFFFFFFF);
        graphics.fill(x + 3, y + 3, x + width - 1, y + height - 1, 0xFF555555);
        graphics.fill(x + 3, y + 3, x + width - 3, y + height - 3, 0xFFC6C6C6);
    }

    static void slot(GuiGraphics graphics, int x, int y) {
        graphics.fill(x, y, x + 18, y + 18, 0xFFFFFFFF);
        graphics.fill(x, y, x + 17, y + 17, 0xFF373737);
        graphics.fill(x + 1, y + 1, x + 17, y + 17, 0xFF8B8B8B);
    }

    /** A button drawn by hand, for the layer over the screen. */
    static void flat(GuiGraphics graphics, Font font, int x, int y, int width, String text, int mouseX, int mouseY) {
        boolean over = mouseX >= x && mouseX < x + width && mouseY >= y && mouseY < y + 16;
        graphics.fill(x, y, x + width, y + 16, 0xFF000000);
        graphics.fill(x + 1, y + 1, x + width - 1, y + 15, over ? 0xFF8034C4 : 0xFF6F6F6F);
        String fits = font.plainSubstrByWidth(text, width - 6);
        graphics.drawString(font, fits, x + (width - font.width(fits)) / 2, y + 4, 0xFFFFFF, false);
    }

    @Override
    protected void renderLabels(GuiGraphics graphics, int mouseX, int mouseY) {
        if (grouping) return;
        graphics.drawString(font, "Creator Kit Crate", titleLabelX, titleLabelY, 0x404040, false);
        graphics.drawString(font, playerInventoryTitle, inventoryLabelX, inventoryLabelY, 0x404040, false);
        String count = menu.search().isEmpty() ? menu.stored() + " stacks" : menu.listed() + " of " + menu.stored();
        if (menu.firstRow() > 0) count = "row " + (menu.firstRow() + 1) + ", " + count;
        graphics.drawString(font, count, CHEST_WIDTH - 8 - font.width(count), titleLabelY, 0x404040, false);
        graphics.drawString(font, "Crafting", CHEST_WIDTH + 8, 118, 0x404040, false);
        graphics.drawString(font, "JEI + fills it", CHEST_WIDTH + 8, 224, 0x606060, false);
    }

    @Override
    public boolean mouseScrolled(double mouseX, double mouseY, double scrollX, double scrollY) {
        if (quests.open) {
            quests.scroll(scrollY);
            return true;
        }
        boolean over = mouseX >= leftPos && mouseY >= topPos + HEADER && mouseY < topPos + imageHeight;
        if (grouping && over && mouseX < leftPos + imageWidth) {
            groups.scroll(mouseX, scrollY);
            return true;
        }
        if (!grouping && over && mouseX < leftPos + CHEST_WIDTH && mouseY < topPos + HEADER + 6 * 18 + 17) {
            int row = menu.firstRow() - (int) Math.signum(scrollY);
            press(CrateMenu.SCROLL + Math.max(0, Math.min(CrateMenu.ROWS, row)));
            return true;
        }
        return super.mouseScrolled(mouseX, mouseY, scrollX, scrollY);
    }

    @Override
    public boolean mouseClicked(double mouseX, double mouseY, int button) {
        if (quests.open) {
            if (quests.search.isMouseOver(mouseX, mouseY)) return quests.search.mouseClicked(mouseX, mouseY, button);
            String picked = quests.clicked(mouseX, mouseY, button);
            if (picked != null) pickedId = picked;
            if (!quests.open) setFocused(null);
            return true;
        }
        // a click anywhere else lets go of a text box, so that the inventory key works again
        if (getFocused() instanceof EditBox box && !box.isMouseOver(mouseX, mouseY)) {
            box.setFocused(false);
            setFocused(null);
        }
        if (grouping && groups.clicked(mouseX, mouseY)) return true;
        return super.mouseClicked(mouseX, mouseY, button);
    }

    @Override
    public boolean mouseReleased(double mouseX, double mouseY, int button) {
        return quests.open || super.mouseReleased(mouseX, mouseY, button);
    }

    @Override
    public boolean mouseDragged(double mouseX, double mouseY, int button, double dragX, double dragY) {
        return quests.open || super.mouseDragged(mouseX, mouseY, button, dragX, dragY);
    }

    @Override
    protected boolean hasClickedOutside(double mouseX, double mouseY, int left, int top, int button) {
        return !grouping && super.hasClickedOutside(mouseX, mouseY, left, top, button);
    }

    @Override
    public boolean keyPressed(int key, int scan, int modifiers) {
        if (quests.open) {
            if (key == 256) { // Escape closes the list, not the crate
                quests.open = false;
                setFocused(null);
            } else {
                quests.search.keyPressed(key, scan, modifiers);
            }
            return true;
        }
        if (key != 256 && getFocused() instanceof EditBox box && box.isFocused()) {
            box.keyPressed(key, scan, modifiers);
            return true;
        }
        return super.keyPressed(key, scan, modifiers);
    }

    @Override
    public boolean charTyped(char typed, int modifiers) {
        return quests.open ? quests.search.charTyped(typed, modifiers) : super.charTyped(typed, modifiers);
    }
}
