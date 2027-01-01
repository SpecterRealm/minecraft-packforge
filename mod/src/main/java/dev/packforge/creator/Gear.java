package dev.packforge.creator;

import net.minecraft.core.component.DataComponents;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.world.entity.EquipmentSlot;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.entity.ai.attributes.AttributeModifier;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.Items;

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

    /** What the item does in the slot, by name. Damage and attack speed are the player's totals with it. */
    public static Map<String, Double> stats(ItemStack stack, EquipmentSlot slot) {
        Map<String, Double> out = new LinkedHashMap<>();
        if (stack.isEmpty()) return out;
        stack.forEachModifier(slot, (attribute, modifier) -> {
            String name = net.minecraft.network.chat.Component.translatable(attribute.value().getDescriptionId())
                .getString();
            boolean added = modifier.operation() == AttributeModifier.Operation.ADD_VALUE;
            var id = attribute.unwrapKey().map(k -> k.location().getPath()).orElse("");
            double base = 0;
            if (id.endsWith("attack_damage")) { name = "Attack damage"; base = 1; }
            if (id.endsWith("attack_speed")) { name = "Attack speed"; base = 4; }
            if (!added) name += " x";
            out.merge(name, modifier.amount() + (out.containsKey(name) ? 0 : added ? base : 0), Double::sum);
        });
        var tool = stack.get(DataComponents.TOOL);
        if (tool != null) {
            tool.rules().stream().flatMap(r -> r.speed().stream()).max(Float::compare)
                .ifPresent(speed -> out.put("Mining speed", (double) speed));
        }
        if (stack.isDamageableItem()) out.put("Durability", (double) (stack.getMaxDamage() - stack.getDamageValue()));
        int enchant = stack.getItem().getEnchantmentValue(stack);
        if (enchant > 0) out.put("Enchantability", (double) enchant);
        return out;
    }
}
