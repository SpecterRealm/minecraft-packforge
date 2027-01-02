package dev.packforge.creator;

import net.minecraft.core.Holder;
import net.minecraft.core.component.DataComponents;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.resources.ResourceKey;
import net.minecraft.world.effect.MobEffect;
import net.minecraft.world.effect.MobEffects;
import net.minecraft.world.entity.EquipmentSlot;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.entity.ai.attributes.Attribute;
import net.minecraft.world.entity.ai.attributes.AttributeModifier;
import net.minecraft.world.entity.ai.attributes.Attributes;
import net.minecraft.world.item.ArmorItem;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.Items;
import net.minecraft.world.item.enchantment.Enchantment;
import net.minecraft.world.item.enchantment.Enchantments;
import net.minecraft.world.item.enchantment.ItemEnchantments;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/** The places a player holds and wears things, what can go in each, and what an item does there. */
public final class Gear {
    public enum Place {
        HEAD("Head", EquipmentSlot.HEAD), CHEST("Chest", EquipmentSlot.CHEST), LEGS("Legs", EquipmentSlot.LEGS),
        FEET("Feet", EquipmentSlot.FEET), HAND("In hand", EquipmentSlot.MAINHAND),
        OFF_HAND("Off hand", EquipmentSlot.OFFHAND);

        public final String label;
        public final EquipmentSlot slot;

        Place(String label, EquipmentSlot slot) {
            this.label = label;
            this.slot = slot;
        }
    }

    private Gear() {}

    /** What a beacon gives, each up to the level it can give it. */
    public enum Beacon {
        SPEED(MobEffects.MOVEMENT_SPEED, 2), HASTE(MobEffects.DIG_SPEED, 2), RESISTANCE(MobEffects.DAMAGE_RESISTANCE, 2),
        JUMP(MobEffects.JUMP, 2), STRENGTH(MobEffects.DAMAGE_BOOST, 2), REGENERATION(MobEffects.REGENERATION, 1);

        public final Holder<MobEffect> effect;
        public final int most;

        Beacon(Holder<MobEffect> effect, int most) {
            this.effect = effect;
            this.most = most;
        }
    }

    /**
     * Whether the item is offered for the place. Armor goes where the game lets it; the hand takes tools and weapons,
     * which are the items that wear out or hit harder than a fist; the off hand takes anything.
     */
    public static boolean offered(Place place, ItemStack stack, LivingEntity wearer) {
        if (stack.isEmpty()) return false;
        if (place.slot.isArmor()) return stack.canEquip(place.slot, wearer);
        if (place == Place.OFF_HAND) return true;
        return !stack.canEquip(EquipmentSlot.HEAD, wearer) && !stack.canEquip(EquipmentSlot.CHEST, wearer)
            && !stack.canEquip(EquipmentSlot.LEGS, wearer) && !stack.canEquip(EquipmentSlot.FEET, wearer)
            && (stack.isDamageableItem() || stats(stack, EquipmentSlot.MAINHAND).containsKey("Attack damage"));
    }

    public static List<ItemStack> offered(Place place, LivingEntity wearer) {
        return BuiltInRegistries.ITEM.stream().filter(i -> i != Items.AIR).map(ItemStack::new)
            .filter(s -> offered(place, s, wearer)).toList();
    }

    /**
     * What the player has with these worn and held, in the order of {@link Place}: the totals of their attribute
     * modifiers, the mining speed of the tool in hand, and what a hit of 10 does through the armor and Protection.
     */
    public static Map<String, Double> totals(List<ItemStack> worn) {
        return totals(worn, Map.of());
    }

    /** The same under the beacon effects switched on, each at its level. */
    public static Map<String, Double> totals(List<ItemStack> worn, Map<Beacon, Integer> effects) {
        record Sum(double[] parts) {}
        Map<Holder<Attribute>, Sum> sums = new LinkedHashMap<>();
        for (Place place : Place.values()) {
            worn.get(place.ordinal()).forEachModifier(place.slot, (attribute, modifier) -> {
                double[] p = sums.computeIfAbsent(attribute, a -> new Sum(new double[] {0, 0, 1})).parts();
                switch (modifier.operation()) {
                    case ADD_VALUE -> p[0] += modifier.amount();
                    case ADD_MULTIPLIED_BASE -> p[1] += modifier.amount();
                    case ADD_MULTIPLIED_TOTAL -> p[2] *= 1 + modifier.amount();
                }
            });
        }
        effects.forEach((beacon, level) -> beacon.effect.value().createModifiers(level - 1, (attribute, modifier) -> {
            double[] p = sums.computeIfAbsent(attribute, a -> new Sum(new double[] {0, 0, 1})).parts();
            switch (modifier.operation()) {
                case ADD_VALUE -> p[0] += modifier.amount();
                case ADD_MULTIPLIED_BASE -> p[1] += modifier.amount();
                case ADD_MULTIPLIED_TOTAL -> p[2] *= 1 + modifier.amount();
            }
        }));
        java.util.function.BiFunction<Holder<Attribute>, Double, Double> total = (attribute, base) -> {
            Sum sum = sums.remove(attribute);
            return sum == null ? base : (base + sum.parts()[0]) * (1 + sum.parts()[1]) * sum.parts()[2];
        };
        Map<String, Double> out = new LinkedHashMap<>();
        double armor = total.apply(Attributes.ARMOR, 0.0), toughness = total.apply(Attributes.ARMOR_TOUGHNESS, 0.0);
        out.put("Armor", armor);
        out.put("Toughness", toughness);
        out.put("Knockback held %", 100 * total.apply(Attributes.KNOCKBACK_RESISTANCE, 0.0));
        out.put("Health", total.apply(Attributes.MAX_HEALTH, 20.0));
        out.put("Attack damage",
            total.apply(Attributes.ATTACK_DAMAGE, 1.0) + sharpness(worn.get(Place.HAND.ordinal())));
        out.put("Attack speed", total.apply(Attributes.ATTACK_SPEED, 4.0));
        out.put("Movement %", 1000 * total.apply(Attributes.MOVEMENT_SPEED, 0.1));
        double efficiency = total.apply(Attributes.MINING_EFFICIENCY, 0.0);
        var tool = worn.get(Place.HAND.ordinal()).get(DataComponents.TOOL);
        double mining = tool == null ? 1 : tool.rules().stream().flatMap(r -> r.speed().stream())
            .max(Float::compare).orElse(1f);
        // Haste and what it does to digging are code, not an attribute
        out.put("Mining speed", (mining > 1 ? mining + efficiency : mining)
            * (1 + 0.2 * effects.getOrDefault(Beacon.HASTE, 0)));

        int protection = 0;
        for (Place place : Place.values()) {
            if (!place.slot.isArmor()) continue;
            for (var entry : enchantments(worn.get(place.ordinal())).entrySet()) {
                if (entry.getKey().is(Enchantments.PROTECTION)) protection += entry.getIntValue();
            }
        }
        double blocked = Math.min(20, Math.max(armor / 5, armor - 10 / (2 + toughness / 4))) / 25;
        out.put("A hit of 10 does", 10 * (1 - blocked) * (1 - Math.min(20, protection) / 25.0)
            * (1 - 0.2 * effects.getOrDefault(Beacon.RESISTANCE, 0)));
        // one health every 50 ticks at the only level a beacon gives
        if (effects.containsKey(Beacon.REGENERATION)) out.put("Heals a second", 0.4);

        // whatever else the gear or its enchantments change
        sums.forEach((attribute, sum) -> out.put(
            net.minecraft.network.chat.Component.translatable(attribute.value().getDescriptionId()).getString(),
            total(attribute.value().getDefaultValue(), sum.parts())));
        return out;
    }

    /** The totals of a player with nothing on. */
    public static Map<String, Double> bare() {
        return totals(java.util.Collections.nCopies(Place.values().length, ItemStack.EMPTY));
    }

    /** What a bare player has of a stat the totals name, or null for a name no attribute has. */
    public static Double bare(String stat) {
        Double known = bare().get(stat);
        if (known != null) return known;
        return BuiltInRegistries.ATTRIBUTE.stream()
            .filter(a -> net.minecraft.network.chat.Component.translatable(a.getDescriptionId()).getString().equals(stat))
            .map(Attribute::getDefaultValue).findFirst().orElse(null);
    }

    private static double total(double base, double[] parts) { return (base + parts[0]) * (1 + parts[1]) * parts[2]; }

    /** An enchantment already on the item that the game does not allow beside this one, or null. */
    public static Holder<Enchantment> clash(ItemStack stack, Holder<Enchantment> enchantment) {
        return enchantments(stack).keySet().stream()
            .filter(on -> !on.equals(enchantment) && !Enchantment.areCompatible(on, enchantment))
            .findFirst().orElse(null);
    }

    public static int level(ItemStack stack, ResourceKey<Enchantment> key) {
        return enchantments(stack).entrySet().stream().filter(e -> e.getKey().is(key))
            .mapToInt(e -> e.getIntValue()).findFirst().orElse(0);
    }

    /** What Sharpness adds to a melee hit; the game applies it as damage, not as an attribute. */
    private static double sharpness(ItemStack stack) {
        int level = level(stack, Enchantments.SHARPNESS);
        return level == 0 ? 0 : 0.5 * level + 0.5;
    }

    public static ItemEnchantments enchantments(ItemStack stack) {
        return stack.getOrDefault(DataComponents.ENCHANTMENTS, ItemEnchantments.EMPTY);
    }

    /**
     * What the item does in the slot, by name. Damage and attack speed are the player's totals with it; a name that ends
     * in " x" is a share the item multiplies the stat by, on top of one.
     */
    public static Map<String, Double> stats(ItemStack stack, EquipmentSlot slot) {
        Map<String, Double> out = new LinkedHashMap<>();
        if (stack.isEmpty()) return out;
        stack.forEachModifier(slot, (attribute, modifier) -> {
            String name = net.minecraft.network.chat.Component.translatable(attribute.value().getDescriptionId())
                .getString();
            boolean added = modifier.operation() == AttributeModifier.Operation.ADD_VALUE;
            var id = attribute.unwrapKey().map(k -> k.location().getPath()).orElse("");
            double base = 0, scale = 1;
            if (id.endsWith("armor")) name = "Armor";
            if (id.endsWith("armor_toughness")) name = "Toughness";
            if (id.endsWith("knockback_resistance")) { name = "Knockback held %"; scale = 100; }
            if (id.endsWith("max_health")) name = "Health";
            if (id.endsWith("movement_speed")) { name = "Movement %"; scale = added ? 1000 : 1; }
            if (id.endsWith("attack_damage")) { name = "Attack damage"; base = 1; }
            if (id.endsWith("attack_speed")) { name = "Attack speed"; base = 4; }
            if (!added) name += " x";
            out.merge(name, scale * modifier.amount() + (out.containsKey(name) ? 0 : added ? base : 0), Double::sum);
        });
        var tool = stack.get(DataComponents.TOOL);
        if (tool != null) {
            tool.rules().stream().flatMap(r -> r.speed().stream()).max(Float::compare)
                .ifPresent(speed -> out.put("Mining speed", (double) speed));
        }
        if (slot == EquipmentSlot.MAINHAND && out.containsKey("Attack damage")) {
            out.merge("Attack damage", sharpness(stack), Double::sum);
        }
        if (stack.isDamageableItem()) {
            double durability = stack.getMaxDamage() - stack.getDamageValue();
            out.put("Durability", durability);
            int unbreaking = level(stack, Enchantments.UNBREAKING);
            if (unbreaking > 0) {
                // the game's chance that a use costs durability, which is higher for armor
                double costs = stack.getItem() instanceof ArmorItem ? 0.6 + 0.4 / (unbreaking + 1)
                    : 1.0 / (unbreaking + 1);
                out.put("Lasts about", (double) Math.round(durability / costs));
            }
        }
        // what Efficiency adds is part of the mining speed, not a stat of its own
        Double efficiency = out.remove(net.minecraft.network.chat.Component
            .translatable(Attributes.MINING_EFFICIENCY.value().getDescriptionId()).getString());
        if (efficiency != null && out.containsKey("Mining speed")) {
            out.merge("Mining speed", efficiency, Double::sum);
        }
        int enchant = stack.getItem().getEnchantmentValue(stack);
        if (enchant > 0) out.put("Enchantability", (double) enchant);
        return out;
    }
}
