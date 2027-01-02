package dev.packforge.creator.client;

import net.minecraft.world.item.ItemStack;
import dev.packforge.creator.CrateMenu;
import dev.packforge.creator.CratePackets;
import dev.packforge.creator.Gear;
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
import net.minecraft.client.gui.screens.inventory.InventoryScreen;
import net.minecraft.client.renderer.Rect2i;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.world.entity.player.Inventory;
import net.minecraft.world.inventory.Slot;
import net.neoforged.fml.ModList;
import net.neoforged.neoforge.network.PacketDistributor;

import java.util.ArrayList;
import java.util.List;

/**
 * The crate's screen: a menu of pages on the left, a search across the top that keeps its text from page to page. The Crate page has
 * the stores, quest filling and crafting; the Groups page sorts items.
 */
public class CrateScreen extends AbstractContainerScreen<CrateMenu> {
    private static final ResourceLocation CHEST =
        ResourceLocation.withDefaultNamespace("textures/gui/container/generic_54.png");
    private static final int CHEST_WIDTH = 176, WORN = 40, PANEL = 140, HEADER = 18, NAV = 64, ENTRY = 20, CLEAR = 36;
    private static final int PANEL_X = CHEST_WIDTH + WORN;
    // the screen and its menu, which is drawn outside it, in GUI pixels
    private static final int ROOM_WIDTH = ItemsTab.WIDTH + 2 * 34, ROOM_HEIGHT = ItemsTab.HEIGHT;
    private static final String[] PAGES = {"Inventory", "Groups", "Gear", "Items", "Vanilla"};
    static final int INVENTORY = 0, GROUPS = 1, GEAR = 2, ITEMS = 3, VANILLA = 4;
    private static String pickedId = "";
    private static Kits.Mode mode = Kits.Mode.FINISH;
    private static int shown = INVENTORY;

    private final JeiSearch jei = new JeiSearch();
    private final ItemList every = new ItemList();
    /** What the player picked for the Inventory page's grid; until they do, creative shows every item. */
    private static Boolean everyItem;
    private AbstractWidget takeAllShown;
    private final List<AbstractWidget> crateWidgets = new ArrayList<>();
    private QuestList quests;
    private GroupTab groups;
    private GearTab gear;
    private ItemsTab items;
    private EditBox search;
    private Button pick, fill, book, next;

    public CrateScreen(CrateMenu menu, Inventory inventory, Component title) {
        super(menu, inventory, title);
        imageWidth = PANEL_X + PANEL;
        imageHeight = 240;
        titleLabelY = HEADER + 6;
        inventoryLabelY = imageHeight - 94;
    }

    /**
     * Keeps the player's GUI scale, as every other screen does, and lowers it only where the screen would not fit the
     * window. Their own scale comes back when the screen closes.
     */
    private void fit() {
        var window = minecraft.getWindow();
        int own = window.calculateScale(minecraft.options.guiScale().get(), minecraft.isEnforceUnicode());
        int most = Math.max(1, Math.min(window.getWidth() / ROOM_WIDTH, window.getHeight() / ROOM_HEIGHT));
        window.setGuiScale(Math.min(own, most));
        width = window.getGuiScaledWidth();
        height = window.getGuiScaledHeight();
    }

    @Override
    protected void init() {
        fit();
        // each page sets its own size when it is shown; the widgets are laid out at the size of the smaller ones
        imageWidth = PANEL_X + PANEL;
        imageHeight = 240;
        super.init();
        // every page starts at the same corner, where the largest one is centered, so that the menu does not move
        leftPos = (width - ItemsTab.WIDTH) / 2;
        topPos = (height - ItemsTab.HEIGHT) / 2;
        // leftPos stays the page's own edge; the page and the menu beside it are centered together
        leftPos += NAV / 2;
        if (quests == null) {
            quests = new QuestList(menu, font);
            groups = new GroupTab(font);
            gear = new GearTab(menu, font);
            items = new ItemsTab(font);
        }
        quests.place(leftPos + imageWidth - QuestList.WIDTH - 4, topPos + 41);
        crateWidgets.clear();
        int x = leftPos + PANEL_X + 6, width = PANEL - 12;

        String typed = search == null ? "" : search.getValue();
        search = crate(new EditBox(font, leftPos, topPos + 1, imageWidth, HEADER - 2,
            Component.literal("Search storage")));
        search.setHint(Component.literal("Search storage"));
        search.setValue(typed);
        search.setResponder(this::searched);
        every.search(typed);

        pick = crate(Button.builder(Component.empty(), b -> quests.show()).bounds(x, topPos + 22, width, 18).build());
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
            .tooltip(Tooltip.create(Component.literal("Empties the storage first. Needs cheats."))).build());
        crate(Button.builder(Component.literal("Clear"), b -> press(CrateMenu.CLEAR))
            .bounds(x + width / 2 + 1, topPos + 74, width / 2 - 1, 18).build());
        book = crate(Button.builder(Component.literal("In book"), b -> openBook())
            .bounds(x, topPos + 94, width / 2 - 1, 18)
            .tooltip(Tooltip.create(Component.literal("Show this quest in the quest book"))).build());
        next = crate(Button.builder(Component.literal("Next open"), b -> {
            CrateMenu.Entry found = quests.next(pickedId);
            if (found != null) pickedId = found.id();
        }).bounds(x + width / 2 + 1, topPos + 94, width / 2 - 1, 18).build());

        takeAllShown = crate(Button.builder(Component.literal("Take all shown"), b -> press(CrateMenu.TAKE_ALL))
            .bounds(x, topPos + 218, width, 18)
            .tooltip(Tooltip.create(Component.literal("Moves what is listed into your inventory"))).build());

        groups.place(leftPos, topPos).forEach(this::addRenderableWidget);
        groups.search.setResponder(text -> {
            groups.filter();
            jei.set(text);
        });
        gear.place(leftPos, topPos).forEach(this::addRenderableWidget);
        items.jei = jei;
        addRenderableWidget(items.place(leftPos, topPos));
        menu.search(typed);
        PacketDistributor.sendToServer(new CratePackets.Search(menu.containerId, typed));
        // the end of every page's search is left for the button that empties it, drawn as part of the bar
        for (int page = INVENTORY; page <= ITEMS; page++) searchOf(page).setWidth(imageWidth - CLEAR);
        items.search.setWidth(ItemsTab.WIDTH - CLEAR - ItemsTab.NAV);
        tab(shown);
    }

    private <T extends AbstractWidget> T crate(T widget) {
        crateWidgets.add(widget);
        return addRenderableWidget(widget);
    }

    /** The search box across the top of a page. Every page has its own, and they share one text. */
    private EditBox searchOf(int page) {
        return page == GROUPS ? groups.search : page == GEAR ? gear.search : page == ITEMS ? items.search : search;
    }

    private void tab(int next) {
        // setting a box's text reruns its search and turns it back to its first page, so only where it differs
        String typed = searchOf(shown).getValue();
        if (!searchOf(next).getValue().equals(typed)) searchOf(next).setValue(typed);
        shown = next;
        imageWidth = next == ITEMS ? ItemsTab.WIDTH : PANEL_X + PANEL;
        imageHeight = next == ITEMS ? ItemsTab.HEIGHT : 240;
        menu.hidden = next != INVENTORY;
        setFocused(null);
        crateWidgets.forEach(w -> w.visible = next == INVENTORY);
        groups.show(next == GROUPS);
        gear.show(next == GEAR);
        items.show(next == ITEMS);
        menu.browsing = browsing();
        search.setHint(Component.literal(menu.browsing ? "Search every item" : "Search storage"));
        takeAllShown.visible = next == INVENTORY && !menu.browsing;
        // JEI follows the search box that is in view; the other pages search their own lists
        if (next == INVENTORY || next == GROUPS) jei.set(next == GROUPS ? groups.search.getValue() : search.getValue());
    }

    private boolean browsing() { return everyItem != null ? everyItem : minecraft.player.isCreative(); }

    private void searched(String text) {
        every.search(text);
        menu.search(text);
        PacketDistributor.sendToServer(new CratePackets.Search(menu.containerId, text));
        jei.set(text);
    }

    private static final int EMPTY_X = 96, EMPTY_Y = 143, EMPTY_STEP = 25, EMPTY_WIDTH = 24, EMPTY_HIGH = 13;
    private static final String[] EMPTIES = {"Bar", "Bag", "All"};
    private static final String[] EMPTIES_MEAN = {"Destroys what is on the hotbar", "Destroys what is above the hotbar",
        "Destroys everything you have: hotbar, inventory, armor, off hand"};

    private int overEmpty(double mouseX, double mouseY) {
        double across = mouseX - leftPos - EMPTY_X, down = mouseY - topPos - EMPTY_Y;
        if (across < 0 || across >= 3 * EMPTY_STEP || down < 0 || down >= EMPTY_HIGH
                || across % EMPTY_STEP >= EMPTY_WIDTH) return -1;
        return (int) (across / EMPTY_STEP);
    }

    private boolean overSwitch(double mouseX, double mouseY) {
        double across = mouseX - leftPos - 6, down = mouseY - topPos - 19;
        return across >= 0 && across < 74 && down >= 0 && down < 16;
    }

    private void inventoryTips(GuiGraphics graphics, int mouseX, int mouseY) {
        int empty = overEmpty(mouseX, mouseY);
        ItemStack listed = menu.browsing ? every.at(mouseX, mouseY, leftPos, topPos) : ItemStack.EMPTY;
        if (empty >= 0) {
            graphics.renderTooltip(font, Component.literal(EMPTIES_MEAN[empty]), mouseX, mouseY);
        } else if (overSwitch(mouseX, mouseY)) {
            graphics.renderTooltip(font, Component.literal(menu.browsing
                ? "Every item of the game. Click for your storage" : "Your storage. Click for every item"),
                mouseX, mouseY);
        } else if (!listed.isEmpty() && menu.getCarried().isEmpty()) {
            graphics.renderComponentTooltip(font, getTooltipFromContainerItem(listed), mouseX, mouseY);
        }
    }

    /** The parts of the Inventory page that are not slots. */
    private boolean inventoryClicked(double mouseX, double mouseY, int button) {
        int empty = overEmpty(mouseX, mouseY);
        if (empty >= 0) {
            press(CrateMenu.EMPTY_BAR + empty);
            return true;
        }
        if (overSwitch(mouseX, mouseY)) {
            everyItem = !browsing();
            tab(INVENTORY);
            return true;
        }
        if (!menu.browsing || !every.over(mouseX, mouseY, leftPos, topPos)) return false;
        take(every.at(mouseX, mouseY, leftPos, topPos), button == 1 ? 1 : 0, button == 2 || hasShiftDown(), -1);
        return true;
    }

    /** Done here at once, for the cursor to follow the click, and on the server, which has the last word. */
    private void take(ItemStack listed, int button, boolean whole, int hotbar) {
        menu.take(listed, button, whole, hotbar);
        PacketDistributor.sendToServer(new CratePackets.Take(menu.containerId, listed, button, whole, hotbar));
    }

    private boolean overClear(double mouseX, double mouseY) {
        double across = mouseX - leftPos - imageWidth + CLEAR, down = mouseY - topPos - 1;
        return across >= 0 && across < CLEAR && down >= 0 && down < HEADER - 2;
    }

    /** "Clear", inside the end of the search bar: the bar's frame is carried on around it. */
    private void clearButton(GuiGraphics graphics, int mouseX, int mouseY) {
        int from = leftPos + imageWidth - CLEAR - 1, to = leftPos + imageWidth, y = topPos + 1;
        graphics.fill(from, y, to, y + HEADER - 2, searchOf(shown).isFocused() ? 0xFFFFFFFF : 0xFFA0A0A0);
        graphics.fill(from, y + 1, to - 1, y + HEADER - 3, 0xFF000000);
        boolean over = overClear(mouseX, mouseY);
        graphics.fill(from + 2, y + 2, to - 2, y + HEADER - 4, over ? 0xFF8034C4 : 0xFF6F6F6F);
        graphics.drawString(font, "Clear", from + 2 + (CLEAR - 3 - font.width("Clear")) / 2, y + 4,
            searchOf(shown).getValue().isEmpty() && !over ? 0xC0C0C0 : 0xFFFFFF, false);
    }

    /** The pages, listed down the left side. The one in view is light and runs into the page beside it. */
    private void menu(GuiGraphics graphics, int mouseX, int mouseY) {
        for (int i = 0; i < PAGES.length; i++) {
            boolean here = i == shown;
            int x = leftPos - NAV + (here ? 0 : 3), y = topPos + HEADER + i * (ENTRY + 2);
            boolean over = page(mouseX, mouseY) == i;
            graphics.fill(x, y, leftPos, y + ENTRY, 0xFF000000);
            graphics.fill(x + 1, y + 1, leftPos + (here ? 3 : -1), y + ENTRY - 1,
                here ? 0xFFC6C6C6 : over ? 0xFF6A6A6A : 0xFF4A4A4A);
            if (here) graphics.fill(x + 1, y + 1, x + 4, y + ENTRY - 1, 0xFF8034C4);
            graphics.drawString(font, PAGES[i], leftPos - NAV + 9, y + (ENTRY - 8) / 2, here ? 0x202020 : 0xC0C0C0, false);
            if (Changes.open(i)) Changes.dot(graphics, leftPos - 8, y + 2);
        }
    }

    /** The page whose menu entry is under the mouse, or -1. */
    private int page(double mouseX, double mouseY) {
        double down = mouseY - topPos - HEADER;
        if (mouseX < leftPos - NAV || mouseX >= leftPos || down < 0 || down >= PAGES.length * (ENTRY + 2)) return -1;
        return (int) (down / (ENTRY + 2));
    }

    /** Where the menu stands, for the item list to keep clear of. */
    public Rect2i menuArea() {
        return new Rect2i(leftPos - NAV, topPos + HEADER, NAV, PAGES.length * (ENTRY + 2));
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
        var window = minecraft.getWindow();
        window.setGuiScale(window.calculateScale(minecraft.options.guiScale().get(), minecraft.isEnforceUnicode()));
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
        boolean covered = quests.open || groups.list.open || items.mods.open;
        super.render(graphics, covered ? -1 : mouseX, covered ? -1 : mouseY, partial);
        clearButton(graphics, covered ? -1 : mouseX, covered ? -1 : mouseY);
        if (groups.list.open) {
            graphics.pose().pushPose();
            graphics.pose().translate(0, 0, 400);
            groups.list.render(graphics, font, mouseX, mouseY, partial);
            graphics.pose().popPose();
        } else if (quests.open) {
            graphics.pose().pushPose();
            graphics.pose().translate(0, 0, 400);
            quests.render(graphics, font, mouseX, mouseY, partial);
            graphics.pose().popPose();
        } else if (items.mods.open) {
            graphics.pose().pushPose();
            graphics.pose().translate(0, 0, 400);
            items.mods.render(graphics, font, mouseX, mouseY, partial);
            graphics.pose().popPose();
        } else {
            Changes.table = shown == ITEMS ? items.openTable() : null;
            Changes.render(graphics, font, shown, leftPos, topPos, mouseX, mouseY);
            if (shown == INVENTORY) {
                renderTooltip(graphics, mouseX, mouseY);
                inventoryTips(graphics, mouseX, mouseY);
            }
        }
    }

    @Override
    protected void renderBg(GuiGraphics graphics, float partial, int mouseX, int mouseY) {
        if (shown != INVENTORY) {
            if (shown == GROUPS) groups.render(graphics, mouseX, mouseY);
            else if (shown == GEAR) gear.render(graphics, mouseX, mouseY);
            else items.render(graphics, mouseX, mouseY);
            menu(graphics, mouseX, mouseY);
            return;
        }
        graphics.blit(CHEST, leftPos, topPos + HEADER, 0, 0, CHEST_WIDTH, 6 * 18 + 17);
        graphics.blit(CHEST, leftPos, topPos + HEADER + 6 * 18 + 17, 0, 126, CHEST_WIDTH, 96);
        panel(graphics, leftPos + CHEST_WIDTH, topPos + HEADER, WORN, imageHeight - HEADER);
        panel(graphics, leftPos + PANEL_X, topPos + HEADER, PANEL, imageHeight - HEADER);
        for (Slot slot : menu.slots) {
            if (slot.index >= CrateMenu.GRID && slot.index < CrateMenu.PLAYER || slot.index >= CrateMenu.WORN) {
                slot(graphics, leftPos + slot.x - 1, topPos + slot.y - 1);
            }
        }
        flat(graphics, font, leftPos + 6, topPos + 19, 74, menu.browsing ? "All items" : "Storage", mouseX, mouseY);
        if (menu.browsing) every.render(graphics, font, leftPos, topPos, mouseX, mouseY);
        graphics.drawString(font, "Empty", leftPos + 62, topPos + 146, 0x404040, false);
        for (int i = 0; i < 3; i++) {
            int x = leftPos + EMPTY_X + i * EMPTY_STEP, y = topPos + EMPTY_Y;
            graphics.fill(x, y, x + EMPTY_WIDTH, y + EMPTY_HIGH, 0xFF000000);
            graphics.fill(x + 1, y + 1, x + EMPTY_WIDTH - 1, y + EMPTY_HIGH - 1,
                overEmpty(mouseX, mouseY) == i ? 0xFF8034C4 : 0xFF6F6F6F);
            graphics.drawString(font, EMPTIES[i],
                x + (EMPTY_WIDTH - font.width(EMPTIES[i])) / 2, y + 3, 0xFFFFFF, false);
        }
        InventoryScreen.renderEntityInInventoryFollowsMouse(graphics, leftPos + CHEST_WIDTH + 3, topPos + 140,
            leftPos + PANEL_X - 3, topPos + 232, 30, 0.0625f, mouseX, mouseY, minecraft.player);
        menu(graphics, mouseX, mouseY);
        graphics.drawString(font, "v", leftPos + 284, topPos + 187, 0x404040, false);
        CrateMenu.Entry picked = quests.find(pickedId);
        if (picked != null && picked.state() != Progress.State.NONE) {
            String state = switch (picked.state()) {
                case DONE -> "✔ Completed";
                case OPEN -> "Open now";
                default -> "Locked";
            };
            graphics.drawString(font, state, leftPos + PANEL_X + 8, topPos + 43, QuestList.color(picked.state()),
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

    /** The game's own tooltip for what is in a slot, and the mod it comes from. */
    @Override
    protected List<Component> getTooltipFromContainerItem(ItemStack stack) {
        List<Component> lines = new ArrayList<>(super.getTooltipFromContainerItem(stack));
        lines.add(Tips.mod(stack));
        return lines;
    }

    @Override
    protected void renderLabels(GuiGraphics graphics, int mouseX, int mouseY) {
        if (shown != INVENTORY) return;
        graphics.drawString(font, playerInventoryTitle, inventoryLabelX, inventoryLabelY, 0x404040, false);
        String count = menu.search().isEmpty() ? menu.stored() + " stacks" : menu.listed() + " of " + menu.stored();
        if (menu.firstRow() > 0) count = "row " + (menu.firstRow() + 1) + ", " + count;
        if (menu.browsing) count = every.count() + " items";
        graphics.drawString(font, count, CHEST_WIDTH - 8 - font.width(count), titleLabelY, 0x404040, false);
        graphics.drawString(font, "Crafting", PANEL_X + 8, 118, 0x404040, false);
    }

    @Override
    public boolean mouseScrolled(double mouseX, double mouseY, double scrollX, double scrollY) {
        if (groups.list.open) {
            groups.list.scroll(scrollY);
            return true;
        }
        if (quests.open) {
            quests.scroll(scrollY);
            return true;
        }
        if (items.mods.open) {
            items.mods.scroll(scrollY);
            return true;
        }
        boolean over = mouseX >= leftPos && mouseY >= topPos + HEADER && mouseY < topPos + imageHeight;
        if (shown != INVENTORY && over && mouseX < leftPos + imageWidth) {
            if (shown == GROUPS) groups.scroll(mouseX, scrollY);
            else if (shown == GEAR) gear.scroll(mouseX, mouseY, scrollY);
            else items.scroll(mouseX, mouseY, scrollY);
            return true;
        }
        if (shown == INVENTORY && menu.browsing && every.over(mouseX, mouseY, leftPos, topPos)) {
            every.scroll(scrollY);
            return true;
        }
        if (shown == INVENTORY && !menu.browsing && over && mouseX < leftPos + CHEST_WIDTH
                && mouseY < topPos + HEADER + 6 * 18 + 17) {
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
        if (groups.list.open) {
            if (groups.list.search.isMouseOver(mouseX, mouseY)) {
                return groups.list.search.mouseClicked(mouseX, mouseY, button);
            }
            groups.listClicked(mouseX, mouseY);
            // the drop-down's search box takes the keys only while it is open
            setFocused(null);
            return true;
        }
        if (items.mods.open) {
            if (items.mods.search.isMouseOver(mouseX, mouseY)) {
                return items.mods.search.mouseClicked(mouseX, mouseY, button);
            }
            items.mods.clicked(mouseX, mouseY);
            if (!items.mods.open) setFocused(null);
            return true;
        }
        if (Changes.clicked(shown, leftPos, topPos, mouseX, mouseY)) return true;
        if (overClear(mouseX, mouseY)) {
            EditBox box = searchOf(shown);
            box.setValue("");
            // ready for the next search
            setFocused(box);
            box.setFocused(true);
            return true;
        }
        int clickedPage = page(mouseX, mouseY);
        if (clickedPage == VANILLA) {
            InventoryKey.openVanilla();
            return true;
        }
        if (clickedPage >= 0) {
            tab(clickedPage);
            return true;
        }
        // a click anywhere else lets go of a text box, so that the inventory key works again
        if (getFocused() instanceof EditBox box && !box.isMouseOver(mouseX, mouseY)) {
            box.setFocused(false);
            setFocused(null);
        }
        if (shown == GROUPS && groups.clicked(mouseX, mouseY)) return true;
        if (shown == GEAR && gear.clicked(mouseX, mouseY, button)) return true;
        if (shown == ITEMS && items.clicked(mouseX, mouseY, button)) {
            if (items.mods.open) {
                setFocused(items.mods.search);
                items.mods.search.setFocused(true);
            }
            return true;
        }
        // an empty hand on an empty armor or off hand slot asks what could go there
        if (shown == INVENTORY && menu.getCarried().isEmpty() && hoveredSlot != null
                && hoveredSlot.index >= CrateMenu.WORN && !hoveredSlot.hasItem()) {
            gear.choose(Gear.Place.values()[hoveredSlot.index == CrateMenu.OFF_HAND
                ? Gear.Place.OFF_HAND.ordinal() : hoveredSlot.index - CrateMenu.WORN]);
            tab(GEAR);
            return true;
        }
        if (shown == INVENTORY && inventoryClicked(mouseX, mouseY, button)) return true;
        boolean used = super.mouseClicked(mouseX, mouseY, button);
        // a drop-down just opened: type straight into its search. Set here, as the click gives the button the focus
        EditBox opened = quests.open ? quests.search : groups.list.open ? groups.list.search : null;
        if (opened != null) {
            setFocused(opened);
            opened.setFocused(true);
        }
        return used;
    }

    @Override
    public boolean mouseReleased(double mouseX, double mouseY, int button) {
        groups.released();
        items.released();
        return quests.open || groups.list.open || items.mods.open || super.mouseReleased(mouseX, mouseY, button);
    }

    @Override
    public boolean mouseDragged(double mouseX, double mouseY, int button, double dragX, double dragY) {
        if (shown == GROUPS && groups.dragged(mouseX, mouseY)) return true;
        if (shown == ITEMS && items.dragged(mouseY)) return true;
        return quests.open || groups.list.open || items.mods.open || super.mouseDragged(mouseX, mouseY, button, dragX, dragY);
    }

    @Override
    protected boolean hasClickedOutside(double mouseX, double mouseY, int left, int top, int button) {
        return shown == INVENTORY && page(mouseX, mouseY) < 0 && super.hasClickedOutside(mouseX, mouseY, left, top, button);
    }

    @Override
    public boolean keyPressed(int key, int scan, int modifiers) {
        if (groups.list.open) {
            if (key == 256) {
                groups.list.open = false;
                setFocused(null);
            } else {
                groups.list.search.keyPressed(key, scan, modifiers);
            }
            return true;
        }
        if (quests.open) {
            if (key == 256) { // Escape closes the list, not the crate
                quests.open = false;
                setFocused(null);
            } else {
                quests.search.keyPressed(key, scan, modifiers);
            }
            return true;
        }
        if (items.mods.open) {
            if (key == 256) {
                items.mods.open = false;
                setFocused(null);
            } else {
                items.mods.search.keyPressed(key, scan, modifiers);
            }
            return true;
        }
        // as in the creative menu, a number key puts the item pointed at on the hotbar
        if (shown == INVENTORY && menu.browsing && !(getFocused() instanceof EditBox box && box.isFocused())) {
            var window = minecraft.getWindow();
            ItemStack listed = every.at(
                minecraft.mouseHandler.xpos() * window.getGuiScaledWidth() / window.getScreenWidth(),
                minecraft.mouseHandler.ypos() * window.getGuiScaledHeight() / window.getScreenHeight(), leftPos, topPos);
            for (int i = 0; i < 9 && !listed.isEmpty(); i++) {
                if (!minecraft.options.keyHotbarSlots[i].matches(key, scan)) continue;
                take(listed, 0, true, i);
                return true;
            }
        }
        if (key != 256 && getFocused() instanceof EditBox box && box.isFocused()) {
            box.keyPressed(key, scan, modifiers);
            return true;
        }
        return super.keyPressed(key, scan, modifiers);
    }

    @Override
    public boolean charTyped(char typed, int modifiers) {
        if (groups.list.open) return groups.list.search.charTyped(typed, modifiers);
        if (items.mods.open) return items.mods.search.charTyped(typed, modifiers);
        return quests.open ? quests.search.charTyped(typed, modifiers) : super.charTyped(typed, modifiers);
    }
}
