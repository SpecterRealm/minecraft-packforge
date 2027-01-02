package dev.packforge.creator;

import net.minecraft.core.component.DataComponents;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.network.chat.Component;
import net.minecraft.world.effect.MobEffectInstance;
import net.minecraft.world.effect.MobEffectUtil;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.Items;
import net.minecraft.world.item.alchemy.PotionBrewing;
import net.minecraft.world.item.alchemy.PotionContents;

import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.WeakHashMap;
import java.util.function.Supplier;

/**
 * What the brewing stand does. Brewing is no recipe the game lists, so this asks its brewing rules about every potion
 * with every ingredient, which takes in what mods add to them. A splash or lingering potion brews as the drinkable one
 * does, so those are one row each instead of every potion three times.
 */
public final class Brewing {
    public static final String TYPE = "minecraft:brewing";
    private static final Map<PotionBrewing, List<Recipes.Use>> READ = new WeakHashMap<>();

    private Brewing() {}

    public static synchronized List<Recipes.Use> all(PotionBrewing rules) {
        return READ.computeIfAbsent(rules, Brewing::read);
    }

    /** The kind, as the list of what makes things has it. */
    public static Machines.Job job(PotionBrewing rules) {
        return new Machines.Job(TYPE, List.of(new ItemStack(Items.BREWING_STAND)),
            all(rules).stream().map(Recipes.Use::result).toList());
    }

    private static List<Recipes.Use> read(PotionBrewing rules) {
        List<Item> ingredients = BuiltInRegistries.ITEM.stream()
            .filter(i -> rules.isIngredient(new ItemStack(i))).toList();
        // one row for each bottle and what it becomes, with everything that does that
        Map<String, Row> rows = new LinkedHashMap<>();
        for (Item item : ingredients) {
            ItemStack ingredient = new ItemStack(item);
            String of = BuiltInRegistries.ITEM.getKey(item).toString();
            // what turns a bottle into another kind of bottle, whatever is in it
            for (Item bottle : List.of(Items.POTION, Items.SPLASH_POTION)) {
                ItemStack water = PotionContents.createItemStack(bottle,
                    BuiltInRegistries.POTION.getHolderOrThrow(net.minecraft.world.item.alchemy.Potions.WATER.unwrapKey()
                        .orElseThrow()));
                if (!rules.hasMix(water, ingredient)) continue;
                ItemStack made = rules.mix(ingredient, water);
                if (made.getItem() == bottle) continue;
                add(rows, "container/" + of, ingredient, () -> new Row(
                    named(new ItemStack(bottle), Component.literal(bottle == Items.POTION ? "Any potion"
                        : "Any splash potion")),
                    named(new ItemStack(made.getItem()), made.getItem() == Items.SPLASH_POTION
                        ? Component.literal("A splash one, to throw") : Component.literal("A lingering one, as a cloud")),
                    "1\nWhatever is in the bottle stays", new ArrayList<>()));
            }
            for (var potion : BuiltInRegistries.POTION.holders().toList()) {
                ItemStack from = PotionContents.createItemStack(Items.POTION, potion);
                if (!rules.hasMix(from, ingredient)) continue;
                ItemStack made = rules.mix(ingredient, from);
                if (made.getItem() != Items.POTION) continue;
                String to = made.getOrDefault(DataComponents.POTION_CONTENTS, PotionContents.EMPTY).potion()
                    .flatMap(p -> p.unwrapKey()).map(k -> k.location().toString()).orElse(of);
                add(rows, potion.key().location() + "/" + to, ingredient,
                    () -> new Row(told(from), told(made), effects(made), new ArrayList<>()));
            }
        }
        return rows.entrySet().stream().map(e -> use(e.getKey(), e.getValue())).toList();
    }

    private record Row(ItemStack bottle, ItemStack made, String note, List<ItemStack> add) {}

    private static void add(Map<String, Row> rows, String id, ItemStack ingredient, Supplier<Row> row) {
        rows.computeIfAbsent(id, i -> row.get()).add().add(ingredient.copy());
    }

    static ItemStack named(ItemStack stack, Component name) {
        stack.set(DataComponents.CUSTOM_NAME, name.copy().withStyle(style -> style.withItalic(false)));
        return stack;
    }

    /** The longer and stronger potions have the plain one's name, so theirs says which they are. */
    private static ItemStack told(ItemStack potion) {
        var contents = potion.getOrDefault(DataComponents.POTION_CONTENTS, PotionContents.EMPTY);
        String path = contents.potion().flatMap(p -> p.unwrapKey()).map(k -> k.location().getPath()).orElse("");
        String more = path.startsWith("long_") ? " (longer)" : path.startsWith("strong_") ? " (stronger)" : "";
        return more.isEmpty() ? potion : named(potion.copy(), Component.literal(potion.getHoverName().getString() + more));
    }

    private static String effects(ItemStack potion) {
        StringBuilder note = new StringBuilder("1");
        var contents = potion.getOrDefault(DataComponents.POTION_CONTENTS, PotionContents.EMPTY);
        for (MobEffectInstance effect : contents.getAllEffects()) {
            note.append('\n').append(effect.getEffect().value().getDisplayName().getString());
            if (effect.getAmplifier() > 0) note.append(" level ").append(effect.getAmplifier() + 1);
            if (!effect.getEffect().value().isInstantenous()) {
                note.append(", for ").append(MobEffectUtil.formatDuration(effect, 1, 20).getString());
            }
        }
        if (note.length() == 1) note.append("\nNo effect yet: brew more into it");
        return note.toString();
    }

    private static Recipes.Use use(String id, Row row) {
        List<List<ItemStack>> slots = new ArrayList<>(Collections.nCopies(Recipes.SLOTS, List.of()));
        slots.set(0, List.of(row.bottle()));
        slots.set(1, List.copyOf(row.add()));
        return new Recipes.Use("brewing/" + id, TYPE, "brewing", row.note(), new ItemStack(Items.BREWING_STAND),
            row.made(), slots, false, 1, List.of(row.made()));
    }
}
