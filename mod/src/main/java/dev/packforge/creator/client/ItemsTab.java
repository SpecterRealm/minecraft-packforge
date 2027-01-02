package dev.packforge.creator.client;

import net.minecraft.world.item.crafting.RecipeHolder;
import java.util.stream.Stream;
import java.util.Collection;
import dev.packforge.creator.Anvil;
import dev.packforge.creator.Brewing;
import dev.packforge.creator.Enchanting;
import dev.packforge.creator.Loot;
import dev.packforge.creator.Scripted;
import dev.packforge.creator.Trades;
import dev.packforge.creator.Worked;
import dev.packforge.creator.Fed;
import dev.packforge.creator.Machines;
import dev.packforge.creator.CrateMenu;
import dev.packforge.creator.CratePackets;
import dev.packforge.creator.RecipeChanges;
import dev.packforge.creator.Gear;
import dev.packforge.creator.Reading;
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
import java.util.Comparator;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.LinkedHashMap;
import java.util.Locale;
import java.util.Set;
import java.util.stream.Collectors;

/**
 * Looking items up: on the left every item or one kind of recipe, then the list a page at a time, and for the chosen
 * one its recipes, laid out one at a time, and whether the pack is to lose it. As in JEI, a left click on any item
 * shows how it is made and a right click what it is used in.
 */
final class ItemsTab {
    static final int WIDTH = 440, HEIGHT = 300;
    private static final int COLUMNS = 6, ROWS = 13, LEFT = 124, MIDDLE = 244, TABS = 9;
    private static final int GRID_Y = 24, PAGER_Y = 278, APPLY_Y = 258, UNDO_Y = 278;
    private static final int VIEWS_Y = 46, TABS_Y = 69, WAY_Y = 89, LAYOUT_Y = 108, FACTS_Y = 176;
    /** The three lists of recipes of an item: those that make it, that use it, and that it makes as a machine. */
    /** Room left of the search box for back and forward. */
    static final int NAV = 38;
    private static final int MADE = 0, USED = 1, MAKES = 2;
    private static final String[] VIEWS = {"Made", "Used", "Makes"};

    /** An item looked at, and which of its lists of recipes. */
    private record Seen(Item item, int view) {}

    /** One slot over the recipes for each kind among them; {@code icon} is empty where no machine is named. */
    private record Tab(String key, ItemStack icon, String name) {}

    private static final List<Seen> history = new ArrayList<>();
    private static int here = -1;
    private static ItemStack chosen = ItemStack.EMPTY;
    private static int view;
    private static boolean flaggedOnly;
    private static final Set<String> modsChosen = new HashSet<>();
    /** The chosen kind of recipe, or nothing for every item. */
    private static String kind = "";
    private static final int KINDS = 12, KIND_Y = 62, KIND = 16, SET_Y = 258, HALF = (LEFT - 13) / 2;

    private final Font font;
    private Removals removals = new Removals(FMLPaths.CONFIGDIR.get());
    private List<Machines.Job> jobs = List.of();
    private int kindTop;
    private final List<ItemStack> all = BuiltInRegistries.ITEM.stream().filter(i -> i != Items.AIR)
        .map(ItemStack::new).toList();
    private List<ItemStack> found = all;
    private Recipes recipes = new Recipes(List.of(), List.of());
    private List<Recipes.Use> runs = List.of();
    private final SieveTable sieve = new SieveTable();
    private final EnchantTable enchant = new EnchantTable();
    /** JEI's search box, which follows a potion clicked in the brewing table. */
    JeiSearch jei = new JeiSearch();
    private final ConversionTable conversions = new ConversionTable(name -> jei.set(name));
    /** The loot table stands over the list until it is closed or something else is looked for. */
    private boolean closed;
    /** Every recipe of a sieving kind, read when a view of it is first shown. */
    private final Map<String, List<Recipes.Use>> tables = new HashMap<>();
    private Uses uses = new Uses(List.of(), List.of(), List.of());
    private int x, y, page, tab, way;
    private boolean picking;
    /** While on, a click in the grid names or unnames a machine of the chosen kind. */
    private boolean naming;
    final EditBox search;
    final ModPicker mods;

    ItemsTab(Font font) {
        this.font = font;
        search = new EditBox(font, 0, 0, WIDTH, 16, Component.literal("Search items"));
        search.setHint(Component.literal("Search items"));
        search.setResponder(text -> {
            closed = true;
            filter();
        });
        mods = new ModPicker(font,
            all.stream().collect(Collectors.groupingBy(s -> id(s).getNamespace(), Collectors.counting())),
            modsChosen, this::filter);
    }

    EditBox place(int x, int y) {
        this.x = x;
        this.y = y;
        search.setX(x + NAV);
        search.setY(y + 1);
        mods.place(x + LEFT, y + 18);
        filter();
        read();
        return search;
    }

    void show(boolean visible) {
        search.visible = visible;
        picking = false;
        naming = false;
        mods.open = false;
        if (!visible) return;
        removals = new Removals(FMLPaths.CONFIGDIR.get());
        readJobs();
        refilter();
        read();
    }

    /** Lists again without turning back to the first page. */
    private void refilter() {
        int kept = page;
        filter();
        page = Math.min(kept, pages() - 1);
    }

    private static Scripted scripted() { return Scripted.of(Minecraft.getInstance().getSingleplayerServer()); }

    private static Collection<RecipeHolder<?>> recipeList() {
        var client = Minecraft.getInstance();
        var server = client.getSingleplayerServer();
        return server != null ? RecipeChanges.originals(server) : client.level.getRecipeManager().getRecipes();
    }

    private void readJobs() {
        var level = Minecraft.getInstance().level;
        jobs = new ArrayList<>(new Machines(FMLPaths.CONFIGDIR.get()).jobs(recipeList(), level.registryAccess()));
        jobs.add(Brewing.job(level.potionBrewing()));
        jobs.add(Anvil.job(level.potionBrewing()));
        jobs.addAll(Fed.jobs(level.potionBrewing()));
        jobs.add(Enchanting.job());
        jobs.addAll(Worked.jobs(level.potionBrewing(), level.registryAccess()));
        jobs.add(Trades.job(level));
        jobs.add(Loot.job(Minecraft.getInstance().getSingleplayerServer()));
        jobs.sort(Comparator.comparing((Machines.Job j) -> kindName(j.type()), String.CASE_INSENSITIVE_ORDER)
            .thenComparing(Machines.Job::type));
    }

    private Machines.Job job() {
        return jobs.stream().filter(j -> j.type().equals(kind)).findFirst().orElse(null);
    }

    /** Adds the item to the chosen kind's machines, or takes it off. */
    private void name(ItemStack machine) {
        recipeList().stream().map(RecipeHolder::value).filter(r -> Machines.type(r).equals(kind)).findFirst()
            .ifPresent(sample -> new Machines(FMLPaths.CONFIGDIR.get()).toggle(sample, machine.getItem()));
        readJobs();
        read();
    }

    /** Kinds whose own names are too long for the list, or cut down to the same words there. */
    private static final Map<String, String> SHORT = Map.ofEntries(
        Map.entry("minecraft:campfire_cooking", "Campfire"),
        Map.entry("exdeorum:compressed_hammer", "Comp. hammer"),
        Map.entry("exdeorum:compressed_sieve", "Comp. sieve"),
        Map.entry("exdeorum:barrel_compost", "Compost"),
        Map.entry("exdeorum:barrel_mixing", "Item mixing"),
        Map.entry("exdeorum:barrel_fluid_mixing", "Fluid mixing"),
        Map.entry("exdeorum:barrel_fluid_transformation", "Fluid change"),
        Map.entry("exdeorum:crucible_heat_source", "Heat sources"),
        Map.entry("silentgear:salvaging", "Salvaging"),
        Map.entry(Brewing.TYPE, "Brewing"),
        Map.entry(Anvil.TYPE, "Anvil"),
        Map.entry(Fed.COMPOST, "Composter"),
        Map.entry(Fed.FUEL, "Fuel"),
        Map.entry(Enchanting.TYPE, "Enchanting"),
        Map.entry(Worked.SCRAPING, "Axe scraping"),
        Map.entry(Worked.STRIPPING, "Axe stripping"),
        Map.entry("silentgear:tool_action", "Tool actions"),
        Map.entry(Trades.TYPE, "Villager trades"),
        Map.entry(Loot.TYPE, "Loot"));

    private static String kindName(String type) {
        String named = SHORT.get(type);
        return named != null ? named : capital(ResourceLocation.parse(type).getPath().replace('_', ' '));
    }

    /** Every item, or the chosen kind's machines and then what it makes. A substitute or a machine may be any item. */
    private List<ItemStack> listed() {
        Machines.Job job = job();
        if (job == null || picking || naming) return all;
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
    void open(ItemStack stack, int list) {
        Seen next = new Seen(stack.getItem(), list);
        if (here >= 0 && history.get(here).item() == next.item()) {
            history.set(here, next);
        } else {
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
        enchant.offer(chosen);
        chosen = new ItemStack(seen.item());
        view = seen.view();
        tab = 0;
        way = 0;
        sieve.reset();
        conversions.reset();
        jei.restore();
        closed = false;
        read();
        if (converting()) conversions.find(ways(), chosen);
        if (sieving()) {
            var blocks = blocks();
            // the block that gives the most of the item looked at comes first
            if (view == MADE) sieve.find(table(), blocks.get(0), chosen.getItem());
        }
    }

    /** Reads the chosen item's recipes: the packs' own, so that the plan shows even while it is applied. */
    private void read() {
        if (chosen.isEmpty()) return;
        var client = Minecraft.getInstance();
        Set<Item> removed = removals.all().keySet().stream()
            .map(key -> BuiltInRegistries.ITEM.get(ResourceLocation.parse(key))).collect(Collectors.toSet());
        recipes = Recipes.of(chosen.getItem(), recipeList(), client.level.registryAccess(), removed);
        uses = Uses.of(chosen);
        // what scripts took out is still listed, and marked, so that their work can be seen
        var gone = Recipes.of(chosen.getItem(), scripted().removed(), client.level.registryAccess(), removed);
        recipes = recipes.with(gone.makes(), gone.uses());
        tables.clear();
        var kinds = jobs.stream().filter(j -> j.machines().stream().anyMatch(m -> m.is(chosen.getItem())))
            .map(Machines.Job::type).collect(Collectors.toSet());
        runs = new ArrayList<>(Recipes.ofKinds(kinds, recipeList(), client.level.registryAccess()));
        // brewing is in no recipe list, so it joins what was found in them
        var brews = new ArrayList<>(Brewing.all(client.level.potionBrewing()));
        if (kinds.contains(Brewing.TYPE)) runs.addAll(brews);
        var anvil = Anvil.all(client.level.potionBrewing());
        if (kinds.contains(Anvil.TYPE)) runs.addAll(anvil);
        brews.addAll(anvil);
        var compost = Fed.compost(client.level.potionBrewing());
        if (kinds.contains(Fed.COMPOST)) runs.addAll(compost);
        brews.addAll(compost);
        var fuel = Fed.fuel(client.level.potionBrewing());
        if (kinds.contains(Fed.FUEL)) runs.addAll(fuel);
        brews.addAll(fuel);
        if (kinds.contains(Enchanting.TYPE)) runs.add(Enchanting.use());
        List<String> worked = new ArrayList<>(Worked.TYPES);
        worked.add(Trades.TYPE);
        worked.add(Loot.TYPE);
        for (String type : worked) {
            var rows = read(type);
            if (kinds.contains(type)) runs.addAll(rows);
            brews.addAll(rows);
        }
        recipes = recipes.with(
            brews.stream().filter(r -> r.result().is(chosen.getItem())).toList(),
            brews.stream().filter(r -> r.slots().stream().anyMatch(f -> f.stream().anyMatch(i -> i.is(chosen.getItem()))))
                .toList());
    }

    /** The rows of a kind that is read from the game and not from its recipes. */
    private static List<Recipes.Use> read(String type) {
        var client = Minecraft.getInstance();
        if (type.equals(Trades.TYPE)) return Trades.all(client.level);
        if (type.equals(Loot.TYPE)) return Loot.all(client.getSingleplayerServer());
        return Worked.of(type, client.level.potionBrewing(), client.level.registryAccess());
    }

    private List<Recipes.Use> list(int which) {
        return which == USED ? recipes.uses() : which == MAKES ? runs : recipes.makes();
    }

    private ItemStack machineOf(String type) {
        return jobs.stream().filter(j -> j.type().equals(type) && !j.machines().isEmpty()).findFirst()
            .map(j -> j.machines().get(0)).orElse(ItemStack.EMPTY);
    }

    /** One tab for each kind of recipe listed. */
    private List<Tab> tabs() {
        Map<String, Tab> out = new LinkedHashMap<>();
        for (var recipe : list(view)) {
            out.computeIfAbsent(recipe.type(), key -> new Tab(key, machineOf(key), kindName(key)));
            if (out.size() == TABS) break;
        }
        return List.copyOf(out.values());
    }

    private List<Recipes.Use> ways() {
        var tabs = tabs();
        if (tabs.isEmpty()) return List.of();
        String key = tabs.get(Math.min(tab, tabs.size() - 1)).key();
        return list(view).stream().filter(r -> r.type().equals(key)).toList();
    }

    /** Of the items that fit a slot, the one showing now: they take turns. */
    private static ItemStack turnOf(List<ItemStack> fits) {
        return fits.isEmpty() ? ItemStack.EMPTY : fits.get((int) (System.currentTimeMillis() / 1000 % fits.size()));
    }

    void render(GuiGraphics graphics, int mouseX, int mouseY) {
        List<Component> tip = new ArrayList<>();

        arrow(graphics, x, "<-", here - 1, "Back", mouseX, mouseY, tip);
        arrow(graphics, x + 18, "->", here + 1, "Forward", mouseX, mouseY, tip);
        if (tabled()) {
            loot(graphics, mouseX, mouseY, tip);
        } else {
            CrateScreen.panel(graphics, x, y + 18, LEFT, HEIGHT - 18);
            CrateScreen.panel(graphics, x + LEFT, y + 18, MIDDLE - LEFT, HEIGHT - 18);
            CrateScreen.panel(graphics, x + MIDDLE, y + 18, WIDTH - MIDDLE, HEIGHT - 18);
            kinds(graphics, mouseX, mouseY, tip);
            boolean applied = RecipeChanges.applied();
            CrateScreen.flat(graphics, font, x + 6, y + UNDO_Y, applied ? HALF : LEFT - 12, applied ? "Reapply" : "Apply to game",
                mouseX, mouseY);
            if (applied) CrateScreen.flat(graphics, font, x + LEFT - 6 - HALF, y + UNDO_Y, HALF, "Undo", mouseX, mouseY);
            if (button(mouseX, mouseY, x + 6, y + UNDO_Y, applied ? HALF : LEFT - 12)) {
                tip.add(Component.literal("Takes the flagged items out of the recipes, in game and as files in "
                    + "config/packforge/export/recipes"));
            }
            for (int i = 0; i < COLUMNS * ROWS; i++) {
                int sx = x + LEFT + 6 + i % COLUMNS * 18, sy = y + GRID_Y + i / COLUMNS * 18, at = page * COLUMNS * ROWS + i;
                CrateScreen.slot(graphics, sx, sy);
                if (at >= found.size()) continue;
                ItemStack stack = found.get(at);
                if (stack.is(chosen.getItem())) graphics.fill(sx + 1, sy + 1, sx + 17, sy + 17, 0xFFB676F0);
                else if (removals.flagged(id(stack).toString())) graphics.fill(sx + 1, sy + 1, sx + 17, sy + 17, 0xFFC0504A);
                else if (machine(stack)) graphics.fill(sx + 1, sy + 1, sx + 17, sy + 17, 0xFF6F9FD8);
                graphics.renderItem(stack, sx + 1, sy + 1);
                if (over(mouseX, mouseY, sx, sy)) {
                    tip.addAll(Tips.item(stack));
                    if (naming) {
                        tip.add(Component.literal(machine(stack) ? "Click to take it off the machines"
                            : "Click to add it as a machine").withColor(0x999999));
                    }
                }
            }
            int left = x + LEFT + 6, right = x + MIDDLE - 6;
            CrateScreen.flat(graphics, font, left, y + PAGER_Y, 20, "<", mouseX, mouseY);
            CrateScreen.flat(graphics, font, right - 20, y + PAGER_Y, 20, ">", mouseX, mouseY);
            String text = (page + 1) + " of " + pages();
            graphics.drawString(font, text, (left + right - font.width(text)) / 2, y + PAGER_Y + 4, 0x404040, false);

            details(graphics, mouseX, mouseY, tip);
        }
        if (!tip.isEmpty()) {
            graphics.renderTooltip(font, tip.stream().flatMap(c -> font.split(c, 190).stream()).toList(), mouseX, mouseY);
        }
    }

    private boolean sieving() {
        var ways = ways();
        return !ways.isEmpty() && Reading.SIEVED.contains(ways.get(0).type());
    }

    private boolean converting() {
        var ways = ways();
        return !ways.isEmpty() && (Reading.CONVERTED.contains(ways.get(0).type())
            || Reading.BY_CHANCE.contains(ways.get(0).type()));
    }

    /** The input blocks of the sieve recipes listed. */
    private List<String> blocks() {
        return ways().stream().sorted(Comparator.comparingDouble((Recipes.Use r) -> view == MADE ? -r.average() : 0))
            .map(SieveTable::block).distinct().toList();
    }

    private List<Recipes.Use> table() {
        var level = Minecraft.getInstance().level;
        return tables.computeIfAbsent(ways().get(0).type(), type -> type.equals(Brewing.TYPE)
            ? Brewing.all(level.potionBrewing())
            : type.equals(Anvil.TYPE) ? Anvil.all(level.potionBrewing())
            : type.equals(Fed.COMPOST) ? Fed.compost(level.potionBrewing())
            : type.equals(Fed.FUEL) ? Fed.fuel(level.potionBrewing())
            : Worked.TYPES.contains(type) || type.equals(Trades.TYPE) || type.equals(Loot.TYPE) ? read(type)
            : Recipes.ofKinds(Set.of(type), recipeList(), level.registryAccess()));
    }

    boolean dragged(double mouseY) {
        return tabled() && (converting() ? conversions.dragged(y + 18, mouseY) : sieve.dragged(y + 18, mouseY));
    }

    void released() {
        sieve.released();
        conversions.released();
    }

    /** The kind whose table stands over the page, or nothing. */
    String openTable() { return tabled() ? ways().get(0).type() : null; }

    boolean tabled() { return !chosen.isEmpty() && !closed && !picking && !naming && (sieving() || converting()); }

    /** The table's own head: the kinds of sieve, the block, and a way out; the table below it. */
    private void loot(GuiGraphics graphics, int mouseX, int mouseY, List<Component> tip) {
        int left = x, top = y + 18;
        CrateScreen.panel(graphics, left, top, SieveTable.WIDTH, SieveTable.HEIGHT);
        var tabs = tabs();
        for (int i = 0; i < tabs.size(); i++) {
            int sx = left + 6 + i * 19;
            CrateScreen.slot(graphics, sx, top + 6);
            if (i == tab) graphics.fill(sx + 1, top + 7, sx + 17, top + 23, 0xFFB676F0);
            picture(graphics, tabs.get(i).icon(), sx + 1, top + 7);
            if (over(mouseX, mouseY, sx, top + 6)) tip.add(Component.literal(tabs.get(i).name()));
        }
        CrateScreen.flat(graphics, font, left + WIDTH - 22, top + 6, 16, "X", mouseX, mouseY);
        if (Enchanting.TYPE.equals(openTable())) {
            graphics.drawString(font, "Enchanting: what if", left + 10 + tabs.size() * 19, top + 11, 0x404040, false);
            enchant.render(graphics, font, left, top, mouseX, mouseY, tip);
            return;
        }
        if (converting()) {
            // one machine's kinds share its picture, so the open one is named
            graphics.drawString(font, tabs.get(Math.min(tab, tabs.size() - 1)).name(), left + 10 + tabs.size() * 19,
                top + 11, 0x404040, false);
            conversions.render(graphics, font, ways(), chosen, left, top, mouseX, mouseY, tip);
            return;
        }
        var blocks = blocks();
        way = Math.floorMod(way, blocks.size());
        CrateScreen.flat(graphics, font, left + WIDTH - 192, top + 6, 20, "<", mouseX, mouseY);
        String count = "Block " + (way + 1) + " of " + blocks.size();
        graphics.drawString(font, count, left + WIDTH - 111 - font.width(count) / 2, top + 11, 0x404040, false);
        CrateScreen.flat(graphics, font, left + WIDTH - 50, top + 6, 20, ">", mouseX, mouseY);
        sieve.render(graphics, font, table(), blocks.get(way), chosen.getItem(), left, top, mouseX, mouseY, tip);
    }

    private boolean lootClicked(double mouseX, double mouseY, int button) {
        int left = x, top = y + 18;
        var tabs = tabs();
        for (int i = 0; i < tabs.size(); i++) {
            if (!over(mouseX, mouseY, left + 6 + i * 19, top + 6)) continue;
            tab = i;
            way = 0;
            sieve.reset();
            conversions.reset();
            return true;
        }
        if (button(mouseX, mouseY, left + WIDTH - 22, top + 6, 16)) { closed = true; jei.restore(); return true; }
        if (Enchanting.TYPE.equals(openTable())) {
            enchant.clicked(left, top, mouseX, mouseY);
            return true;
        }
        if (converting()) {
            ItemStack found = conversions.clicked(ways(), left, top, mouseX, mouseY);
            if (!found.isEmpty()) open(found, button == 1 ? USED : MADE);
            return true;
        }
        if (button(mouseX, mouseY, left + WIDTH - 192, top + 6, 20)) { way--; sieve.reset(); return true; }
        if (button(mouseX, mouseY, left + WIDTH - 50, top + 6, 20)) { way++; sieve.reset(); return true; }
        var blocks = blocks();
        ItemStack picked = sieve.clicked(table(), blocks.get(Math.floorMod(way, blocks.size())), left, top, mouseX,
            mouseY, button);
        if (!picked.isEmpty()) open(picked, button == 1 ? USED : MADE);
        return true;
    }

    private void pager(GuiGraphics graphics, String count, int mouseX, int mouseY) {
        int left = x + MIDDLE + 6, right = x + WIDTH - 6;
        CrateScreen.flat(graphics, font, left, y + WAY_Y, 20, "<", mouseX, mouseY);
        CrateScreen.flat(graphics, font, right - 20, y + WAY_Y, 20, ">", mouseX, mouseY);
        graphics.drawString(font, count, (left + right - font.width(count)) / 2, y + WAY_Y + 4, 0x404040, false);
    }

    /** A machine's picture, or an orange question mark for a kind that has none yet. */
    private void picture(GuiGraphics graphics, ItemStack machine, int sx, int sy) {
        if (machine.isEmpty()) graphics.drawString(font, "?", sx + 6, sy + 4, 0xFF8A00, true);
        else graphics.renderItem(machine, sx, sy);
    }

    /** A step through the items looked at, greyed out where there is none that way. */
    private void arrow(GuiGraphics graphics, int sx, String text, int to, String way, int mouseX, int mouseY,
                       List<Component> tip) {
        boolean there = to >= 0 && to < history.size();
        int sy = y + 1;
        CrateScreen.flat(graphics, font, sx, sy, 18, text, there ? mouseX : -1, there ? mouseY : -1);
        if (!there) graphics.fill(sx + 1, sy + 1, sx + 17, sy + 15, 0x80C6C6C6);
        if (button(mouseX, mouseY, sx, sy, 18)) {
            tip.add(Component.literal(there ? way + " to " + new ItemStack(history.get(to).item()).getHoverName()
                .getString() : "Nothing to go " + way.toLowerCase(Locale.ROOT) + " to"));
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
            boolean over = mouseX >= x + 6 && mouseX < x + LEFT - 6 && mouseY >= line && mouseY < line + KIND;
            boolean here = type.equals(kind);
            if (here || over) graphics.fill(x + 6, line, x + LEFT - 6, line + KIND, here ? 0xFFB676F0 : 0xFF8034C4);
            if (job != null) picture(graphics, job.machines().isEmpty() ? ItemStack.EMPTY : job.machines().get(0), x + 7, line);
            graphics.drawString(font, font.plainSubstrByWidth(name, LEFT - 31), x + (job == null ? 9 : 24), line + 4,
                over && !here ? 0xFFFFFF : 0x202020, false);
            if (job != null && Changes.openKind(type)) {
                Changes.outline(graphics, x + 6, line, x + LEFT - 7, line + KIND - 1);
                Changes.dot(graphics, x + LEFT - 13, line + 5);
            }
            if (over && job != null) {
                tip.add(Component.literal(name));
                // two mods may name a kind alike
                tip.add(Component.literal(CrateMenu.modName(ResourceLocation.parse(type).getNamespace())
                    + ", makes " + job.results().size()).withColor(0x999999));
                if (job.machines().isEmpty()) {
                    tip.add(Component.literal("No machine named yet").withColor(0xFF8A00));
                }
            }
        }
        // a kind to look at that is out of view says which way it is
        for (int i = 0; i < jobs.size(); i++) {
            if (!Changes.openKind(jobs.get(i).type())) continue;
            if (i + 1 < kindTop) Changes.dot(graphics, x + LEFT - 11, y + KIND_Y - 4);
            if (i + 1 >= kindTop + KINDS) Changes.dot(graphics, x + LEFT - 11, y + KIND_Y + KINDS * KIND);
        }
        // the place under the list holds what is being asked for, or the way to name the kind's machines
        if (picking) {
            graphics.drawString(font, "Pick substitute", x + 7, y + SET_Y + 4, 0x8034C4, false);
        } else if (job() != null) {
            CrateScreen.flat(graphics, font, x + 6, y + SET_Y, LEFT - 12, naming ? "Done" : "Set machines",
                mouseX, mouseY);
            if (button(mouseX, mouseY, x + 6, y + SET_Y, LEFT - 12)) {
                tip.add(Component.literal(naming ? "Click items to add or remove them as this kind's machines"
                    : "Name the machines that do this kind of recipe"));
            }
        }
    }

    /** A click on the left column. */
    private boolean kindClicked(double mouseX, double mouseY) {
        if (button(mouseX, mouseY, x + 6, y + 24, LEFT - 12)) {
            closed = true;
            mods.show();
            return true;
        }
        if (button(mouseX, mouseY, x + 6, y + 42, LEFT - 12)) {
            flaggedOnly = !flaggedOnly;
            closed = true;
            filter();
            return true;
        }
        if (!picking && job() != null && button(mouseX, mouseY, x + 6, y + SET_Y, LEFT - 12)) {
            naming = !naming;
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
        naming = false;
        filter();
        // choosing a kind shows its first machine
        Machines.Job job = job();
        if (job != null && !job.machines().isEmpty()) {
            // a kind with something to look at opens on its own table
            boolean marked = Changes.openKind(job.type());
            open(job.machines().get(0), marked ? MAKES : MADE);
            var tabs = tabs();
            for (int i = 0; marked && i < tabs.size(); i++) {
                if (tabs.get(i).key().equals(job.type())) tab = i;
            }
        }
        return true;
    }

    private void details(GuiGraphics graphics, int mouseX, int mouseY, List<Component> tip) {
        int left = x + MIDDLE + 6, right = x + WIDTH - 6;
        if (chosen.isEmpty()) {
            graphics.drawString(font, "Click an item", left, y + 24, 0x404040, false);
            graphics.drawString(font, "Left: how it is made", left, y + 40, 0x666666, false);
            graphics.drawString(font, "Right: what uses it", left, y + 50, 0x666666, false);
            var scripted = scripted();
            if (!scripted.added().isEmpty() || !scripted.removed().isEmpty()) {
                graphics.drawString(font, "Scripts add " + scripted.added().size(), left, y + 70, 0x8A5A00, false);
                graphics.drawString(font, "and remove " + scripted.removed().size(), left, y + 80, 0x8A5A00, false);
            }
            return;
        }
        text(graphics, chosen.getHoverName().getString(), left, right, y + 24, 0x202020);
        text(graphics, id(chosen).toString(), left, right, y + 34, 0x6A2A9E);
        List<String> facts = facts();
        if (mouseX >= left && mouseX < right && mouseY >= y + 24 && mouseY < y + 44) {
            tip.addAll(Tips.item(chosen));
            facts.forEach(f -> tip.add(Component.literal(f).withColor(0xAAAAAA)));
        }

        for (int i = 0; i < VIEWS.length; i++) {
            // the three share the width of the panel to the pixel
            int sx = left + i * (right - left + 1) / 3, sy = y + VIEWS_Y;
            int wide = (i + 1) * (right - left + 1) / 3 - i * (right - left + 1) / 3;
            boolean over = mouseX >= sx && mouseX < sx + wide - 1 && mouseY >= sy && mouseY < sy + 22;
            graphics.fill(sx, sy, sx + wide - 1, sy + 22, 0xFF000000);
            graphics.fill(sx + 1, sy + 1, sx + wide - 2, sy + 21, over ? 0xFF8034C4 : 0xFF6F6F6F);
            // a purple line under the list in view
            if (i == view) graphics.fill(sx, sy + 20, sx + wide - 1, sy + 22, 0xFFB676F0);
            String count = String.valueOf(list(i).size());
            graphics.drawString(font, VIEWS[i], sx + (wide - font.width(VIEWS[i])) / 2, sy + 3, 0xFFFFFF, false);
            graphics.drawString(font, count, sx + (wide - font.width(count)) / 2, sy + 12, 0xFFFFFF, false);
            if (over) {
                tip.add(Component.literal(i == MADE ? "Recipes that make it"
                    : i == USED ? "Recipes it goes into" : "Recipes it makes as a machine"));
            }
        }

        var tabs = tabs();
        var ways = ways();
        if (ways.isEmpty()) {
            graphics.drawString(font, view == USED ? "No recipe uses it" : view == MAKES ? "It makes nothing"
                : "No recipe makes it", left, y + TABS_Y + 4, 0x404040, false);
        } else {
            for (int i = 0; i < tabs.size(); i++) {
                int sx = left + i * 19;
                // one kind is better named than pictured by something it makes
                if (view == MAKES && tabs.size() == 1) {
                    graphics.drawString(font, font.plainSubstrByWidth(tabs.get(0).name(), 92), left, y + TABS_Y + 5,
                        0x404040, false);
                    break;
                }
                CrateScreen.slot(graphics, sx, y + TABS_Y);
                if (i == tab) graphics.fill(sx + 1, y + TABS_Y + 1, sx + 17, y + TABS_Y + 17, 0xFFB676F0);
                picture(graphics, tabs.get(i).icon(), sx + 1, y + TABS_Y + 1);
                if (over(mouseX, mouseY, sx, y + TABS_Y)) {
                    tip.add(Component.literal(tabs.get(i).name()));
                    ItemStack icon = tabs.get(i).icon();
                    tip.add(Component.literal(icon.isEmpty() ? "No machine named yet"
                        : "Right-click to look up " + icon.getHoverName().getString()).withColor(0x999999));
                }
            }
            if (sieving() || converting()) {
                CrateScreen.flat(graphics, font, left, y + LAYOUT_Y, right - left, "Show table", mouseX, mouseY);
            } else {
            way = Math.floorMod(way, ways.size());
            var recipe = ways.get(way);
            pager(graphics, (way + 1) + " of " + ways.size(), mouseX, mouseY);

            for (int i = 0; i < Recipes.SLOTS; i++) {
                int sx = left + i % 3 * 18, sy = y + LAYOUT_Y + i / 3 * 18;
                CrateScreen.slot(graphics, sx, sy);
                item(graphics, turnOf(recipe.slots().get(i)), sx, sy, mouseX, mouseY, tip);
            }
            graphics.drawString(font, "->", left + 66, y + LAYOUT_Y + 23, 0x404040, false);
            CrateScreen.slot(graphics, left + 90, y + LAYOUT_Y + 18);
            item(graphics, recipe.result(), left + 90, y + LAYOUT_Y + 18, mouseX, mouseY, tip);
            // a script's hand in the recipe matters more here than its shape
            String script = scripted().note(recipe.id());
            graphics.drawString(font, !script.isEmpty() ? script
                : recipe.shape().isEmpty() ? capital(recipe.kind()) : recipe.shape(), left, y + LAYOUT_Y + 58,
                script.isEmpty() ? 0x666666 : script.startsWith("Removed") ? 0x8A1C12 : 0x8A5A00, false);
            if (view == USED && recipe.breaks()) {
                graphics.drawString(font, "Would break", right - font.width("Would break"), y + LAYOUT_Y + 58,
                    0x8A1C12, false);
            }
            }
        }

        String key = id(chosen).toString();
        boolean flagged = removals.flagged(key);
        int line = y + FACTS_Y, end = y + (flagged ? 246 : 277);
        for (var part : font.split(Component.literal(String.join(", ", facts)), right - left)) {
            if (line + 9 > end) break;
            graphics.drawString(font, part, left, line, 0x404040, false);
            line += 10;
        }
        if (!flagged) {
            CrateScreen.flat(graphics, font, left, y + UNDO_Y, right - left, "Flag for removal", mouseX, mouseY);
            return;
        }
        String instead = removals.substitute(key);
        long breaking = recipes.uses().stream().filter(Recipes.Use::breaks).count();
        graphics.drawString(font, breaking == 0 ? "Flagged: no recipe breaks" : "Flagged: breaks " + breaking, left,
            y + 248, 0x8A1C12, false);
        CrateScreen.flat(graphics, font, left, y + APPLY_Y, right - left, instead.isEmpty() ? "Choose a substitute"
            : "Use " + new ItemStack(BuiltInRegistries.ITEM.get(ResourceLocation.parse(instead))).getHoverName()
                .getString(), mouseX, mouseY);
        CrateScreen.flat(graphics, font, left, y + UNDO_Y, right - left, "Keep this item", mouseX, mouseY);
    }

    private static String capital(String text) {
        return text.isEmpty() ? text : Character.toUpperCase(text.charAt(0)) + text.substring(1);
    }

    private void item(GuiGraphics graphics, ItemStack stack, int sx, int sy, int mouseX, int mouseY,
                      List<Component> tip) {
        if (stack.isEmpty()) return;
        graphics.renderItem(stack, sx + 1, sy + 1);
        graphics.renderItemDecorations(font, stack, sx + 1, sy + 1);
        if (over(mouseX, mouseY, sx, sy)) tip.addAll(Tips.item(stack));
    }

    /** What the item is and does, in a few lines. */
    private List<String> facts() {
        List<String> out = new ArrayList<>();
        jobs.stream().filter(j -> j.machines().stream().anyMatch(m -> m.is(chosen.getItem())))
            .forEach(j -> out.add("Does " + kindName(j.type()).toLowerCase(Locale.ROOT)));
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
        if (button(mouseX, mouseY, x, y + 1, 18)) { step(-1); return true; }
        if (button(mouseX, mouseY, x + 18, y + 1, 18)) { step(1); return true; }
        if (tabled() && mouseY >= y + 18) return lootClicked(mouseX, mouseY, button);
        if (mouseX < x + LEFT && mouseY < y + UNDO_Y) return kindClicked(mouseX, mouseY);
        boolean undo = RecipeChanges.applied() && button(mouseX, mouseY, x + LEFT - 6 - HALF, y + UNDO_Y, HALF);
        if (undo || button(mouseX, mouseY, x + 6, y + UNDO_Y, RecipeChanges.applied() ? HALF : LEFT - 12)) {
            PacketDistributor.sendToServer(new CratePackets.Apply(!undo));
            return true;
        }
        int left = x + LEFT + 6, right = x + MIDDLE - 6;
        if (button(mouseX, mouseY, left, y + PAGER_Y, 20)) { turn(-1); return true; }
        if (button(mouseX, mouseY, right - 20, y + PAGER_Y, 20)) { turn(1); return true; }
        int column = (int) Math.floor((mouseX - left) / 18), row = (int) Math.floor((mouseY - y - GRID_Y) / 18);
        if (column >= 0 && column < COLUMNS && row >= 0 && row < ROWS) {
            int at = page * COLUMNS * ROWS + row * COLUMNS + column;
            if (at >= found.size()) return true;
            ItemStack picked = found.get(at);
            if (naming) {
                name(picked);
            } else if (!picking) {
                open(picked, button == 1 ? USED : MADE);
                // what the chosen kind makes opens on that kind's recipes
                Machines.Job job = job();
                var tabs = tabs();
                for (int i = 0; job != null && view == MADE && i < tabs.size(); i++) {
                    if (tabs.get(i).key().equals(job.type())) tab = i;
                }
            } else if (!picked.is(chosen.getItem())) {
                removals.flag(id(chosen).toString(), id(picked).toString());
                read();
            }
            if (picking) {
                picking = false;
                filter();
            }
            return true;
        }
        return !chosen.isEmpty() && detailClicked(mouseX, mouseY, button);
    }

    private boolean detailClicked(double mouseX, double mouseY, int button) {
        int left = x + MIDDLE + 6, right = x + WIDTH - 6;
        if (mouseX < left || mouseX >= right) return false;
        if (mouseY >= y + VIEWS_Y && mouseY < y + VIEWS_Y + 22) {
            open(chosen, Math.min(MAKES, (int) ((mouseX - left) * 3 / (right - left + 1))));
            return true;
        }
        var tabs = tabs();
        for (int i = 0; i < tabs.size(); i++) {
            if (!over(mouseX, mouseY, left + i * 19, y + TABS_Y)) continue;
            if (button == 1 && !tabs.get(i).icon().isEmpty()) {
                open(tabs.get(i).icon(), MADE);
            } else {
                tab = i;
                way = 0;
                sieve.reset();
            }
            return true;
        }
        var ways = ways();
        if (!ways.isEmpty()) {
            if (button(mouseX, mouseY, left, y + WAY_Y, 20)) { way--; return true; }
            if (button(mouseX, mouseY, right - 20, y + WAY_Y, 20)) { way++; return true; }
            if (sieving() || converting()) {
                if (button(mouseX, mouseY, left, y + LAYOUT_Y, right - left)) {
                    closed = false;
                    return true;
                }
            } else {
            var recipe = ways.get(Math.floorMod(way, ways.size()));
            for (int i = 0; i < Recipes.SLOTS; i++) {
                ItemStack in = turnOf(recipe.slots().get(i));
                if (!in.isEmpty() && over(mouseX, mouseY, left + i % 3 * 18, y + LAYOUT_Y + i / 3 * 18)) {
                    open(in, button == 1 ? USED : MADE);
                    return true;
                }
            }
            if (!recipe.result().isEmpty() && over(mouseX, mouseY, left + 90, y + LAYOUT_Y + 18)) {
                open(recipe.result(), button == 1 ? USED : MADE);
                return true;
            }
            }
        }
        String key = id(chosen).toString();
        if (mouseY >= y + UNDO_Y && mouseY < y + UNDO_Y + 16) {
            if (removals.flagged(key)) removals.keep(key);
            else removals.flag(key, "");
        } else if (removals.flagged(key) && mouseY >= y + APPLY_Y && mouseY < y + APPLY_Y + 16) {
            picking = true;
            naming = false;
            filter();
            return true;
        } else {
            return false;
        }
        picking = false;
        read();
        if (flaggedOnly) filter();
        return true;
    }

    void scroll(double mouseX, double mouseY, double amount) {
        int step = -(int) Math.signum(amount);
        if (step == 0) return;
        if (Enchanting.TYPE.equals(openTable())) enchant.scroll(mouseX, step);
        else if (tabled() && converting()) conversions.scroll(step);
        else if (tabled()) sieve.scroll(step);
        else if (mouseX >= x + MIDDLE) way += step;
        else if (mouseX >= x + LEFT) turn(step);
        else kindTop += step;
    }
}
