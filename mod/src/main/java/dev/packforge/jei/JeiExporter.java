package dev.packforge.jei;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import dev.packforge.export.Exporter;
import mezz.jei.api.ingredients.IIngredientHelper;
import mezz.jei.api.ingredients.ITypedIngredient;
import mezz.jei.api.recipe.IFocusGroup;
import mezz.jei.api.recipe.IRecipeManager;
import mezz.jei.api.recipe.RecipeIngredientRole;
import mezz.jei.api.recipe.RecipeType;
import mezz.jei.api.recipe.category.IRecipeCategory;
import mezz.jei.api.gui.IRecipeLayoutDrawable;
import mezz.jei.api.gui.ingredient.IRecipeSlotView;
import mezz.jei.api.runtime.IJeiRuntime;
import net.minecraft.world.item.crafting.RecipeHolder;

import java.util.ArrayList;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Optional;

/**
 * What JEI knows: every recipe category with the machines (catalysts) shown on it, and the recipes mods build in
 * code. Recipes that come from data files are only counted (Pack Forge already has those from its server capture);
 * set -Dpackforge.jei.data=true to dump them too.
 */
public class JeiExporter implements Exporter {
    private static final JsonArray DIAG = new JsonArray();
    private static final JsonArray RAW = new JsonArray();
    private static final int MAX_ALTERNATIVES = 40;
    private static final int MAX_RECIPES_PER_CATEGORY = 5000;

    @Override public String id() { return "jei"; }

    @Override public boolean ready() { return PackForgeJeiPlugin.runtime != null; }

    @Override
    public JsonElement export() {
        IJeiRuntime rt = PackForgeJeiPlugin.runtime;
        IRecipeManager rm = rt.getRecipeManager();
        boolean includeData = dev.packforge.Config.flag("jei.data");
        IFocusGroup none = rt.getJeiHelpers().getFocusFactory().getEmptyFocusGroup();

        JsonObject root = new JsonObject();
        DIAG.asList().clear(); RAW.asList().clear();
        JsonArray categories = new JsonArray();
        JsonArray runtime = new JsonArray();
        int errors = 0;

        List<IRecipeCategory<?>> cats = rm.createRecipeCategoryLookup().includeHidden().get().toList();
        for (IRecipeCategory<?> cat : cats) {
            RecipeType<?> type = cat.getRecipeType();
            boolean data = RecipeHolder.class.isAssignableFrom(type.getRecipeClass());
            JsonObject c = new JsonObject();
            c.addProperty("uid", type.getUid().toString());
            c.addProperty("class", type.getRecipeClass().getName());
            c.addProperty("title", cat.getTitle().getString());
            c.addProperty("data", data);
            JsonArray catalysts = new JsonArray();
            rm.createRecipeCatalystLookup(type).includeHidden().get().forEach(t -> catalysts.add(idOf(rt, t)));
            c.add("catalysts", catalysts);
            long count = rm.createRecipeLookup(type).includeHidden().get().count();
            c.addProperty("recipes", count);
            categories.add(c);
            if (data && !includeData) continue;
            errors += dumpRecipes(rt, rm, cat, none, runtime);
        }
        root.addProperty("jei", jeiVersion());
        root.add("categories", categories);
        root.add("runtime", runtime);
        root.addProperty("errors", errors);
        root.add("diagnostics", DIAG);
        root.add("rawSamples", RAW);
        root.add("info", info(rt, rm));
        return root;
    }

    @SuppressWarnings({"unchecked", "rawtypes"})
    private static int dumpRecipes(IJeiRuntime rt, IRecipeManager rm, IRecipeCategory<?> cat, IFocusGroup none, JsonArray out) {
        return dumpTyped(rt, rm, (IRecipeCategory) cat, none, out);
    }

    private static <T> int dumpTyped(IJeiRuntime rt, IRecipeManager rm, IRecipeCategory<T> cat, IFocusGroup none, JsonArray out) {
        int errors = 0, n = 0, empty = 0;
        String first = null;
        List<T> recipes = rm.createRecipeLookup(cat.getRecipeType()).includeHidden().get().toList();
        for (T recipe : recipes) {
            if (n++ >= MAX_RECIPES_PER_CATEGORY) break;
            try {
                Optional<IRecipeLayoutDrawable<T>> layout = rm.createRecipeLayoutDrawable(cat, recipe, none);
                if (layout.isEmpty()) { empty++; continue; }
                JsonObject r = new JsonObject();
                r.addProperty("category", cat.getRecipeType().getUid().toString());
                JsonArray in = new JsonArray(), outs = new JsonArray(), cats = new JsonArray();
                for (IRecipeSlotView slot : layout.get().getRecipeSlotsView().getSlotViews()) {
                    JsonArray alts = new JsonArray();
                    LinkedHashSet<String> seen = new LinkedHashSet<>();
                    slot.getAllIngredients().forEach(t -> { if (seen.size() < MAX_ALTERNATIVES) seen.add(idOf(rt, t)); });
                    seen.forEach(alts::add);
                    if (alts.isEmpty()) continue;
                    RecipeIngredientRole role = slot.getRole();
                    (role == RecipeIngredientRole.OUTPUT ? outs : role == RecipeIngredientRole.CATALYST ? cats : in).add(alts);
                }
                r.add("inputs", in);
                r.add("outputs", outs);
                r.add("catalysts", cats);
                out.add(r);
            } catch (Throwable t) {
                errors++;
                if (first == null) first = t.toString();
            }
        }
        if (empty > 0 || errors > 0) {
            JsonObject d = new JsonObject();
            d.addProperty("category", cat.getRecipeType().getUid().toString());
            d.addProperty("emptyLayouts", empty);
            d.addProperty("errors", errors);
            if (first != null) d.addProperty("firstError", first);
            DIAG.add(d);
        }
        // Always keep a couple of raw recipes so the shape is visible even when no layout could be built
        JsonArray raw = new JsonArray();
        for (int i = 0; i < Math.min(2, recipes.size()); i++) {
            String text = String.valueOf(recipes.get(i));
            raw.add(text.length() > 400 ? text.substring(0, 400) : text);
        }
        if (!raw.isEmpty()) {
            JsonObject r = new JsonObject();
            r.addProperty("category", cat.getRecipeType().getUid().toString());
            r.add("samples", raw);
            RAW.add(r);
        }
        return errors;
    }

    /** JEI's Information pages: the text mods attach to items ("Meshes are used in sieves…"), with the items it is for. */
    private static JsonArray info(IJeiRuntime rt, IRecipeManager rm) {
        JsonArray out = new JsonArray();
        try {
            rm.createRecipeLookup(mezz.jei.api.constants.RecipeTypes.INFORMATION).includeHidden().get().forEach(r -> {
                JsonObject o = new JsonObject();
                JsonArray items = new JsonArray();
                r.getIngredients().forEach(t -> items.add(idOf(rt, t)));
                JsonArray text = new JsonArray();
                r.getDescription().forEach(line -> text.add(line.getString()));
                o.add("items", items);
                o.add("text", text);
                out.add(o);
            });
        } catch (Throwable e) {
            JsonObject err = new JsonObject();
            err.addProperty("error", String.valueOf(e));
            out.add(err);
        }
        return out;
    }

    /** "namespace:path" for items, "fluid:namespace:path" and so on for other kinds. */
    @SuppressWarnings({"unchecked", "rawtypes"})
    private static String idOf(IJeiRuntime rt, ITypedIngredient<?> t) {
        try {
            IIngredientHelper helper = rt.getIngredientManager().getIngredientHelper((mezz.jei.api.ingredients.IIngredientType) t.getType());
            String id = helper.getResourceLocation(t.getIngredient()).toString();
            String kind = t.getType().getIngredientClass().getSimpleName().toLowerCase();
            return kind.equals("itemstack") ? id : kind.replace("stack", "") + ":" + id;
        } catch (Throwable e) {
            return "?" + t.getType().getIngredientClass().getSimpleName();
        }
    }

    private static String jeiVersion() {
        return net.neoforged.fml.ModList.get().getModContainerById("jei").map(c -> c.getModInfo().getVersion().toString()).orElse("?");
    }
}
