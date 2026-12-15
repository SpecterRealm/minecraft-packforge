package dev.packforge.export;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.world.level.material.Fluid;
import net.minecraft.world.level.material.FlowingFluid;

/** Every fluid: its physical properties and bucket. What uses it comes from the recipes. */
public class FluidsExporter implements Exporter {
    @Override public String id() { return "fluids"; }
    @Override public boolean ready() { return true; }

    @Override
    public JsonElement export() {
        JsonArray list = new JsonArray();
        for (Fluid f : BuiltInRegistries.FLUID) {
            JsonObject o = new JsonObject();
            o.addProperty("id", BuiltInRegistries.FLUID.getKey(f).toString());
            o.addProperty("source", f.isSource(f.defaultFluidState()));
            if (f instanceof FlowingFluid ff && !f.isSource(f.defaultFluidState())) o.addProperty("sourceId", BuiltInRegistries.FLUID.getKey(ff.getSource()).toString());
            try {
                var type = f.getFluidType();
                o.addProperty("name", net.minecraft.network.chat.Component.translatable(type.getDescriptionId()).getString());
                o.addProperty("density", type.getDensity());
                o.addProperty("temperature", type.getTemperature());
                o.addProperty("viscosity", type.getViscosity());
                o.addProperty("light", type.getLightLevel());
                o.addProperty("lighterThanAir", type.isLighterThanAir());
            } catch (Throwable ignored) { }
            if (f.getBucket() != null) o.addProperty("bucket", BuiltInRegistries.ITEM.getKey(f.getBucket()).toString());
            list.add(o);
        }
        JsonObject root = new JsonObject();
        root.add("fluids", list);
        return root;
    }
}
