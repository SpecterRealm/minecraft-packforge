package dev.packforge.jei;

import dev.packforge.PackForge;
import dev.packforge.export.Exporters;
import mezz.jei.api.IModPlugin;
import mezz.jei.api.JeiPlugin;
import mezz.jei.api.constants.RecipeTypes;
import mezz.jei.api.registration.IRecipeTransferRegistration;
import mezz.jei.api.runtime.IJeiRuntime;
import net.minecraft.resources.ResourceLocation;

/** JEI calls this once every mod's plugin has registered its categories, catalysts and recipes. */
@JeiPlugin
public class PackForgeJeiPlugin implements IModPlugin {
    static volatile IJeiRuntime runtime;

    /** Types into JEI's search box and gives back what was there; null before JEI is ready. Client only. */
    public static String search(String text) {
        IJeiRuntime now = runtime;
        if (now == null) return null;
        String before = now.getIngredientFilter().getFilterText();
        now.getIngredientFilter().setFilterText(text);
        return before;
    }

    @Override
    public ResourceLocation getPluginUid() {
        return ResourceLocation.fromNamespaceAndPath(PackForge.ID, "jei");
    }

    @Override
    public void registerRecipeTransferHandlers(IRecipeTransferRegistration registration) {
        registration.addRecipeTransferHandler(new CrateTransfer(), RecipeTypes.CRAFTING);
    }

    @Override
    public void onRuntimeAvailable(IJeiRuntime jeiRuntime) {
        runtime = jeiRuntime;
        Exporters.autoRun();
    }

    @Override
    public void onRuntimeUnavailable() {
        runtime = null;
    }
}
