package dev.packforge.creator.client;

import net.minecraft.world.item.crafting.RecipeHolder;
import java.util.stream.Stream;
import java.util.Collection;
import dev.packforge.creator.Machines;
import dev.packforge.creator.CrateMenu;
import dev.packforge.creator.CratePackets;
import dev.packforge.creator.RecipeChanges;
import dev.packforge.creator.Gear;
import dev.packforge.creator.Recipes;
import dev.packforge.creator.Removals;
import dev.packforge.creator.Uses;
import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.Font;
import net.minecraft.client.gui.GuiGraphics;
import net.minecraft.client.gui.components.EditBox;
import net.minecraft.core.component.DataComponents;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.world.item.BlockItem;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.Items;
import net.neoforged.fml.loading.FMLPaths;
import net.neoforged.neoforge.network.PacketDistributor;

import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.Set;
import java.util.stream.Collectors;

/**
 * Looking items up: which to list on the left, the list a page at a time, and for the chosen one its recipes, laid out
 * one at a time, and whether the pack is to lose it. As in JEI, a left click on any item shows how it is made and a
 * right click what it is used in.
 */
final class ItemsTab {
    private static final int COLUMNS = 6, ROWS = 10, LEFT = 90, MIDDLE = 208, WIDTH = 356, TABS = 7;
    private static final int GRID_Y = 24, PAGER_Y = 214;
    private static final int STEP_Y = 46, TABS_Y = 66, WAY_Y = 86, LAYOUT_Y = 106, FACTS_Y = 176;

    /** An item looked at, and which of its two lists of recipes. */
    private record Seen(Item item, boolean used) {}

    private static final List<Seen> history = new ArrayList<>();
    private static int here = -1;
    private static ItemStack chosen = ItemStack.EMPTY;
    private static boolean used;
    private static boolean flaggedOnly;
    private static final Set<String> modsChosen = new HashSet<>();
    /** The Combined page's chosen kind of recipe, or nothing for every item. */
    private static String kind = "";
    private static final int KINDS = 8, KIND_Y = 62, KIND = 16;

    private final Font font;
    private Removals removals = new Removals(FMLPaths.CONFIGDIR.get());
    /** On the Combined page the left column lists the kinds of recipe, and choosing one lists what it makes. */
    private final boolean combined;
    private List<Machines.Job> jobs = List.of();
    private int kindTop;
    private final List<ItemStack> all = BuiltInRegistries.ITEM.stream().filter(i -> i != Items.AIR)
        .map(ItemStack::new).toList();
    private List<ItemStack> found = all;
    private Recipes recipes = new Recipes(List.of(), List.of());
    private Uses uses = new Uses(List.of(), List.of(), List.of());
    private int x, y, page, tab, way;
    private boolean picking;
    final EditBox search;
    final ModPicker mods;

    ItemsTab(Font font, boolean combined) {
        this.combined = combined;
        this.font = font;
        search = new EditBox(font, 0, 0, WIDTH, 16, Component.literal("Search items"));
        search.setHint(Component.literal("Search items"));
        search.setResponder(text -> filter());
        mods = new ModPicker(font,
            all.stream().collect(Collectors.groupingBy(s -> id(s).getNamespace(), Collectors.counting())),
            modsChosen, this::filter);
    }

    EditBox place(int x, int y) {
        this.x = x;
        this.y = y;
        search.setX(x);
        search.setY(y + 1);
        mods.place(x + LEFT, y + 18);
        filter();
        read();
        return search;
    }

    void show(boolean visible) {
        search.visible = visible;
        picking = false;
        mods.open = false;
        if (!visible) return;
        // the other of the two pages may have changed what is flagged, chosen or ticked
        removals = new Removals(FMLPaths.CONFIGDIR.get());
        if (combined) {
            jobs = new Machines(FMLPaths.CONFIGDIR.get())
                .jobs(recipeList(), Minecraft.getInstance().level.registryAccess());
        }
        refilter();
        read();
    }

    /** Lists again without turning back to the first page. */
    private void refilter() {
        int kept = page;
        filter();
        page = Math.min(kept, pages() - 1);
    }

    private static Collection<RecipeHolder<?>> recipeList() {
        var client = Minecraft.getInstance();
        var server = client.getSingleplayerServer();
        return server != null ? RecipeChanges.originals(server) : client.level.getRecipeManager().getRecipes();
    }

    private Machines.Job job() {
        return combined ? jobs.stream().filter(j -> j.type().equals(kind)).findFirst().orElse(null) : null;
    }

    private static String kindName(String type) {
        return capital(type.equals("minecraft:campfire_cooking") ? "campfire"
            : ResourceLocation.parse(type).getPath().replace('_', ' '));
    }

    /** Every item, or the chosen kind's machines and then what it makes. A substitute may be any item. */
    private List<ItemStack> listed() {
        Machines.Job job = job();
        if (job == null || picking) return all;
        return Stream.concat(job.machines().stream(), job.results().stream())
            .map(ItemStack::getItem).distinct().map(ItemStack::new).toList();
    }

    private static ResourceLocation id(ItemStack stack) { return BuiltInRegistries.ITEM.getKey(stack.getItem()); }

    private void filter() {
        String wanted = search.getValue().strip().toLowerCase(Locale.ROOT);
        found = listed().stream()
            .filter(s -> !flaggedOnly || removals.flagged(id(s).toString()))
            .filter(s -> modsChosen.isEmpty() || modsChosen.contains(id(s).getNamespace()))
            .filter(s -> wanted.isEmpty() || CrateMenu.matches(s, wanted))
            .toList();
        page = 0;
    }

    private int pages() { return Math.max(1, (found.size() + COLUMNS * ROWS - 1) / (COLUMNS * ROWS)); }

    private void turn(int by) { page = Math.floorMod(page + by, pages()); }

    /** Looks at an item, and remembers it for the way back. */
    void open(ItemStack stack, boolean uses) {
        Seen next = new Seen(stack.getItem(), uses);
        if (here < 0 || !history.get(here).equals(next)) {
            history.subList(here + 1, history.size()).clear();
            history.add(next);
            here = history.size() - 1;
        }
        show(next);
    }

    private void step(int by) {
        int to = here + by;
        if (to < 0 || to >= history.size()) return;
        here = to;
        show(history.get(here));
    }

    private void show(Seen seen) {
        chosen = new ItemStack(seen.item());
        used = seen.used();
        tab = 0;
        way = 0;
        read();
    }

    /** Reads the chosen item's recipes: the packs' own, so that the plan shows even while it is applied. */
    private void read() {
        if (chosen.isEmpty()) return;
        var client = Minecraft.getInstance();
        Set<Item> removed = removals.all().keySet().stream()
            .map(key -> BuiltInRegistries.ITEM.get(ResourceLocation.parse(key))).collect(Collectors.toSet());
        recipes = Recipes.of(chosen.getItem(), recipeList(), client.level.registryAccess(), removed);
        uses = Uses.of(chosen);
    }

    private List<Recipes.Use> list() { return used ? recipes.uses() : recipes.makes(); }

    /** What the listed recipes are made in, one of each. */
    private List<ItemStack> machines() {
        List<ItemStack> out = new ArrayList<>();
        for (var recipe : list()) {
            if (out.stream().noneMatch(m -> m.is(recipe.machine().getItem()))) out.add(recipe.machine());
        }
        return out.stream().limit(TABS).toList();
    }

    private List<Recipes.Use> ways() {
        var machines = machines();
        if (machines.isEmpty()) return List.of();
        Item machine = machines.get(Math.min(tab, machines.size() - 1)).getItem();
        return list().stream().filter(r -> r.machine().is(machine)).toList();
    }

    /** Of the items that fit a slot, the one showing now: they take turns. */
    private static ItemStack turnOf(List<ItemStack> fits) {
        return fits.isEmpty() ? ItemStack.EMPTY : fits.get((int) (System.currentTimeMillis() / 1000 % fits.size()));
    }

    void render(GuiGraphics graphics, int mouseX, int mouseY) {
        CrateScreen.panel(graphics, x, y + 18, LEFT, 222);
        CrateScreen.panel(graphics, x + LEFT, y + 18, MIDDLE - LEFT, 222);
        CrateScreen.panel(graphics, x + MIDDLE, y + 18, WIDTH - MIDDLE, 222);
        List<Component> tip = new ArrayList<>();

        if (combined) {
            kinds(graphics, mouseX, mouseY, tip);
        } else {
        CrateScreen.flat(graphics, font, x + 6, y + 24, LEFT - 12, (flaggedOnly ? "" : "> ") + "All items", mouseX, mouseY);
        CrateScreen.flat(graphics, font, x + 6, y + 42, LEFT - 12,
            (flaggedOnly ? "> " : "") + "To remove " + removals.all().size(), mouseX, mouseY);
        CrateScreen.flat(graphics, font, x + 6, y + 68, LEFT - 12, font.plainSubstrByWidth(mods.label(), LEFT - 16), mouseX, mouseY);
        graphics.drawString(font, found.size() + (found.size() == 1 ? " item" : " items"), x + 8, y + 90, 0x666666, false);
        }
        boolean applied = RecipeChanges.applied();
        CrateScreen.flat(graphics, font, x + 6, y + 198, LEFT - 12, applied ? "Apply again" : "Apply to game",
            mouseX, mouseY);
        if (applied) CrateScreen.flat(graphics, font, x + 6, y + 218, LEFT - 12, "Undo", mouseX, mouseY);
        if (button(mouseX, mouseY, x + 6, y + 198, LEFT - 12)) {
            tip.add(Component.literal("Takes the flagged items out of the recipes, in game and as files in "
                + "config/packforge/export/recipes"));
        }
        if (picking && !combined) {
            int line = y + 110;
            for (var part : font.split(Component.literal("Click the item to use instead of "
                    + chosen.getHoverName().getString()), LEFT - 14)) {
                graphics.drawString(font, part, x + 8, line, 0x8034C4, false);
                line += 10;
            }
        }

        for (int i = 0; i < COLUMNS * ROWS; i++) {
            int sx = x + LEFT + 5 + i % COLUMNS * 18, sy = y + GRID_Y + i / COLUMNS * 18, at = page * COLUMNS * ROWS + i;
            CrateScreen.slot(graphics, sx, sy);
            if (at >= found.size()) continue;
            ItemStack stack = found.get(at);
            if (stack.is(chosen.getItem())) graphics.fill(sx + 1, sy + 1, sx + 17, sy + 17, 0xFFB676F0);
            else if (removals.flagged(id(stack).toString())) graphics.fill(sx + 1, sy + 1, sx + 17, sy + 17, 0xFFC0504A);
            else if (machine(stack)) graphics.fill(sx + 1, sy + 1, sx + 17, sy + 17, 0xFF6F9FD8);
            graphics.renderItem(stack, sx + 1, sy + 1);
            if (over(mouseX, mouseY, sx, sy)) tip.add(stack.getHoverName());
        }
        int left = x + LEFT + 5, right = x + MIDDLE - 5;
        CrateScreen.flat(graphics, font, left, y + PAGER_Y, 20, "<", mouseX, mouseY);
        CrateScreen.flat(graphics, font, right - 20, y + PAGER_Y, 20, ">", mouseX, mouseY);
        String text = (page + 1) + " of " + pages();
        graphics.drawString(font, text, (left + right - font.width(text)) / 2, y + PAGER_Y + 4, 0x404040, false);

        details(graphics, mouseX, mouseY, tip);
        if (!tip.isEmpty()) {
            graphics.renderTooltip(font, tip.stream().flatMap(c -> font.split(c, 190).stream()).toList(), mouseX, mouseY);
        }
    }

    /** Whether the item is one of the chosen kind's machines. */
    private boolean machine(ItemStack stack) {
        Machines.Job job = job();
        return job != null && !picking && job.machines().stream().anyMatch(m -> m.is(stack.getItem()));
    }

    private void kinds(GuiGraphics graphics, int mouseX, int mouseY, List<Component> tip) {
        CrateScreen.flat(graphics, font, x + 6, y + 24, LEFT - 12,
            font.plainSubstrByWidth(mods.label(), LEFT - 16), mouseX, mouseY);
        CrateScreen.flat(graphics, font, x + 6, y + 42, LEFT - 12,
            (flaggedOnly ? "> " : "") + "To remove " + removals.all().size(), mouseX, mouseY);
        kindTop = Math.max(0, Math.min(kindTop, jobs.size() + 1 - KINDS));
        for (int i = 0; i < KINDS && kindTop + i <= jobs.size(); i++) {
            var job = kindTop + i == 0 ? null : jobs.get(kindTop + i - 1);
            String type = job == null ? "" : job.type(), name = job == null ? "Every item" : kindName(type);
            int line = y + KIND_Y + i * KIND;
            boolean over = mouseX >= x + 4 && mouseX < x + LEFT - 4 && mouseY >= line && mouseY < line + KIND;
            boolean here = type.equals(kind);
            if (here || over) graphics.fill(x + 4, line, x + LEFT - 4, line + KIND, here ? 0xFFB676F0 : 0xFF8034C4);
            if (job != null && !job.machines().isEmpty()) graphics.renderItem(job.machines().get(0), x + 5, line);
            graphics.drawString(font, font.plainSubstrByWidth(name, LEFT - 27), x + (job == null ? 8 : 22), line + 4,
                over && !here ? 0xFFFFFF : 0x202020, false);
            if (over && job != null) {
                tip.add(Component.literal(name));
                tip.add(Component.literal("Makes " + job.results().size()).withColor(0x999999));
            }
        }
        if (picking) graphics.drawString(font, "Pick substitute", x + 7, y + 191, 0x8034C4, false);
    }

    /** A click on the Combined page's left column. */
    private boolean kindClicked(double mouseX, double mouseY) {
        if (button(mouseX, mouseY, x + 6, y + 24, LEFT - 12)) {
            mods.show();
            return true;
        }
        if (button(mouseX, mouseY, x + 6, y + 42, LEFT - 12)) {
            flaggedOnly = !flaggedOnly;
            filter();
            return true;
        }
        int at = kindTop + (int) Math.floor((mouseY - y - KIND_Y) / KIND);
        if (mouseX >= x + LEFT || mouseY < y + KIND_Y || mouseY >= y + KIND_Y + KINDS * KIND || at > jobs.size()) {
            return false;
        }
        String picked = at == 0 ? "" : jobs.get(at - 1).type();
        // a second click on the chosen kind turns it off
        kind = picked.equals(kind) ? "" : picked;
        picking = false;
        filter();
        // choosing a kind shows its first machine
        Machines.Job job = job();
        if (job != null && !job.machines().isEmpty()) open(job.machines().get(0), false);
        return true;
    }

    private void details(GuiGraphics graphics, int mouseX, int mouseY, List<Component> tip) {
        int left = x + MIDDLE + 7, right = x + WIDTH - 7;
        if (chosen.isEmpty()) {
            graphics.drawString(font, "Click an item", left, y + 24, 0x404040, false);
            graphics.drawString(font, "Left: how it is made", left, y + 40, 0x666666, false);
            graphics.drawString(font, "Right: what uses it", left, y + 50, 0x666666, false);
            return;
        }
        text(graphics, chosen.getHoverName().getString(), left, right, y + 24, 0x202020);
        text(graphics, id(chosen).toString(), left, right, y + 34, 0x6A2A9E);
        List<String> facts = facts();
        if (mouseX >= left && mouseX < right && mouseY >= y + 24 && mouseY < y + 44) {
            tip.add(chosen.getHoverName());
            facts.forEach(f -> tip.add(Component.literal(f).withColor(0xAAAAAA)));
        }

        CrateScreen.flat(graphics, font, left, y + STEP_Y, 18, "<-", mouseX, mouseY);
        CrateScreen.flat(graphics, font, left + 20, y + STEP_Y, 18, "->", mouseX, mouseY);
        CrateScreen.flat(graphics, font, left + 42, y + STEP_Y, 45,
            "Made " + recipes.makes().size(), mouseX, mouseY);
        CrateScreen.flat(graphics, font, left + 89, y + STEP_Y, 45,
            "Used " + recipes.uses().size(), mouseX, mouseY);
        // a purple line under the list in view
        int shownAt = left + (used ? 89 : 42);
        graphics.fill(shownAt, y + STEP_Y + 16, shownAt + 45, y + STEP_Y + 18, 0xFF8034C4);

        var machines = machines();
        var ways = ways();
        if (ways.isEmpty()) {
            graphics.drawString(font, used ? "No recipe uses it" : "No recipe makes it", left, y + TABS_Y + 4,
                0x404040, false);
        } else {
            for (int i = 0; i < machines.size(); i++) {
                int sx = left + i * 19;
                CrateScreen.slot(graphics, sx, y + TABS_Y);
                if (i == tab) graphics.fill(sx + 1, y + TABS_Y + 1, sx + 17, y + TABS_Y + 17, 0xFFB676F0);
                graphics.renderItem(machines.get(i), sx + 1, y + TABS_Y + 1);
                if (over(mouseX, mouseY, sx, y + TABS_Y)) {
                    tip.add(machines.get(i).getHoverName());
                    tip.add(Component.literal("Right-click to look this up").withColor(0x999999));
                }
            }
            way = Math.floorMod(way, ways.size());
            var recipe = ways.get(way);
            CrateScreen.flat(graphics, font, left, y + WAY_Y, 20, "<", mouseX, mouseY);
            CrateScreen.flat(graphics, font, right - 20, y + WAY_Y, 20, ">", mouseX, mouseY);
            String count = (way + 1) + " of " + ways.size();
            graphics.drawString(font, count, (left + right - font.width(count)) / 2, y + WAY_Y + 4, 0x404040, false);

            for (int i = 0; i < Recipes.SLOTS; i++) {
                int sx = left + i % 3 * 18, sy = y + LAYOUT_Y + i / 3 * 18;
                CrateScreen.slot(graphics, sx, sy);
                item(graphics, turnOf(recipe.slots().get(i)), sx, sy, mouseX, mouseY, tip);
            }
            graphics.drawString(font, "->", left + 66, y + LAYOUT_Y + 23, 0x404040, false);
            CrateScreen.slot(graphics, left + 90, y + LAYOUT_Y + 18);
            item(graphics, recipe.result(), left + 90, y + LAYOUT_Y + 18, mouseX, mouseY, tip);
            graphics.drawString(font, recipe.shape().isEmpty() ? capital(recipe.kind()) : recipe.shape(), left,
                y + LAYOUT_Y + 58, 0x666666, false);
            if (used && recipe.breaks()) {
                graphics.drawString(font, "Would break", right - font.width("Would break"), y + LAYOUT_Y + 58,
                    0x8A1C12, false);
            }
        }

        String key = id(chosen).toString();
        boolean flagged = removals.flagged(key);
        int line = y + FACTS_Y, end = y + (flagged ? 186 : 217);
        for (var part : font.split(Component.literal(String.join(", ", facts)), right - left)) {
            if (line + 9 > end) break;
            graphics.drawString(font, part, left, line, 0x404040, false);
            line += 10;
        }
        if (!flagged) {
            CrateScreen.flat(graphics, font, left, y + 218, right - left, "Flag for removal", mouseX, mouseY);
            return;
        }
        String instead = removals.substitute(key);
        long breaking = recipes.uses().stream().filter(Recipes.Use::breaks).count();
        graphics.drawString(font, breaking == 0 ? "Flagged: no recipe breaks" : "Flagged: breaks " + breaking, left,
            y + 188, 0x8A1C12, false);
        CrateScreen.flat(graphics, font, left, y + 199, right - left, instead.isEmpty() ? "Choose a substitute"
            : "Use " + new ItemStack(BuiltInRegistries.ITEM.get(ResourceLocation.parse(instead))).getHoverName()
                .getString(), mouseX, mouseY);
        CrateScreen.flat(graphics, font, left, y + 218, right - left, "Keep this item", mouseX, mouseY);
    }

    private static String capital(String text) {
        return text.isEmpty() ? text : Character.toUpperCase(text.charAt(0)) + text.substring(1);
    }

    private void item(GuiGraphics graphics, ItemStack stack, int sx, int sy, int mouseX, int mouseY,
                      List<Component> tip) {
        if (stack.isEmpty()) return;
        graphics.renderItem(stack, sx + 1, sy + 1);
        graphics.renderItemDecorations(font, stack, sx + 1, sy + 1);
        if (over(mouseX, mouseY, sx, sy)) tip.add(stack.getHoverName());
    }

    /** What the item is and does, in a few lines. */
    private List<String> facts() {
        List<String> out = new ArrayList<>();
        if (combined) {
            jobs.stream().filter(j -> j.machines().stream().anyMatch(m -> m.is(chosen.getItem())))
                .forEach(j -> out.add("Does " + kindName(j.type()).toLowerCase(Locale.ROOT)));
        }
        var slot = Minecraft.getInstance().player.getEquipmentSlotForItem(chosen);
        Gear.stats(chosen, slot).forEach((stat, value) -> {
            if (out.size() < 4 && !stat.equals("Enchantability") && !stat.endsWith(" x")) {
                out.add(GearTab.SHORT.getOrDefault(stat, stat) + " " + GearTab.number(value));
            }
        });
        if (!uses.digs().isEmpty()) {
            out.add("Digs " + String.join(", ", uses.digs()) + (uses.tiers().isEmpty() ? "" : ", " + uses.tier() + " tier"));
        }
        var food = chosen.get(DataComponents.FOOD);
        if (food != null) out.add("Food: " + food.nutrition() + " hunger");
        int burn = chosen.getBurnTime(null);
        if (burn > 0) out.add("Fuel: smelts " + GearTab.number(burn / 200.0));
        if (chosen.getItem() instanceof BlockItem) out.add("Places a block");
        if (chosen.getMaxStackSize() > 1) out.add("Stacks to " + chosen.getMaxStackSize());
        return out.stream().limit(5).toList();
    }

    private int text(GuiGraphics graphics, String text, int left, int right, int line, int color) {
        graphics.drawString(font, font.plainSubstrByWidth(text, right - left), left, line, color, false);
        return line + 10;
    }

    private static boolean over(double mouseX, double mouseY, int x, int y) {
        return mouseX >= x && mouseX < x + 18 && mouseY >= y && mouseY < y + 18;
    }

    private static boolean button(double mouseX, double mouseY, int x, int y, int width) {
        return mouseX >= x && mouseX < x + width && mouseY >= y && mouseY < y + 16;
    }

    boolean clicked(double mouseX, double mouseY, int button) {
        if (combined && mouseX < x + LEFT && mouseY < y + 198) return kindClicked(mouseX, mouseY);
        if (button(mouseX, mouseY, x + 6, y + 24, LEFT - 12) || button(mouseX, mouseY, x + 6, y + 42, LEFT - 12)) {
            flaggedOnly = mouseY >= y + 42;
            filter();
            return true;
        }
        if (button(mouseX, mouseY, x + 6, y + 68, LEFT - 12)) {
            mods.show();
            return true;
        }
        if (button(mouseX, mouseY, x + 6, y + 198, LEFT - 12)
                || RecipeChanges.applied() && button(mouseX, mouseY, x + 6, y + 218, LEFT - 12)) {
            PacketDistributor.sendToServer(new CratePackets.Apply(mouseY < y + 218));
            return true;
        }
        int left = x + LEFT + 5, right = x + MIDDLE - 5;
        if (button(mouseX, mouseY, left, y + PAGER_Y, 20)) { turn(-1); return true; }
        if (button(mouseX, mouseY, right - 20, y + PAGER_Y, 20)) { turn(1); return true; }
        int column = (int) Math.floor((mouseX - left) / 18), row = (int) Math.floor((mouseY - y - GRID_Y) / 18);
        if (column >= 0 && column < COLUMNS && row >= 0 && row < ROWS) {
            int at = page * COLUMNS * ROWS + row * COLUMNS + column;
            if (at >= found.size()) return true;
            ItemStack picked = found.get(at);
            if (!picking) {
                open(picked, button == 1);
                // what the chosen kind makes opens on that kind's recipes
                Machines.Job job = job();
                var tabs = machines();
                for (int i = 0; job != null && !used && i < tabs.size(); i++) {
                    Item tabbed = tabs.get(i).getItem();
                    if (job.machines().stream().anyMatch(m -> m.is(tabbed))) tab = i;
                }
            } else if (!picked.is(chosen.getItem())) {
                removals.flag(id(chosen).toString(), id(picked).toString());
                read();
            }
            if (picking && combined) {
                picking = false;
                filter();
            }
            picking = false;
            return true;
        }
        return !chosen.isEmpty() && detailClicked(mouseX, mouseY, button);
    }

    private boolean detailClicked(double mouseX, double mouseY, int button) {
        int left = x + MIDDLE + 7, right = x + WIDTH - 7;
        if (mouseX < left || mouseX >= right) return false;
        if (button(mouseX, mouseY, left, y + STEP_Y, 18)) { step(-1); return true; }
        if (button(mouseX, mouseY, left + 20, y + STEP_Y, 18)) { step(1); return true; }
        if (button(mouseX, mouseY, left + 42, y + STEP_Y, 45)) { open(chosen, false); return true; }
        if (button(mouseX, mouseY, left + 89, y + STEP_Y, 45)) { open(chosen, true); return true; }
        var machines = machines();
        for (int i = 0; i < machines.size(); i++) {
            if (!over(mouseX, mouseY, left + i * 19, y + TABS_Y)) continue;
            if (button == 1) {
                open(machines.get(i), false);
            } else {
                tab = i;
                way = 0;
            }
            return true;
        }
        var ways = ways();
        if (!ways.isEmpty()) {
            if (button(mouseX, mouseY, left, y + WAY_Y, 20)) { way--; return true; }
            if (button(mouseX, mouseY, right - 20, y + WAY_Y, 20)) { way++; return true; }
            var recipe = ways.get(Math.floorMod(way, ways.size()));
            for (int i = 0; i < Recipes.SLOTS; i++) {
                ItemStack in = turnOf(recipe.slots().get(i));
                if (!in.isEmpty() && over(mouseX, mouseY, left + i % 3 * 18, y + LAYOUT_Y + i / 3 * 18)) {
                    open(in, button == 1);
                    return true;
                }
            }
            if (!recipe.result().isEmpty() && over(mouseX, mouseY, left + 90, y + LAYOUT_Y + 18)) {
                open(recipe.result(), button == 1);
                return true;
            }
        }
        String key = id(chosen).toString();
        if (mouseY >= y + 218 && mouseY < y + 234) {
            if (removals.flagged(key)) removals.keep(key);
            else removals.flag(key, "");
        } else if (removals.flagged(key) && mouseY >= y + 199 && mouseY < y + 215) {
            picking = true;
            if (combined) filter();
            return true;
        } else {
            return false;
        }
        picking = false;
        read();
        if (flaggedOnly) filter();
        return true;
    }

    void scroll(double mouseX, double amount) {
        int step = -(int) Math.signum(amount);
        if (step == 0) return;
        if (mouseX >= x + MIDDLE) way += step;
        else if (mouseX >= x + LEFT) turn(step);
        else if (combined) kindTop += step;
    }
}
