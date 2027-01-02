package dev.packforge.creator.client;

import dev.packforge.creator.CrateMenu;
import net.minecraft.ChatFormatting;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.network.chat.Component;
import net.minecraft.world.item.ItemStack;

import java.util.List;

/** What an item says under the mouse: its name, and in blue the mod it comes from, as JEI has it. */
final class Tips {
    private Tips() {}

    static Component mod(ItemStack stack) {
        return Component.literal(CrateMenu.modName(BuiltInRegistries.ITEM.getKey(stack.getItem()).getNamespace()))
            .withStyle(ChatFormatting.BLUE, ChatFormatting.ITALIC);
    }

    static List<Component> item(ItemStack stack) {
        return List.of(stack.getHoverName(), mod(stack));
    }
}
