package dev.packforge.creator;

import dev.packforge.PackForge;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.core.registries.Registries;
import net.minecraft.gametest.framework.GameTest;
import net.minecraft.gametest.framework.GameTestHelper;
import net.minecraft.resources.ResourceKey;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.Items;
import net.minecraft.world.level.block.Blocks;
import net.neoforged.fml.ModList;
import net.neoforged.neoforge.gametest.GameTestHolder;
import net.neoforged.neoforge.gametest.PrefixGameTestTemplate;

import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;

@GameTestHolder(PackForge.ID)
@PrefixGameTestTemplate(false)
public final class CreatorTests {
    private CreatorTests() {}

    @GameTest(template = "empty")
    public static void worldTypeIsRegistered(GameTestHelper helper) {
        var id = ResourceLocation.fromNamespaceAndPath(PackForge.ID, "creator");
        var registries = helper.getLevel().registryAccess();
        helper.assertTrue(registries.registryOrThrow(Registries.WORLD_PRESET)
            .containsKey(ResourceKey.create(Registries.WORLD_PRESET, id)), "no creator world preset");
        helper.assertTrue(registries.registryOrThrow(Registries.BIOME)
            .containsKey(ResourceKey.create(Registries.BIOME, id)), "no creator biome");
        helper.succeed();
    }

    @GameTest(template = "empty")
    public static void roomHasALitFloorAndWalls(GameTestHelper helper) {
        ServerLevel level = helper.getLevel();
        BlockPos center = new BlockPos(1000, 10, 1000);
        Room.build(level, center);
        helper.assertTrue(level.getBlockState(center).is(Blocks.SEA_LANTERN), "no lamp in the middle");
        helper.assertTrue(level.getBlockState(center.offset(Room.RADIUS, Room.HEIGHT, 0)).is(Blocks.POLISHED_ANDESITE),
            "no wall at the edge");
        helper.assertTrue(level.getBlockState(center.above()).isAir(), "the middle is not clear");
        helper.succeed();
    }

    @GameTest(template = "empty")
    public static void kitGivesMaterials(GameTestHelper helper) {
        ServerLevel level = helper.getLevel();
        var registries = level.registryAccess();
        List<ItemStack> materials = Kits.materials(List.of(new ItemStack(Items.PISTON, 2), new ItemStack(Items.IRON_INGOT, 5)),
            level.getServer().getRecipeManager(), registries);
        helper.assertTrue(has(materials, Items.COBBLESTONE, 8), "two pistons need 8 cobblestone: " + materials);
        helper.assertTrue(has(materials, Items.CRAFTING_TABLE, 1), "no crafting table: " + materials);
        helper.assertTrue(materials.stream().noneMatch(s -> s.is(Items.IRON_BLOCK)), "unpacked an iron block: " + materials);

        helper.succeed();
    }

    @GameTest(template = "empty")
    public static void crateHoldsAWholeKit(GameTestHelper helper) {
        ServerLevel level = helper.getLevel();
        BlockPos start = new BlockPos(1100, 10, 1100);
        // the test world is kept between runs
        for (int i = 0; i < 16; i++) level.removeBlock(start.east(i), false);
        int crates = Kits.place(level, start, Direction.EAST, List.of(new ItemStack(Items.STONE, 64 * 600)));
        helper.assertTrue(crates == 2, "600 stacks need 2 crates, got " + crates);
        Crate.Contents crate = (Crate.Contents) level.getBlockEntity(start);
        helper.assertTrue(crate.waiting() == Crate.SLOTS - Crate.SHOWN, "wrong count behind the window: " + crate.waiting());

        crate.setItem(0, ItemStack.EMPTY);
        crate.setItem(300, new ItemStack(Items.PISTON, 3));
        var saved = crate.saveWithoutMetadata(level.registryAccess());
        Crate.Contents loaded = new Crate.Contents(start, crate.getBlockState());
        loaded.loadWithComponents(saved, level.registryAccess());
        helper.assertTrue(loaded.getItem(0).isEmpty() && loaded.getItem(300).is(Items.PISTON)
            && loaded.getItem(539).getCount() == 64, "contents lost in saving");

        loaded.moveUp();
        helper.assertTrue(loaded.getItem(0).is(Items.STONE) && loaded.getItem(299).is(Items.PISTON)
            && loaded.getItem(539).isEmpty(), "the stacks did not move up");
        helper.succeed();
    }

    @GameTest(template = "empty")
    public static void kitReadsQuestFiles(GameTestHelper helper) {
        if (!ModList.get().isLoaded("ftblibrary")) {
            PackForge.LOG.warn("[PACKFORGE] kitReadsQuestFiles skipped: no FTB Library");
            helper.succeed();
            return;
        }
        try {
            Path file = Files.createTempFile("chapter", ".snbt");
            Files.writeString(file, """
                {
                    quests: [
                        {
                            tasks: [
                                { count: 3L, id: "1", item: { count: 1, id: "minecraft:piston" }, type: "item" }
                                { id: "2", type: "checkmark" }
                            ]
                        }
                    ]
                }
                """);
            List<ItemStack> asked = Kits.asked(file, helper.getLevel().registryAccess());
            helper.assertTrue(asked.size() == 1 && has(asked, Items.PISTON, 3), "wrong items: " + asked);
            String real = System.getProperty("packforge.testChapter", System.getenv("PACKFORGE_TEST_CHAPTER"));
            if (real != null) {
                PackForge.LOG.info("[PACKFORGE] {} asks for {}", real, Kits.asked(Path.of(real), helper.getLevel().registryAccess()));
            }
        } catch (Exception e) {
            helper.fail(e.toString());
        }
        helper.succeed();
    }

    private static boolean has(List<ItemStack> list, net.minecraft.world.item.Item item, int count) {
        return list.stream().anyMatch(s -> s.is(item) && s.getCount() == count);
    }
}
