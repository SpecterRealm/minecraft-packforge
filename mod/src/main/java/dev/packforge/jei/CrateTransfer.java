package dev.packforge.jei;

import dev.packforge.creator.Crate;
import dev.packforge.creator.CrateMenu;
import dev.packforge.creator.CratePackets;
import mezz.jei.api.constants.RecipeTypes;
import mezz.jei.api.gui.ingredient.IRecipeSlotsView;
import mezz.jei.api.recipe.RecipeType;
import mezz.jei.api.recipe.transfer.IRecipeTransferError;
import mezz.jei.api.recipe.transfer.IRecipeTransferHandler;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.inventory.MenuType;
import net.minecraft.world.item.crafting.CraftingRecipe;
import net.minecraft.world.item.crafting.RecipeHolder;
import net.neoforged.neoforge.network.PacketDistributor;

import java.util.Optional;

/** JEI's + button on a crafting recipe, with the Creator Kit Crate open: the server takes the items from the crate. */
class CrateTransfer implements IRecipeTransferHandler<CrateMenu, RecipeHolder<CraftingRecipe>> {
    @Override
    public Class<? extends CrateMenu> getContainerClass() { return CrateMenu.class; }

    @Override
    public Optional<MenuType<CrateMenu>> getMenuType() { return Optional.of(Crate.MENU.get()); }

    @Override
    public RecipeType<RecipeHolder<CraftingRecipe>> getRecipeType() { return RecipeTypes.CRAFTING; }

    @Override
    public IRecipeTransferError transferRecipe(CrateMenu menu, RecipeHolder<CraftingRecipe> recipe,
                                               IRecipeSlotsView slots, Player player, boolean all, boolean move) {
        if (move) PacketDistributor.sendToServer(new CratePackets.LayOut(menu.containerId, recipe.id(), all));
        return null;
    }
}
