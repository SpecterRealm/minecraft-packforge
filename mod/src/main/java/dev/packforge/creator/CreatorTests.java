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
import net.neoforged.neoforge.common.util.FakePlayerFactory;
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
        List<ItemStack> materials = Materials.raw(
            List.of(new ItemStack(Items.PISTON, 2), new ItemStack(Items.IRON_INGOT, 5)),
            level.getServer().getRecipeManager(), registries);
        helper.assertTrue(has(materials, Items.COBBLESTONE, 8), "two pistons need 8 cobblestone: " + materials);
        helper.assertTrue(has(materials, Items.IRON_INGOT, 7), "iron should stay as ingots: " + materials);
        helper.assertTrue(materials.stream().noneMatch(m -> m.is(Items.OAK_PLANKS)), "planks not taken down to logs: " + materials);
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
    public static void crateMenuScrollsClearsAndCrafts(GameTestHelper helper) {
        ServerLevel level = helper.getLevel();
        BlockPos at = new BlockPos(1200, 10, 1200);
        level.removeBlock(at, false);
        level.setBlockAndUpdate(at, Crate.BLOCK.get().defaultBlockState());
        Crate.Contents crate = (Crate.Contents) level.getBlockEntity(at);
        var player = FakePlayerFactory.getMinecraft(level);
        CrateMenu menu = new CrateMenu(1, player.getInventory(), crate, List.of());

        crate.setItem(100, new ItemStack(Items.OAK_LOG, 2));
        menu.broadcastChanges();
        helper.assertTrue(menu.stored() == 1, "stacks not counted");
        menu.clickMenuButton(player, CrateMenu.SCROLL + 11);
        helper.assertTrue(menu.getSlot(1).getItem().is(Items.OAK_LOG), "scrolling does not reach slot 100");

        menu.layOut(player, ResourceLocation.parse("minecraft:oak_planks"), true);
        helper.assertTrue(menu.getSlot(CrateMenu.GRID).getItem().getCount() == 2 && crate.getItem(100).isEmpty(),
            "the grid did not take both logs from the crate");
        helper.assertTrue(menu.getSlot(CrateMenu.RESULT).getItem().is(Items.OAK_PLANKS), "no planks offered");
        menu.removed(player);
        helper.assertTrue(crate.getItem(0).is(Items.OAK_LOG) && crate.getItem(0).getCount() == 2,
            "the grid was not returned to the crate");

        menu.clickMenuButton(player, CrateMenu.CLEAR);
        helper.assertTrue(crate.isEmpty(), "clear left something");
        helper.succeed();
    }

    @GameTest(template = "empty")
    public static void questsAreReadAndFilled(GameTestHelper helper) {
        if (!ModList.get().isLoaded("ftblibrary")) {
            PackForge.LOG.warn("[PACKFORGE] questsAreReadAndFilled skipped: no FTB Library");
            helper.succeed();
            return;
        }
        var registries = helper.getLevel().registryAccess();
        var recipes = helper.getLevel().getServer().getRecipeManager();
        try {
            Path folder = Files.createTempDirectory("quests");
            Files.createDirectories(folder.resolve("chapters"));
            Files.createDirectories(folder.resolve("lang"));
            Files.writeString(folder.resolve("lang/en_us.snbt"), """
                {
                    chapter.C1.title: "First"
                    quest.B.title: "&aA piston"
                }
                """);
            Files.writeString(folder.resolve("chapters/one.snbt"), """
                {
                    id: "C1"
                    quests: [
                        {
                            id: "A"
                            tasks: [ { id: "1", item: { count: 1, id: "minecraft:furnace" }, type: "item" } ]
                        }
                        {
                            dependencies: ["A"]
                            id: "B"
                            tasks: [
                                { count: 3L, id: "2", item: { count: 1, id: "minecraft:piston" }, type: "item" }
                                { id: "3", type: "checkmark" }
                            ]
                        }
                    ]
                }
                """);
            var quests = Quests.load(folder, registries);
            var piston = quests.get("B");
            helper.assertTrue(piston.title().getString().equals("A piston") && piston.chapter().equals("First"),
                "wrong names: " + piston);
            var finish = Kits.quest(quests, piston, Kits.Mode.FINISH, recipes, registries);
            helper.assertTrue(finish.size() == 1 && has(finish, Items.PISTON, 3), "finish: " + finish);
            var craft = Kits.quest(quests, piston, Kits.Mode.CRAFT, recipes, registries);
            helper.assertTrue(has(craft, Items.IRON_INGOT, 3) && craft.stream().noneMatch(s -> s.is(Items.FURNACE)),
                "craft: " + craft);
            var catchUp = Kits.quest(quests, piston, Kits.Mode.CATCH_UP, recipes, registries);
            helper.assertTrue(has(catchUp, Items.FURNACE, 1) && has(catchUp, Items.IRON_INGOT, 3), "catch up: " + catchUp);

            String real = System.getenv("PACKFORGE_TEST_QUESTS");
            if (real != null) {
                var book = Quests.load(Path.of(real), registries);
                PackForge.LOG.info("[PACKFORGE] {}: {} quests, {} with items, first {}", real, book.size(),
                    book.values().stream().filter(q -> !q.asked().isEmpty()).count(),
                    book.values().stream().limit(3).map(q -> q.chapter() + " > " + q.title().getString()).toList());
            }
        } catch (Exception e) {
            PackForge.LOG.error("quest test", e);
            helper.fail(e.toString());
        }
        helper.succeed();
    }

    private static boolean has(List<ItemStack> list, net.minecraft.world.item.Item item, int count) {
        return list.stream().anyMatch(s -> s.is(item) && s.getCount() == count);
    }
}
