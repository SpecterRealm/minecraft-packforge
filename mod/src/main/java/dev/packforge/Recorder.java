package dev.packforge;

import com.google.gson.Gson;
import com.google.gson.GsonBuilder;
import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import dev.packforge.export.Exporters;
import net.minecraft.client.Minecraft;
import net.minecraft.core.BlockPos;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.nbt.NbtOps;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.block.entity.BlockEntity;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.phys.BlockHitResult;
import net.minecraft.world.phys.HitResult;
import net.neoforged.fml.loading.FMLPaths;
import net.neoforged.neoforge.capabilities.Capabilities;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.time.Instant;
import java.time.LocalDateTime;
import java.time.format.DateTimeFormatter;
import java.util.stream.Stream;

/** Things you do while playing: probe the block you look at, leave a note, copy a folder (quest book, configs) as it is now. */
public final class Recorder {
    private static final Gson GSON = new GsonBuilder().setPrettyPrinting().disableHtmlEscaping().create();

    private Recorder() {}

    /** Appends one entry to an array file in the export folder. */
    private static void append(String file, JsonObject entry) throws IOException {
        Path f = Exporters.outDir().resolve(file);
        Files.createDirectories(f.getParent());
        JsonArray arr = new JsonArray();
        if (Files.exists(f)) {
            try { arr = JsonParser.parseString(Files.readString(f)).getAsJsonObject().getAsJsonArray("entries"); } catch (Exception ignored) { }
        }
        arr.add(entry);
        JsonObject doc = new JsonObject();
        doc.addProperty("schema", 1);
        doc.add("entries", arr);
        Files.writeString(f, GSON.toJson(doc), StandardCharsets.UTF_8);
    }

    private static JsonObject where(Minecraft mc) {
        JsonObject o = new JsonObject();
        o.addProperty("time", Instant.now().toString());
        if (mc.player != null) {
            o.addProperty("dimension", mc.player.level().dimension().location().toString());
            o.addProperty("pos", mc.player.blockPosition().toShortString());
            o.addProperty("held", BuiltInRegistries.ITEM.getKey(mc.player.getMainHandItem().getItem()).toString());
        }
        return o;
    }

    /** /packforge note <text> */
    public static String note(String text) {
        try {
            JsonObject o = where(Minecraft.getInstance());
            o.addProperty("note", text);
            append("notes.json", o);
            return "noted";
        } catch (Throwable t) { return "note failed: " + t; }
    }

    /**
     * /packforge probe: what the block you are looking at holds right now: its saved data, energy, fluid tanks and inventory.
     * In single player it reads the real server copy, which has everything the machine keeps.
     */
    public static String probe() {
        Minecraft mc = Minecraft.getInstance();
        try {
            if (!(mc.hitResult instanceof BlockHitResult hit) || hit.getType() != HitResult.Type.BLOCK) return "look at a block first";
            Level level = mc.level;
            var server = mc.getSingleplayerServer();
            if (server != null) { ServerLevel sl = server.getLevel(level.dimension()); if (sl != null) level = sl; }
            BlockPos pos = hit.getBlockPos();
            BlockState state = level.getBlockState(pos);
            BlockEntity be = level.getBlockEntity(pos);
            JsonObject o = where(mc);
            o.addProperty("block", BuiltInRegistries.BLOCK.getKey(state.getBlock()).toString());
            o.addProperty("blockPos", pos.toShortString());
            o.addProperty("state", state.toString());
            o.addProperty("source", level instanceof ServerLevel ? "server" : "client");
            if (be != null) {
                o.addProperty("blockEntity", String.valueOf(BuiltInRegistries.BLOCK_ENTITY_TYPE.getKey(be.getType())));
                try { o.add("data", JsonParser.parseString(NbtOps.INSTANCE.convertTo(com.mojang.serialization.JsonOps.INSTANCE, be.saveWithFullMetadata(level.registryAccess())).toString())); }
                catch (Throwable t) { o.addProperty("dataError", t.toString()); }
            }
            JsonObject caps = new JsonObject();
            var energy = level.getCapability(Capabilities.EnergyStorage.BLOCK, pos, state, be, null);
            if (energy != null) { JsonObject e = new JsonObject(); e.addProperty("stored", energy.getEnergyStored()); e.addProperty("capacity", energy.getMaxEnergyStored());
                e.addProperty("canReceive", energy.canReceive()); e.addProperty("canExtract", energy.canExtract()); caps.add("energy", e); }
            var fluids = level.getCapability(Capabilities.FluidHandler.BLOCK, pos, state, be, null);
            if (fluids != null) { JsonArray tanks = new JsonArray();
                for (int i = 0; i < fluids.getTanks(); i++) { var fs = fluids.getFluidInTank(i); JsonObject t = new JsonObject();
                    t.addProperty("fluid", fs.isEmpty() ? "" : BuiltInRegistries.FLUID.getKey(fs.getFluid()).toString());
                    t.addProperty("amount", fs.getAmount()); t.addProperty("capacity", fluids.getTankCapacity(i)); tanks.add(t); }
                caps.add("fluidTanks", tanks); }
            var items = level.getCapability(Capabilities.ItemHandler.BLOCK, pos, state, be, null);
            if (items != null) { JsonArray slots = new JsonArray();
                for (int i = 0; i < items.getSlots(); i++) { var st = items.getStackInSlot(i); JsonObject s = new JsonObject();
                    s.addProperty("slot", i); s.addProperty("item", st.isEmpty() ? "" : BuiltInRegistries.ITEM.getKey(st.getItem()).toString());
                    s.addProperty("count", st.getCount()); s.addProperty("limit", items.getSlotLimit(i)); slots.add(s); }
                caps.add("itemSlots", slots); }
            o.add("capabilities", caps);
            append("probes.json", o);
            return "probed " + o.get("block").getAsString() + " (" + caps.size() + " capability kinds) -> probes.json";
        } catch (Throwable t) { PackForge.LOG.error("[PACKFORGE] probe failed", t); return "probe failed: " + t; }
    }

    /** /packforge snapshot <what>: copies quests, config, kubejs, defaultconfigs or datapacks into snapshots/<time>-<what>. */
    public static String snapshot(String what) {
        Path root = FMLPaths.GAMEDIR.get();
        Path src = switch (what) {
            case "quests" -> root.resolve("config").resolve("ftbquests");
            case "config" -> root.resolve("config");
            case "kubejs" -> root.resolve("kubejs");
            case "defaultconfigs" -> root.resolve("defaultconfigs");
            case "datapacks" -> root.resolve("datapacks");
            default -> null;
        };
        if (src == null) return "snapshot what? quests, config, kubejs, defaultconfigs or datapacks";
        if (!Files.isDirectory(src)) return src + " does not exist";
        Path dest = Exporters.outDir().resolve("snapshots").resolve(LocalDateTime.now().format(DateTimeFormatter.ofPattern("yyyyMMdd-HHmmss")) + "-" + what);
        try (Stream<Path> walk = Files.walk(src)) {
            long[] n = {0};
            for (Path p : (Iterable<Path>) walk::iterator) {
                if (p.toString().contains(File_sep("lab_export")) || p.toString().contains(File_sep("packforge"))) continue;
                Path t = dest.resolve(src.relativize(p).toString());
                if (Files.isDirectory(p)) Files.createDirectories(t);
                else { Files.createDirectories(t.getParent()); Files.copy(p, t, StandardCopyOption.REPLACE_EXISTING); n[0]++; }
            }
            return "copied " + n[0] + " files to " + dest;
        } catch (Throwable t) { return "snapshot failed: " + t; }
    }

    private static String File_sep(String name) { return java.io.File.separator + name + java.io.File.separator; }
}
