package dev.packforge.creator.client;

import net.minecraft.client.gui.screens.Screen;
import dev.packforge.creator.CrateMenu;
import dev.packforge.creator.CratePackets;
import dev.packforge.creator.Gear;
import dev.packforge.creator.Uses;
import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.Font;
import net.minecraft.client.gui.GuiGraphics;
import net.minecraft.client.gui.components.Button;
import net.minecraft.client.gui.components.EditBox;
import net.minecraft.client.gui.screens.inventory.InventoryScreen;
import net.minecraft.client.resources.language.I18n;
import net.minecraft.core.Holder;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.core.registries.Registries;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.world.inventory.InventoryMenu;
import net.minecraft.tags.EnchantmentTags;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.enchantment.Enchantment;
import net.neoforged.neoforge.network.PacketDistributor;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.Comparator;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;

/**
 * Trying gear, in three columns: the places to wear and hold things; what fits the chosen one, a page at a time, over
 * the enchantments of what is there; and what the item does beside what the player has in everything. Nothing in the
 * middle moves when a number changes, so that a second click lands where the first one did.
 */
final class GearTab {
    private static final int COLUMNS = 9, ROWS = 7, LEFT = 100, MIDDLE = 274, WIDTH = ItemsTab.WIDTH, GRID_Y = 26, LINE = 11;
    private static final int PAGER_Y = 153, MODIFIERS_Y = 169, ENCHANT_Y = 183, LINES = (294 - ENCHANT_Y) / LINE;
    private static final int[] SLOT_Y = {24, 42, 60, 78, 102, 120};
    private static Gear.Place place = Gear.Place.HEAD;

    static final Map<String, String> SHORT = Map.of("Knockback held %", "Knockback %",
        "A hit of 10 does", "Hit of 10", "Attack damage", "Attack dmg", "Submerged Mining Speed", "Underwater dig",
        "Attack speed", "Swings a sec");
    private static final Set<String> ARMOR_LINES = Set.of("Armor", "Toughness", "A hit of 10 does"),
        HAND_LINES = Set.of("Attack damage", "Attack speed", "Mining speed");

    private final CrateMenu menu;
    private final Font font;
    private List<ItemStack> offered = List.of(), found = List.of();
    private int x, y, page, enchantTop;
    /** The beacon effects tried on, kept while the game runs; only the numbers here change, not the player. */
    private static final Map<Gear.Beacon, Integer> effects = new java.util.EnumMap<>(Gear.Beacon.class);
    private static final int EFFECTS_Y = 219, MINES_WIDE = 23, MINES_ROWS = 13;
    /** Whether the blocks the tool in the place drops are laid over the page. */
    private boolean mining;
    private int mineTop, mineRows;
    /** Where the lines that open it were last drawn. */
    private int usesFrom, usesTo;
    private List<Holder.Reference<Enchantment>> fits = List.of();
    final EditBox search;
    private final Button takeOff, takeAll;

    GearTab(CrateMenu menu, Font font) {
        this.menu = menu;
        this.font = font;
        search = new EditBox(font, 0, 0, WIDTH, 16, Component.literal("Search gear"));
        search.setHint(Component.literal("Search gear"));
        search.setResponder(text -> filter());
        takeAll = Button.builder(Component.literal("Take off all"), b -> {
            for (Gear.Place at : Gear.Place.values()) {
                if (!worn(at).isEmpty()) equip(at, "");
            }
        }).size(LEFT - 12, 18).tooltip(net.minecraft.client.gui.components.Tooltip.create(
            Component.literal("Moves everything worn and held into your inventory"))).build();
        takeOff = Button.builder(Component.literal("Take off"), b -> equip(place, "")).size(LEFT - 12, 18)
            .tooltip(net.minecraft.client.gui.components.Tooltip.create(
                Component.literal("Moves what is there into your inventory"))).build();
    }

    List<net.minecraft.client.gui.components.AbstractWidget> place(int x, int y) {
        this.x = x;
        this.y = y;
        search.setX(x);
        search.setY(y + 1);
        takeOff.setX(x + 6);
        takeOff.setY(y + 256);
        takeAll.setX(x + 6);
        takeAll.setY(y + 276);
        choose(place);
        return List.of(search, takeOff, takeAll);
    }

    void show(boolean visible) {
        mining = false;
        search.visible = visible;
        takeOff.visible = visible;
        takeAll.visible = visible;
    }

    void choose(Gear.Place next) {
        place = next;
        enchantTop = 0;
        mining = false;
        offered = Gear.offered(place, Minecraft.getInstance().player);
        filter();
    }

    private void filter() {
        String wanted = search.getValue().strip().toLowerCase(Locale.ROOT);
        found = offered.stream().filter(s -> wanted.isEmpty() || CrateMenu.matches(s, wanted)).toList();
        page = 0;
    }

    private int pages() { return Math.max(1, (found.size() + COLUMNS * ROWS - 1) / (COLUMNS * ROWS)); }

    /** The enchantments the item in the place takes, with those already on it even if it would not. */
    private List<Holder.Reference<Enchantment>> enchantments() {
        ItemStack stack = worn(place);
        if (stack.isEmpty()) return List.of();
        var on = Gear.enchantments(stack);
        return Minecraft.getInstance().level.registryAccess().registryOrThrow(Registries.ENCHANTMENT).holders()
            .filter(e -> stack.supportsEnchantment(e) || on.getLevel(e) > 0)
            .sorted(Comparator.comparing(e -> e.value().description().getString()))
            .toList();
    }

    private List<ItemStack> all() {
        return Arrays.stream(Gear.Place.values()).map(this::worn).toList();
    }

    private ItemStack worn(Gear.Place at) {
        var player = Minecraft.getInstance().player;
        return switch (at) {
            case HAND -> player.getInventory().getSelected();
            case OFF_HAND -> menu.getSlot(CrateMenu.OFF_HAND).getItem();
            default -> menu.getSlot(CrateMenu.WORN + at.ordinal()).getItem();
        };
    }

    private void equip(Gear.Place at, String item) {
        PacketDistributor.sendToServer(new CratePackets.Equip(menu.containerId, at.ordinal(), item));
    }

    void render(GuiGraphics graphics, int mouseX, int mouseY) {
        takeOff.visible = takeAll.visible = !mining;
        if (mining) {
            mines(graphics, mouseX, mouseY);
            return;
        }
        takeOff.active = !worn(place).isEmpty();
        takeAll.active = all().stream().anyMatch(s -> !s.isEmpty());
        CrateScreen.panel(graphics, x, y + 18, LEFT, ItemsTab.HEIGHT - 18);
        CrateScreen.panel(graphics, x + LEFT, y + 18, MIDDLE - LEFT, ItemsTab.HEIGHT - 18);
        CrateScreen.panel(graphics, x + MIDDLE, y + 18, WIDTH - MIDDLE, ItemsTab.HEIGHT - 18);
        for (Gear.Place at : Gear.Place.values()) {
            int sx = x + 6, sy = y + SLOT_Y[at.ordinal()];
            CrateScreen.slot(graphics, sx, sy);
            if (at == place) graphics.fill(sx + 1, sy + 1, sx + 17, sy + 17, 0xFFB676F0);
            if (worn(at).isEmpty()) shadow(graphics, at, sx + 1, sy + 1);
            else graphics.renderItem(worn(at), sx + 1, sy + 1);
        }
        InventoryScreen.renderEntityInInventoryFollowsMouse(graphics, x + 30, y + 26, x + 96, y + 180, 48, 0.0625f,
            mouseX, mouseY, Minecraft.getInstance().player);
        graphics.drawString(font, place.label, x + 6, y + 196, 0x404040, false);
        graphics.drawString(font, found.size() + " to pick", x + 6, y + 208, 0x666666, false);

        effects(graphics, mouseX, mouseY);

        ItemStack hovered = ItemStack.EMPTY;
        for (int i = 0; i < COLUMNS * ROWS; i++) {
            int sx = x + LEFT + 6 + i % COLUMNS * 18, sy = y + GRID_Y - 2 + i / COLUMNS * 18, at = page * COLUMNS * ROWS + i;
            CrateScreen.slot(graphics, sx, sy);
            if (at >= found.size()) continue;
            ItemStack stack = found.get(at);
            if (stack.is(worn(place).getItem())) graphics.fill(sx + 1, sy + 1, sx + 17, sy + 17, 0xFFB676F0);
            graphics.renderItem(stack, sx + 1, sy + 1);
            if (over(mouseX, mouseY, sx, sy)) hovered = stack;
        }
        for (Gear.Place at : Gear.Place.values()) {
            if (over(mouseX, mouseY, x + 6, y + SLOT_Y[at.ordinal()]) && !worn(at).isEmpty()) {
                List<Component> lines = new ArrayList<>(Screen.getTooltipFromItem(Minecraft.getInstance(), worn(at)));
                lines.add(Tips.mod(worn(at)));
                graphics.renderComponentTooltip(font, lines, mouseX, mouseY);
            }
        }
        pager(graphics, mouseX, mouseY);
        modifiers(graphics, mouseX, mouseY);
        stats(graphics, hovered, mouseX, mouseY);
    }

    /** The game's faint outline of what an empty place is for. */
    private static void shadow(GuiGraphics graphics, Gear.Place at, int x, int y) {
        ResourceLocation outline = switch (at) {
            case HEAD -> InventoryMenu.EMPTY_ARMOR_SLOT_HELMET;
            case CHEST -> InventoryMenu.EMPTY_ARMOR_SLOT_CHESTPLATE;
            case LEGS -> InventoryMenu.EMPTY_ARMOR_SLOT_LEGGINGS;
            case FEET -> InventoryMenu.EMPTY_ARMOR_SLOT_BOOTS;
            case HAND -> ResourceLocation.withDefaultNamespace("item/empty_slot_pickaxe");
            case OFF_HAND -> InventoryMenu.EMPTY_ARMOR_SLOT_SHIELD;
        };
        graphics.blit(x, y, 0, 16, 16, Minecraft.getInstance().getTextureAtlas(InventoryMenu.BLOCK_ATLAS).apply(outline));
    }

    /**
     * The item's stats beside the player's totals. A total is green where it is better than a bare player's and red
     * where it is worse. With the mouse on a choice, both columns show it in place of what is there, and the colors say
     * what would change instead.
     */
    private void stats(GuiGraphics graphics, ItemStack hovered, int mouseX, int mouseY) {
        ItemStack now = worn(place), shown = hovered.isEmpty() ? now : hovered;
        int left = x + MIDDLE + 6, right = x + WIDTH - 6, item = right - 34, line = y + 24;
        String name = shown.isEmpty() ? "Nothing here" : shown.getHoverName().getString();
        graphics.drawString(font, font.plainSubstrByWidth(name, right - left), left, line, 0x202020, false);
        line += 10;
        if (!shown.isEmpty()) {
            String mod = BuiltInRegistries.ITEM.getKey(shown.getItem()).getNamespace();
            if (!shown.is(now.getItem())) mod += ", not on you";
            graphics.drawString(font, font.plainSubstrByWidth(mod, right - left), left, line, 0x6A2A9E, false);
        }
        line += 13;
        graphics.drawString(font, "Item", item - font.width("Item"), line, 0x666666, false);
        graphics.drawString(font, "You", right - font.width("You"), line, 0x666666, false);
        boolean overYou = mouseX >= right - 30 && mouseX < right && mouseY >= line - 1 && mouseY < line + 9;
        line += 11;
        String rowTip = null;
        List<Component> row = new ArrayList<>();

        List<ItemStack> before = all(), after = new ArrayList<>(before);
        if (!hovered.isEmpty()) after.set(place.ordinal(), hovered);
        var mine = Gear.stats(shown, place.slot);
        var old = hovered.isEmpty() ? mine : Gear.stats(now, place.slot);
        var with = Gear.totals(after, effects);
        var without = Gear.totals(before, effects);
        Set<String> names = new LinkedHashSet<>(with.keySet());
        names.addAll(mine.keySet());
        names.addAll(old.keySet());
        // what multiplies a stat goes on that stat's line
        Set<String> lineNames = new LinkedHashSet<>();
        names.forEach(n -> lineNames.add(n.endsWith(" x") ? n.substring(0, n.length() - 2) : n));
        for (String stat : lineNames) {
            if (!worth(stat, mine, old, with, without)) continue;
            graphics.drawString(font, font.plainSubstrByWidth(SHORT.getOrDefault(stat, stat), item - left - 22), left,
                line, 0x404040, false);
            Double value = mine.get(stat);
            if (value != null || old.containsKey(stat)) {
                String text = number(value == null ? 0 : value);
                double change = (value == null ? 0 : value) - old.getOrDefault(stat, 0.0);
                graphics.drawString(font, text, item - font.width(text), line, color(stat, change), false);
            }
            Double total = with.get(stat);
            if (total != null) {
                String text = number(total);
                Double bare = Gear.bare(stat);
                double change = hovered.isEmpty() ? total - (bare == null ? total : bare)
                    : total - without.getOrDefault(stat, total);
                graphics.drawString(font, text, right - font.width(text), line, color(stat, change), false);
                if (bare != null && mouseX >= left && mouseX < right && mouseY >= line - 1 && mouseY < line + 9) {
                    rowTip = stat;
                    row.add(Component.literal(stat + ": " + text));
                    row.add(Component.literal("Bare player: " + number(bare)).withColor(0x999999));
                }
            }
            if (value == null && mine.containsKey(stat + " x")) {
                String text = "x" + number(1 + mine.get(stat + " x"));
                graphics.drawString(font, text, item - font.width(text), line, 0x202020, false);
            }
            line += 10;
        }
        usesFrom = usesTo = 0;
        if (!shown.isEmpty()) line = uses(graphics, Uses.of(shown), left, right, line + 2, mouseX, mouseY);
        gives(graphics, shown, left, right, line + 3, mouseX, mouseY);
        if (rowTip != null) graphics.renderComponentTooltip(font, row, mouseX, mouseY);
        if (overYou) {
            List<Component> all = new ArrayList<>(List.of(Component.literal("You, in everything worn and held")));
            with.forEach((stat, total) -> all.add(Component.literal(SHORT.getOrDefault(stat, stat) + " "
                + number(total)).withColor(0x999999)));
            for (ItemStack stack : after) {
                for (var entry : Gear.enchantments(stack).entrySet()) {
                    all.add(Enchantment.getFullname(entry.getKey(), entry.getIntValue()));
                }
            }
            graphics.renderComponentTooltip(font, all, mouseX, mouseY);
        }
    }

    /** What the item's enchantments do, a line each; pointing at one explains it. */
    private void gives(GuiGraphics graphics, ItemStack shown, int left, int right, int from, int mouseX, int mouseY) {
        var on = Gear.enchantments(shown).entrySet().stream()
            .sorted(Comparator.comparing(e -> e.getKey().value().description().getString())).toList();
        int line = from, last = y + 294;
        List<Component> tip = null;
        for (int i = 0; i < on.size() && line + 10 <= last; i++) {
            var enchantment = on.get(i).getKey();
            if (line + 20 > last && i < on.size() - 1) {
                graphics.drawString(font, "and " + (on.size() - i) + " more", left, line, 0x666666, false);
                break;
            }
            String text = text(enchantment, "short", enchantment.value().description().getString());
            graphics.drawString(font, font.plainSubstrByWidth(text, right - left), left, line,
                enchantment.is(EnchantmentTags.CURSE) ? 0x8A1C12 : 0x6A2A9E, false);
            if (mouseX >= left && mouseX < right && mouseY >= line - 1 && mouseY < line + 9) {
                tip = List.of(Enchantment.getFullname(enchantment, on.get(i).getIntValue()), explained(enchantment));
            }
            line += 10;
        }
        if (tip != null) tooltip(graphics, tip, mouseX, mouseY);
    }

    /**
     * Words about an enchantment under its own name with {@code .desc} (the key mods commonly use) or {@code .short}.
     * Pack Forge has them for the game's own.
     */
    private static String text(Holder<Enchantment> enchantment, String kind, String otherwise) {
        String key = enchantment.unwrapKey()
            .map(k -> "enchantment." + k.location().getNamespace() + "." + k.location().getPath() + "." + kind)
            .orElse("");
        return I18n.exists(key) ? I18n.get(key) : otherwise;
    }

    private static Component explained(Holder<Enchantment> enchantment) {
        return Component.literal(text(enchantment, "desc", "Its mod gives no description.")).withColor(0xCCCCCC);
    }

    /** A tooltip whose long lines wrap. */
    private void tooltip(GuiGraphics graphics, List<Component> lines, int mouseX, int mouseY) {
        graphics.renderTooltip(font, lines.stream().flatMap(c -> font.split(c, 190).stream()).toList(), mouseX, mouseY);
    }

    /** The two buttons that turn the pages of the items. */
    private void pager(GuiGraphics graphics, int mouseX, int mouseY) {
        int left = x + LEFT + 6, right = x + MIDDLE - 6, up = y + PAGER_Y;
        for (int side : new int[] {left, right - 20}) {
            boolean over = pages() > 1 && mouseX >= side && mouseX < side + 20 && mouseY >= up && mouseY < up + 13;
            graphics.fill(side, up, side + 20, up + 13, 0xFF000000);
            graphics.fill(side + 1, up + 1, side + 19, up + 12, over ? 0xFF8034C4 : pages() > 1 ? 0xFF6A6A6A : 0xFF9A9A9A);
            String arrow = side == left ? "<" : ">";
            graphics.drawString(font, arrow, side + 10 - font.width(arrow) / 2, up + 3, 0xFFFFFF, false);
        }
        String text = (page + 1) + " of " + pages();
        graphics.drawString(font, text, (left + right - font.width(text)) / 2, up + 3, 0x404040, false);
    }

    /**
     * Whether a line belongs to the chosen place: what the place is about, what the item has, or what the choice under
     * the mouse would change.
     */
    private static boolean worth(String stat, Map<String, Double> mine, Map<String, Double> old,
                                 Map<String, Double> with, Map<String, Double> without) {
        return (place.slot.isArmor() ? ARMOR_LINES : HAND_LINES).contains(stat)
            || mine.containsKey(stat) || old.containsKey(stat) || mine.containsKey(stat + " x")
            || old.containsKey(stat + " x")
            || Math.abs(with.getOrDefault(stat, 0.0) - without.getOrDefault(stat, 0.0)) > 0.005;
    }

    /** What the item digs, what drops for it and what else it does; pointing at it lists the tiers. */
    private int uses(GuiGraphics graphics, Uses uses, int left, int right, int from, int mouseX, int mouseY) {
        if (uses.none()) return from;
        List<String> said = new ArrayList<>();
        if (!uses.digs().isEmpty()) {
            said.add("Digs: " + String.join(", ", uses.digs()));
            if (!uses.tiers().isEmpty()) said.add("Drops up to: " + uses.tier() + " tier");
        }
        if (!uses.actions().isEmpty()) said.add("Does: " + String.join(", ", uses.actions()));
        int line = from;
        for (String text : said) {
            for (var part : font.split(Component.literal(text), right - left)) {
                graphics.drawString(font, part, left, line, 0x202020, false);
                line += 10;
            }
        }
        if (!uses.tiers().isEmpty()) {
            usesFrom = from;
            usesTo = line;
        }
        if (!uses.tiers().isEmpty() && mouseX >= left && mouseX < right && mouseY >= from && mouseY < line) {
            List<Component> tip = new ArrayList<>(List.of(Component.literal("Blocks that need a tier")));
            for (Uses.Tier tier : uses.tiers()) {
                tip.add(Component.literal(tier.name() + ": " + (tier.gets() ? "drops" : "nothing drops"))
                    .withColor(tier.gets() ? 0x55FF55 : 0xFF5555));
                tip.add(Component.literal("  " + tier.examples()).withColor(0x999999));
            }
            tip.add(Component.literal("Click to see the blocks").withColor(0xAAAAAA));
            graphics.renderComponentTooltip(font, tip, mouseX, mouseY);
        }
        return line;
    }

    /** The six things a beacon gives, three to a row, under the names of what is chosen. */
    private void effects(GuiGraphics graphics, int mouseX, int mouseY) {
        for (Gear.Beacon beacon : Gear.Beacon.values()) {
            int[] at = effect(beacon);
            int level = effects.getOrDefault(beacon, 0);
            CrateScreen.slot(graphics, at[0], at[1]);
            if (level > 0) graphics.fill(at[0] + 1, at[1] + 1, at[0] + 17, at[1] + 17, 0xFFB676F0);
            graphics.blit(at[0] + 1, at[1] + 1, 0, 16, 16,
                Minecraft.getInstance().getMobEffectTextures().get(beacon.effect));
            if (level > 1) {
                graphics.pose().pushPose();
                graphics.pose().translate(0, 0, 200);
                graphics.drawString(font, "II", at[0] + 10, at[1] + 10, 0xFFFFFF, true);
                graphics.pose().popPose();
            }
            if (over(mouseX, mouseY, at[0], at[1])) {
                String name = beacon.effect.value().getDisplayName().getString();
                graphics.renderComponentTooltip(font, List.of(
                    Component.literal(name + (level == 0 ? ", off" : level == 1 ? " I" : " II")),
                    Component.literal("As from a beacon; only the numbers here change").withColor(0x999999)),
                    mouseX, mouseY);
            }
        }
    }

    private int[] effect(Gear.Beacon beacon) {
        return new int[] {x + 23 + beacon.ordinal() % 3 * 18, y + EFFECTS_Y + beacon.ordinal() / 3 * 18};
    }

    /** Every block that needs a tier and that the item digs, by tier, over the whole page. */
    private void mines(GuiGraphics graphics, int mouseX, int mouseY) {
        ItemStack stack = worn(place);
        Uses uses = Uses.of(stack);
        record Row(String heading, boolean gets, List<ItemStack> blocks) {}
        List<Row> rows = new ArrayList<>();
        for (Uses.Tier tier : uses.tiers()) {
            rows.add(new Row(tier.name() + " tier: " + (tier.gets() ? "drops" : "nothing drops") + " ("
                + tier.blocks().size() + ")", tier.gets(), List.of()));
            for (int i = 0; i < tier.blocks().size(); i += MINES_WIDE) {
                rows.add(new Row("", tier.gets(),
                    tier.blocks().subList(i, Math.min(tier.blocks().size(), i + MINES_WIDE))));
            }
        }
        mineRows = rows.size();
        mineTop = Math.max(0, Math.min(mineTop, mineRows - MINES_ROWS));
        CrateScreen.panel(graphics, x, y + 18, WIDTH, ItemsTab.HEIGHT - 18);
        graphics.drawString(font, font.plainSubstrByWidth(stack.getHoverName().getString() + " digs "
            + String.join(", ", uses.digs()), WIDTH - 40), x + 8, y + 25, 0x202020, false);
        CrateScreen.flat(graphics, font, x + WIDTH - 22, y + 22, 16, "X", mouseX, mouseY);
        List<Component> tip = null;
        for (int i = 0; i < MINES_ROWS && mineTop + i < mineRows; i++) {
            Row row = rows.get(mineTop + i);
            int line = y + 40 + i * 18;
            graphics.drawString(font, row.heading(), x + 8, line + 5, row.gets() ? 0x1E7A1E : 0xB02A20, false);
            for (int j = 0; j < row.blocks().size(); j++) {
                int sx = x + 8 + j * 18;
                CrateScreen.slot(graphics, sx, line);
                graphics.renderItem(row.blocks().get(j), sx + 1, line + 1);
                if (over(mouseX, mouseY, sx, line)) {
                    tip = List.of(row.blocks().get(j).getHoverName(), Tips.mod(row.blocks().get(j)));
                }
            }
        }
        if (mineRows > MINES_ROWS) {
            graphics.drawString(font, "Scroll for more", x + 8, y + ItemsTab.HEIGHT - 12, 0x666666, false);
        }
        if (tip != null) graphics.renderComponentTooltip(font, tip, mouseX, mouseY);
    }

    /** Green for better, red for worse; for a hit on the player less is better. */
    private static int color(String stat, double change) {
        if (Math.abs(change) < 0.005) return 0x202020;
        return (stat.startsWith("A hit") ? change < 0 : change > 0) ? 0x1E7A1E : 0xB02A20;
    }

    private void modifiers(GuiGraphics graphics, int mouseX, int mouseY) {
        int left = x + LEFT + 6, right = x + MIDDLE - 6, from = y + MODIFIERS_Y;
        graphics.fill(left, from, right, from + 1, 0xFF8B8B8B);
        graphics.drawString(font, "Modifiers", left, from + 4, 0x202020, false);
        fits = enchantments();
        enchantTop = Math.max(0, Math.min(enchantTop, fits.size() - LINES));
        if (fits.size() > LINES) {
            String more = (enchantTop + 1) + "-" + (enchantTop + LINES) + "/" + fits.size();
            graphics.drawString(font, more, right - font.width(more), from + 4, 0x666666, false);
        }
        ItemStack stack = worn(place);
        var on = Gear.enchantments(stack);
        if (fits.isEmpty()) {
            graphics.drawString(font, stack.isEmpty() ? "Pick an item first" : "None for this", left,
                y + ENCHANT_Y + 2, 0x666666, false);
            return;
        }
        for (int i = 0; i < LINES && enchantTop + i < fits.size(); i++) {
            var each = fits.get(enchantTop + i);
            int line = y + ENCHANT_Y + i * LINE, level = on.getLevel(each), most = each.value().getMaxLevel();
            var clash = level == 0 ? Gear.clash(stack, each) : null;
            boolean over = mouseX >= left && mouseX < right && mouseY >= line && mouseY < line + LINE;
            graphics.fill(left, line, right, line + LINE - 1, clash != null ? 0xFFB4B4B4
                : over ? 0xFF8034C4 : level > 0 ? 0xFFB676F0 : 0xFFAAAAAA);
            boolean curse = each.is(EnchantmentTags.CURSE);
            String name = each.value().description().getString();
            String state = level + "/" + most;
            int room = right - left - 7 - font.width(state);
            String cut = short_(name);
            if (font.width(cut) > room) cut = font.plainSubstrByWidth(cut, room - font.width("..")) + "..";
            int ink = clash != null ? 0x808080 : over ? 0xFFFFFF : curse ? 0x8A1C12 : 0x202020;
            graphics.drawString(font, cut, left + 2, line + 1, ink, false);
            graphics.drawString(font, state, right - 2 - font.width(state), line + 1, ink, false);
            if (over) {
                List<Component> tip = new ArrayList<>();
                tip.add(Component.literal(name + ", " + level + " of " + most));
                tip.add(explained(each));
                if (curse) tip.add(Component.literal("A curse").withColor(0xFF5555));
                if (clash != null) {
                    tip.add(Component.literal("Cannot go with " + clash.value().description().getString()
                        + ": take that off first").withColor(0xD9A441));
                } else {
                    tip.add(Component.literal("Click for the next level, right-click for the one below")
                        .withColor(0x999999));
                }
                tooltip(graphics, tip, mouseX, mouseY);
            }
        }
    }

    /** A name that fits the column; the whole of it is in the tooltip. */
    private static String short_(String name) {
        return name.replace("Curse of ", "").replace(" Protection", " Prot.");
    }

    static String number(double value) {
        String out = String.format(Locale.ROOT, "%.2f", value);
        return out.contains(".") ? out.replaceAll("0+$", "").replaceAll("\\.$", "") : out;
    }

    private static boolean over(double mouseX, double mouseY, int x, int y) {
        return mouseX >= x && mouseX < x + 18 && mouseY >= y && mouseY < y + 18;
    }

    boolean clicked(double mouseX, double mouseY, int button) {
        if (mining) {
            if (mouseX >= x + WIDTH - 22 && mouseX < x + WIDTH - 6 && mouseY >= y + 22 && mouseY < y + 35) {
                mining = false;
            }
            return true;
        }
        for (Gear.Beacon beacon : Gear.Beacon.values()) {
            int[] at = effect(beacon);
            if (!over(mouseX, mouseY, at[0], at[1])) continue;
            int level = Math.floorMod(effects.getOrDefault(beacon, 0) + (button == 1 ? -1 : 1), beacon.most + 1);
            if (level == 0) effects.remove(beacon);
            else effects.put(beacon, level);
            return true;
        }
        if (usesTo > usesFrom && mouseX >= x + MIDDLE + 6 && mouseX < x + WIDTH - 6 && mouseY >= usesFrom
                && mouseY < usesTo) {
            mining = true;
            mineTop = 0;
            return true;
        }
        for (Gear.Place at : Gear.Place.values()) {
            if (over(mouseX, mouseY, x + 6, y + SLOT_Y[at.ordinal()])) {
                choose(at);
                return true;
            }
        }
        int left = x + LEFT + 6, right = x + MIDDLE - 6;
        if (mouseX < left || mouseX >= right) return false;
        if (mouseY >= y + PAGER_Y && mouseY < y + PAGER_Y + 13) {
            if (mouseX < left + 20) turn(-1);
            else if (mouseX >= right - 20) turn(1);
            return true;
        }
        if (mouseY >= y + ENCHANT_Y) {
            int at = (int) Math.floor((mouseY - y - ENCHANT_Y) / LINE);
            if (at >= LINES || enchantTop + at >= fits.size()) return false;
            var picked = fits.get(enchantTop + at);
            int most = picked.value().getMaxLevel(), now = Gear.enchantments(worn(place)).getLevel(picked);
            PacketDistributor.sendToServer(new CratePackets.Enchant(menu.containerId, place.ordinal(),
                picked.key().location(), Math.floorMod(now + (button == 1 ? -1 : 1), most + 1)));
            return true;
        }
        int column = (int) Math.floor((mouseX - left) / 18), row = (int) Math.floor((mouseY - y - GRID_Y + 2) / 18);
        if (column < 0 || column >= COLUMNS || row < 0 || row >= ROWS) return false;
        int at = page * COLUMNS * ROWS + row * COLUMNS + column;
        if (at < found.size()) equip(place, BuiltInRegistries.ITEM.getKey(found.get(at).getItem()).toString());
        return true;
    }

    /** Past the last page is the first again. */
    private void turn(int by) {
        page = Math.floorMod(page + by, pages());
    }

    void scroll(double mouseX, double mouseY, double amount) {
        int step = -(int) Math.signum(amount);
        if (mining) {
            mineTop = Math.max(0, Math.min(mineTop + step, mineRows - MINES_ROWS));
            return;
        }
        if (mouseX < x + LEFT || mouseX >= x + MIDDLE) return;
        if (mouseY >= y + MODIFIERS_Y) {
            enchantTop = Math.max(0, Math.min(enchantTop + step, fits.size() - LINES));
        } else if (step != 0) {
            turn(step);
        }
    }
}
