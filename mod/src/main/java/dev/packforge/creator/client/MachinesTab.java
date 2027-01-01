package dev.packforge.creator.client;

import dev.packforge.creator.CrateMenu;
import dev.packforge.creator.Machines;
import dev.packforge.creator.RecipeChanges;
import dev.packforge.creator.Recipes;
import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.Font;
import net.minecraft.client.gui.GuiGraphics;
import net.minecraft.client.gui.components.EditBox;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.Items;
import net.minecraft.world.item.crafting.Recipe;
import net.minecraft.world.item.crafting.RecipeHolder;
import net.neoforged.fml.loading.FMLPaths;

import java.util.ArrayList;
import java.util.Collection;
import java.util.List;
import java.util.Locale;
import java.util.Set;
import java.util.function.BiConsumer;

/**
 * The kinds of recipe on the left; for the chosen one its machines and everything it makes; and on the right how the
 * chosen machine or result is made. A click on an item in a recipe goes to the Items page, which has the way back.
 */
final class MachinesTab {
    private static final int COLUMNS = 6, ROWS = 8, LEFT = 90, MIDDLE = 208, WIDTH = 356;
    private static final int LINES = 10, LINE = 18, LIST_Y = 22, MACHINE_Y = 34, GRID_Y = 68, PAGER_Y = 218;
    private static final int WAY_Y = 60, LAYOUT_Y = 82;

    private static String job = "";
    private static ItemStack chosen = ItemStack.EMPTY;

    private final Font font;
    private final BiConsumer<ItemStack, Boolean> look;
    private final List<ItemStack> every = BuiltInRegistries.ITEM.stream().filter(i -> i != Items.AIR)
        .map(ItemStack::new).toList();
    private Machines machines;
    private List<Machines.Job> jobs = List.of();
    private List<ItemStack> grid = List.of();
    private List<Recipes.Use> ways = List.of();
    private int x, y, top, page, way;
    private boolean picking;
    final EditBox search;

    /** {@code look} shows an item on the Items page, what uses it when true. */
    MachinesTab(Font font, BiConsumer<ItemStack, Boolean> look) {
        this.font = font;
        this.look = look;
        search = new EditBox(font, 0, 0, WIDTH, 16, Component.literal("Search machines"));
        search.setHint(Component.literal("Search machines and what they make"));
        search.setResponder(text -> filter());
    }

    EditBox place(int x, int y) {
        this.x = x;
        this.y = y;
        search.setX(x);
        search.setY(y + 1);
        return search;
    }

    void show(boolean visible) {
        search.visible = visible;
        picking = false;
        if (visible) filter();
    }

    private static Collection<RecipeHolder<?>> recipes() {
        var client = Minecraft.getInstance();
        var server = client.getSingleplayerServer();
        return server != null ? RecipeChanges.originals(server) : client.level.getRecipeManager().getRecipes();
    }

    private static String name(String type) {
        if (type.isEmpty()) return "";
        // the one name of the game's that does not fit the list
        String path = type.equals("minecraft:campfire_cooking") ? "campfire"
            : ResourceLocation.parse(type).getPath().replace('_', ' ');
        return Character.toUpperCase(path.charAt(0)) + path.substring(1);
    }

    /** With a search, only the kinds it finds: by their name, a machine or something made. */
    private void filter() {
        String wanted = search.getValue().strip().toLowerCase(Locale.ROOT);
        var client = Minecraft.getInstance();
        if (machines == null) machines = new Machines(FMLPaths.CONFIGDIR.get());
        jobs = machines.jobs(recipes(), client.level.registryAccess()).stream().filter(j -> wanted.isEmpty()
            || name(j.type()).toLowerCase(Locale.ROOT).contains(wanted) || whole(j, wanted)
            || j.results().stream().anyMatch(s -> CrateMenu.matches(s, wanted))).toList();
        if (jobs.stream().noneMatch(j -> j.type().equals(job))) job = jobs.isEmpty() ? "" : jobs.get(0).type();
        page = 0;
        list();
        read();
    }

    /** The search names the kind itself, so all it makes is listed. */
    private boolean whole(Machines.Job j, String wanted) {
        return name(j.type()).toLowerCase(Locale.ROOT).contains(wanted)
            || j.machines().stream().anyMatch(s -> CrateMenu.matches(s, wanted));
    }

    private Machines.Job current() {
        return jobs.stream().filter(j -> j.type().equals(job)).findFirst().orElse(null);
    }

    /** What the grid holds: what the kind makes, or every item while a machine is being picked. */
    private void list() {
        String wanted = search.getValue().strip().toLowerCase(Locale.ROOT);
        Machines.Job now = current();
        List<ItemStack> from = picking ? every : now == null ? List.of() : now.results();
        boolean all = wanted.isEmpty() || !picking && now != null && whole(now, wanted);
        grid = all ? from : from.stream().filter(s -> CrateMenu.matches(s, wanted)).toList();
    }

    private boolean isMachine() {
        Machines.Job now = current();
        return now != null && now.machines().stream().anyMatch(m -> m.is(chosen.getItem()));
    }

    /** The recipes on the right: every way to make a machine, or this kind's ways to make a result. */
    private void read() {
        ways = List.of();
        way = 0;
        if (chosen.isEmpty() || current() == null) return;
        var registries = Minecraft.getInstance().level.registryAccess();
        List<Recipes.Use> makes = Recipes.of(chosen.getItem(), recipes(), registries, Set.of()).makes();
        boolean machine = isMachine();
        ways = makes.stream().filter(r -> machine || r.type().equals(job)).toList();
    }

    /** A recipe of the chosen kind, to tell the kind to {@link Machines}. */
    private Recipe<?> sample() {
        return recipes().stream().map(RecipeHolder::value).filter(r -> Machines.type(r).equals(job)).findFirst()
            .orElse(null);
    }

    private int pages() { return Math.max(1, (grid.size() + COLUMNS * ROWS - 1) / (COLUMNS * ROWS)); }

    private void turn(int by) { page = Math.floorMod(page + by, pages()); }

    void render(GuiGraphics graphics, int mouseX, int mouseY) {
        CrateScreen.panel(graphics, x, y + 18, LEFT, 222);
        CrateScreen.panel(graphics, x + LEFT, y + 18, MIDDLE - LEFT, 222);
        CrateScreen.panel(graphics, x + MIDDLE, y + 18, WIDTH - MIDDLE, 222);
        List<Component> tip = new ArrayList<>();

        top = Math.max(0, Math.min(top, jobs.size() - LINES));
        for (int i = 0; i < LINES && top + i < jobs.size(); i++) {
            var j = jobs.get(top + i);
            int line = y + LIST_Y + i * LINE;
            boolean over = mouseX >= x + 4 && mouseX < x + LEFT - 4 && mouseY >= line && mouseY < line + LINE;
            boolean here = j.type().equals(job);
            if (here || over) graphics.fill(x + 4, line, x + LEFT - 4, line + LINE, here ? 0xFFB676F0 : 0xFF8034C4);
            if (!j.machines().isEmpty()) graphics.renderItem(j.machines().get(0), x + 5, line + 1);
            graphics.drawString(font, font.plainSubstrByWidth(name(j.type()), LEFT - 27), x + 22, line + 5,
                over && !here ? 0xFFFFFF : 0x202020, false);
            if (over) {
                tip.add(Component.literal(name(j.type())));
                tip.add(Component.literal(CrateMenu.modName(ResourceLocation.parse(j.type()).getNamespace())
                    + ", makes " + j.results().size()).withColor(0x999999));
            }
        }
        graphics.drawString(font, jobs.size() + (jobs.size() == 1 ? " kind" : " kinds"), x + 8, y + PAGER_Y + 4,
            0x666666, false);

        int left = x + LEFT + 5, right = x + MIDDLE - 5;
        Machines.Job now = current();
        graphics.drawString(font, picking ? "Click a machine" : "Done by", left + 1, y + 23,
            picking ? 0x8034C4 : 0x404040, false);
        if (now != null) {
            for (int i = 0; i < 4; i++) {
                int sx = left + i * 18;
                CrateScreen.slot(graphics, sx, y + MACHINE_Y);
                if (i >= now.machines().size()) continue;
                ItemStack machine = now.machines().get(i);
                if (machine.is(chosen.getItem())) graphics.fill(sx + 1, y + MACHINE_Y + 1, sx + 17,
                    y + MACHINE_Y + 17, 0xFFB676F0);
                graphics.renderItem(machine, sx + 1, y + MACHINE_Y + 1);
                if (over(mouseX, mouseY, sx, y + MACHINE_Y)) tip.add(machine.getHoverName());
            }
            CrateScreen.flat(graphics, font, right - 34, y + MACHINE_Y + 1, 34, picking ? "Done" : "Set",
                mouseX, mouseY);
            if (button(mouseX, mouseY, right - 34, y + MACHINE_Y + 1, 34)) {
                tip.add(Component.literal("Name the machines for this kind: click items to add or remove them"));
            }
            graphics.drawString(font, picking ? "Every item" : "Makes " + grid.size(), left + 1, y + GRID_Y - 11,
                0x404040, false);
        }
        for (int i = 0; i < COLUMNS * ROWS; i++) {
            int sx = left + i % COLUMNS * 18, sy = y + GRID_Y + i / COLUMNS * 18, at = page * COLUMNS * ROWS + i;
            CrateScreen.slot(graphics, sx, sy);
            if (at >= grid.size()) continue;
            ItemStack stack = grid.get(at);
            if (ItemStack.isSameItemSameComponents(stack, chosen)) {
                graphics.fill(sx + 1, sy + 1, sx + 17, sy + 17, 0xFFB676F0);
            }
            graphics.renderItem(stack, sx + 1, sy + 1);
            if (over(mouseX, mouseY, sx, sy)) tip.add(stack.getHoverName());
        }
        CrateScreen.flat(graphics, font, left, y + PAGER_Y, 20, "<", mouseX, mouseY);
        CrateScreen.flat(graphics, font, right - 20, y + PAGER_Y, 20, ">", mouseX, mouseY);
        String count = (page + 1) + " of " + pages();
        graphics.drawString(font, count, (left + right - font.width(count)) / 2, y + PAGER_Y + 4, 0x404040, false);

        details(graphics, mouseX, mouseY, tip);
        if (!tip.isEmpty()) {
            graphics.renderTooltip(font, tip.stream().flatMap(c -> font.split(c, 190).stream()).toList(), mouseX, mouseY);
        }
    }

    private void details(GuiGraphics graphics, int mouseX, int mouseY, List<Component> tip) {
        int left = x + MIDDLE + 7, right = x + WIDTH - 7;
        if (chosen.isEmpty()) {
            int line = y + 24;
            for (var part : font.split(Component.literal("Click a machine or something it makes"), right - left)) {
                graphics.drawString(font, part, left, line, 0x404040, false);
                line += 10;
            }
            return;
        }
        graphics.drawString(font, font.plainSubstrByWidth(chosen.getHoverName().getString(), right - left), left,
            y + 24, 0x202020, false);
        graphics.drawString(font, isMachine() ? "How the machine is made" : "How " + name(job).toLowerCase(Locale.ROOT)
            + " makes it", left, y + 38, 0x666666, false);
        if (ways.isEmpty()) {
            graphics.drawString(font, "No recipe makes it", left, y + WAY_Y + 4, 0x404040, false);
        } else {
            way = Math.floorMod(way, ways.size());
            var recipe = ways.get(way);
            CrateScreen.flat(graphics, font, left, y + WAY_Y, 20, "<", mouseX, mouseY);
            CrateScreen.flat(graphics, font, right - 20, y + WAY_Y, 20, ">", mouseX, mouseY);
            String count = (way + 1) + " of " + ways.size();
            graphics.drawString(font, count, (left + right - font.width(count)) / 2, y + WAY_Y + 4, 0x404040, false);
            RecipeView.render(graphics, font, recipe, left, y + LAYOUT_Y, mouseX, mouseY, tip);
            graphics.drawString(font, recipe.shape().isEmpty() ? name(recipe.type()) : recipe.shape(), left,
                y + LAYOUT_Y + 58, 0x666666, false);
        }
        CrateScreen.flat(graphics, font, left, y + 200, right - left, "What uses it", mouseX, mouseY);
        CrateScreen.flat(graphics, font, left, y + 218, right - left, "Open in Items", mouseX, mouseY);
    }

    boolean clicked(double mouseX, double mouseY, int button) {
        int left = x + LEFT + 5, right = x + MIDDLE - 5;
        if (mouseX < x + LEFT) {
            int at = top + (int) Math.floor((mouseY - y - LIST_Y) / LINE);
            if (mouseY >= y + LIST_Y && at >= 0 && at < jobs.size() && at < top + LINES) {
                job = jobs.get(at).type();
                chosen = ItemStack.EMPTY;
                picking = false;
                page = 0;
                list();
                read();
                return true;
            }
            return false;
        }
        if (mouseX >= x + MIDDLE) return detailClicked(mouseX, mouseY, button);
        Machines.Job now = current();
        if (now == null) return false;
        if (button(mouseX, mouseY, left, y + PAGER_Y, 20)) { turn(-1); return true; }
        if (button(mouseX, mouseY, right - 20, y + PAGER_Y, 20)) { turn(1); return true; }
        if (button(mouseX, mouseY, right - 34, y + MACHINE_Y + 1, 34)) {
            picking = !picking;
            page = 0;
            list();
            return true;
        }
        for (int i = 0; i < now.machines().size() && i < 4; i++) {
            if (!over(mouseX, mouseY, left + i * 18, y + MACHINE_Y)) continue;
            if (picking) {
                change(now.machines().get(i));
            } else {
                chosen = now.machines().get(i);
                read();
            }
            return true;
        }
        int column = (int) Math.floor((mouseX - left) / 18), row = (int) Math.floor((mouseY - y - GRID_Y) / 18);
        if (column < 0 || column >= COLUMNS || row < 0 || row >= ROWS) return false;
        int at = page * COLUMNS * ROWS + row * COLUMNS + column;
        if (at >= grid.size()) return true;
        if (picking) {
            change(grid.get(at));
        } else {
            chosen = grid.get(at);
            read();
        }
        return true;
    }

    private void change(ItemStack machine) {
        Recipe<?> sample = sample();
        if (sample == null) return;
        machines.toggle(sample, machine.getItem());
        int kept = page;
        filter();
        page = Math.min(kept, pages() - 1);
    }

    private boolean detailClicked(double mouseX, double mouseY, int button) {
        int left = x + MIDDLE + 7, right = x + WIDTH - 7;
        if (chosen.isEmpty()) return false;
        if (button(mouseX, mouseY, left, y + 200, right - left)) { look.accept(chosen, true); return true; }
        if (button(mouseX, mouseY, left, y + 218, right - left)) { look.accept(chosen, false); return true; }
        if (ways.isEmpty()) return false;
        if (button(mouseX, mouseY, left, y + WAY_Y, 20)) { way--; return true; }
        if (button(mouseX, mouseY, right - 20, y + WAY_Y, 20)) { way++; return true; }
        ItemStack in = RecipeView.at(ways.get(Math.floorMod(way, ways.size())), left, y + LAYOUT_Y, mouseX, mouseY);
        if (in.isEmpty()) return false;
        // as in JEI: the right button asks what uses it
        look.accept(in, button == 1);
        return true;
    }

    void scroll(double mouseX, double amount) {
        int step = -(int) Math.signum(amount);
        if (step == 0) return;
        if (mouseX >= x + MIDDLE) way += step;
        else if (mouseX >= x + LEFT) turn(step);
        else top += step;
    }

    private static boolean over(double mouseX, double mouseY, int x, int y) {
        return mouseX >= x && mouseX < x + 18 && mouseY >= y && mouseY < y + 18;
    }

    private static boolean button(double mouseX, double mouseY, int x, int y, int width) {
        return mouseX >= x && mouseX < x + width && mouseY >= y && mouseY < y + 16;
    }
}
