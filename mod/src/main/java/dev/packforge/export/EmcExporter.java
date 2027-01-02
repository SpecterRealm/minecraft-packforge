package dev.packforge.export;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.world.item.Item;
import net.neoforged.fml.ModList;

import java.lang.reflect.Method;

/** ProjectE's EMC value of every item that has one. Read through reflection so Pack Forge needs no ProjectE jar. */
public class EmcExporter implements Exporter {
    @Override public String id() { return "emc"; }

    @Override public boolean present() { return ModList.get().isLoaded("projecte"); }

    @Override public boolean ready() { return present(); }

    @Override
    public JsonElement export() throws Exception {
        Class<?> proxy = Class.forName("moze_intel.projecte.api.proxy.IEMCProxy");
        Object instance = proxy.getField("INSTANCE").get(null);
        Method getValue = null;
        for (Method m : proxy.getMethods()) {
            if (m.getName().equals("getValue") && m.getParameterCount() == 1 && Item.class.isAssignableFrom(m.getParameterTypes()[0]) ) getValue = m;
        }
        Method byItemLike = null;
        for (Method m : proxy.getMethods()) {
            if (m.getName().equals("getValue") && m.getParameterCount() == 1 && m.getParameterTypes()[0].getName().endsWith("ItemLike")) byItemLike = m;
        }
        Method use = byItemLike != null ? byItemLike : getValue;
        if (use == null) throw new IllegalStateException("IEMCProxy.getValue(ItemLike) not found");
        JsonArray list = new JsonArray();
        for (Item item : BuiltInRegistries.ITEM) {
            Object v = use.invoke(instance, item);
            long emc = v instanceof Number n ? n.longValue() : 0;
            if (emc <= 0) continue;
            JsonObject o = new JsonObject();
            o.addProperty("id", BuiltInRegistries.ITEM.getKey(item).toString());
            o.addProperty("emc", emc);
            list.add(o);
        }
        JsonObject root = new JsonObject();
        root.add("emc", list);
        return root;
    }
}
