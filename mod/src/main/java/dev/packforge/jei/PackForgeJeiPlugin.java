package dev.packforge.jei;

import dev.packforge.PackForge;
import dev.packforge.creator.client.CrateScreen;
import dev.packforge.export.Exporters;
import mezz.jei.api.IModPlugin;
import mezz.jei.api.JeiPlugin;
import mezz.jei.api.constants.RecipeTypes;
import mezz.jei.api.gui.handlers.IGuiContainerHandler;
import mezz.jei.api.registration.IGuiHandlerRegistration;
import mezz.jei.api.registration.IRecipeTransferRegistration;
import mezz.jei.api.runtime.IJeiRuntime;
import net.minecraft.client.renderer.Rect2i;
import net.minecraft.resources.ResourceLocation;

import java.util.List;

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
    public void registerGuiHandlers(IGuiHandlerRegistration registration) {
        // the crate's page menu stands beside the screen, where JEI would otherwise put its own things
        registration.addGuiContainerHandler(CrateScreen.class, new IGuiContainerHandler<CrateScreen>() {
            @Override
            public List<Rect2i> getGuiExtraAreas(CrateScreen screen) { return List.of(screen.menuArea()); }
        });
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
