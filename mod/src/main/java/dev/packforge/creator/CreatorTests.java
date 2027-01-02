package dev.packforge.creator;

import dev.packforge.creator.adapter.CollapsibleGroupsAdapter;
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
import java.util.ArrayList;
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
    public static void compostAndFuelAreReadFromTheGame(GameTestHelper helper) {
        var loaded = helper.getLevel().potionBrewing();
        helper.assertTrue(row(Fed.compost(loaded), Items.WHEAT_SEEDS).startsWith("30% chance"), "seeds at 30%");
        helper.assertTrue(row(Fed.fuel(loaded), Items.COAL).startsWith("8 items"), "coal smelts 8");
        helper.assertTrue(row(Fed.fuel(loaded), Items.STICK).startsWith("0.5 items"), "a stick smelts half");
        helper.succeed();
    }

    /** What the row that takes the item says, or nothing. */
    private static String row(List<Recipes.Use> rows, net.minecraft.world.item.Item item) {
        return rows.stream().filter(r -> r.slots().get(0).stream().anyMatch(s -> s.is(item)))
            .map(Recipes.Use::shape).findFirst().orElse("");
    }

    @GameTest(template = "empty")
    public static void enchantingOddsComeFromTheTable(GameTestHelper helper) {
        var player = FakePlayerFactory.getMinecraft(helper.getLevel());
        var result = Enchanting.work(player, new ItemStack(Items.DIAMOND_SWORD),
            java.util.Map.of(Blocks.BOOKSHELF, 15));
        var bottom = result.offers().get(2);
        helper.assertTrue(bottom.high() > 0 && !bottom.chances().isEmpty(), "nothing offered: " + result);
        // Apothic asks for other levels than the game's own table
        if (!Enchanting.apothic()) {
            helper.assertTrue(bottom.low() == 30 && bottom.high() == 30, "15 shelves ask for 30: " + bottom);
        }
        helper.assertTrue(bottom.chances().stream().anyMatch(c -> c.name().getString().startsWith("Sharpness")),
            "a sword may get Sharpness");
        helper.assertTrue(Enchanting.blocks(helper.getLevel(), player.blockPosition()).contains(Blocks.BOOKSHELF),
            "no bookshelf to set");
        com.mojang.logging.LogUtils.getLogger().info("[PACKFORGE] enchanting apothic={} blocks={} {} levels {}-{} {}",
            Enchanting.apothic(), Enchanting.blocks(helper.getLevel(), player.blockPosition()).size(), result.facts(),
            bottom.low(), bottom.high(), bottom.chances().size());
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
        menu.clickMenuButton(player, CrateMenu.SCROLL + 7);
        helper.assertTrue(menu.getSlot(9).getItem().is(Items.OAK_LOG), "scrolling does not reach slot 100");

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

    @GameTest(template = "empty")
    public static void crateSearchShowsOnlyMatches(GameTestHelper helper) {
        ServerLevel level = helper.getLevel();
        BlockPos at = new BlockPos(1300, 10, 1300);
        level.removeBlock(at, false);
        level.setBlockAndUpdate(at, Crate.BLOCK.get().defaultBlockState());
        Crate.Contents crate = (Crate.Contents) level.getBlockEntity(at);
        var player = FakePlayerFactory.getMinecraft(level);
        CrateMenu menu = new CrateMenu(1, player.getInventory(), crate, new ArrayList<>());
        crate.setItem(0, new ItemStack(Items.STONE, 5));
        crate.setItem(200, new ItemStack(Items.OAK_STAIRS, 2));
        crate.setItem(300, new ItemStack(Items.STONE_STAIRS));

        menu.search("stairs");
        helper.assertTrue(menu.listed() == 2 && menu.getSlot(0).getItem().is(Items.OAK_STAIRS)
            && menu.getSlot(2).getItem().isEmpty(), "search shows the wrong stacks");
        helper.assertTrue(!menu.getSlot(2).mayPlace(new ItemStack(Items.DIRT)), "placing into a search result");
        menu.getSlot(0).remove(2);
        helper.assertTrue(crate.getItem(200).isEmpty(), "took from the wrong place");
        menu.search("");
        helper.assertTrue(menu.getSlot(0).getItem().is(Items.STONE), "search did not end");
        helper.succeed();
    }

    @GameTest(template = "empty")
    public static void groupsAndSessionsAreWritten(GameTestHelper helper) {
        try {
            Path config = Files.createTempDirectory("config");
            Groups groups = new Groups(config);
            String slug = Groups.slug("My Stairs!");
            groups.save(new Groups.Group(slug, "My Stairs!",
                new java.util.LinkedHashSet<>(List.of("minecraft:oak_stairs", "minecraft:stone_stairs")), ""), java.util.Set.of());
            helper.assertTrue(slug.equals("my_stairs") && groups.mine().get(0).items().size() == 2, "not saved");
            var copy = com.google.gson.JsonParser.parseString(
                Files.readString(config.resolve("collapsiblegroups/groups/custom_my_stairs.json"))).getAsJsonObject();
            helper.assertTrue(CollapsibleGroupsAdapter.takes(copy.get("filter"), new ItemStack(Items.STONE_STAIRS))
                && !CollapsibleGroupsAdapter.takes(copy.get("filter"), new ItemStack(Items.STONE)), "filter: " + copy);
            helper.assertTrue(groups.adapters().get(0).read(List.of()).isEmpty(), "own copy counted as another group");
            groups.mark(Groups.id(slug), true);
            groups.mark("cpverdant_boats", true);
            helper.assertTrue(groups.done().size() == 2, "marks: " + groups.done());
            groups.delete(slug);
            helper.assertTrue(groups.done().equals(java.util.Set.of("cpverdant_boats")), "mark kept: " + groups.done());
            helper.assertTrue(groups.mine().isEmpty()
                && !Files.exists(config.resolve("collapsiblegroups/groups/custom_my_stairs.json")), "not deleted");

            // an edit of a group that has a file switches it off there, and of any other in the override list
            Path packFile = config.resolve("collapsiblegroups/groups/family_boats.json");
            Files.writeString(packFile, "{\"id\": \"cpverdant_boats\", \"enabled\": true}");
            Path overrides = config.resolve("collapsiblegroups/enabled_overrides.json");
            groups.save(new Groups.Group("cpverdant_boats", "Boats",
                new java.util.LinkedHashSet<>(List.of("minecraft:oak_boat")), "cpverdant_boats"), java.util.Set.of());
            helper.assertTrue(groups.mine().get(0).replaces().equals("cpverdant_boats")
                && Files.readString(packFile).contains("\"enabled\": false") && !Files.exists(overrides),
                "pack group left on");
            groups.delete("cpverdant_boats");
            helper.assertTrue(Files.readString(packFile).contains("\"enabled\": true"), "pack group left off");
            groups.save(new Groups.Group("colored_wool", "Wool",
                new java.util.LinkedHashSet<>(List.of("minecraft:white_wool")), "__default_wool"), java.util.Set.of());
            var off = com.google.gson.JsonParser.parseString(Files.readString(overrides)).getAsJsonObject()
                .getAsJsonObject("overrides");
            helper.assertTrue(off.has("__default_wool") && !off.get("__default_wool").getAsBoolean(), "built-in left on");
            groups.delete("colored_wool");
            helper.assertTrue(!Files.readString(overrides).contains("__default_wool"), "built-in left off");

            // an item in two groups stays in both lists and is written for the one that shows it
            var both = new java.util.LinkedHashSet<>(List.of("minecraft:oak_stairs", "minecraft:oak_slab"));
            groups.save(new Groups.Group("first", "First", both, ""), both);
            groups.save(new Groups.Group("second", "Second",
                new java.util.LinkedHashSet<>(List.of("minecraft:oak_stairs")), ""), java.util.Set.of("minecraft:oak_stairs"));
            Path first = config.resolve("collapsiblegroups/groups/custom_first.json");
            helper.assertTrue(!Files.readString(first).contains("oak_stairs") && Files.readString(first).contains("oak_slab")
                && groups.mine().get(0).items().size() == 2, "not moved: " + Files.readString(first));
            groups.save(new Groups.Group("first", "First", both, ""), java.util.Set.of("minecraft:oak_stairs"));
            helper.assertTrue(Files.readString(first).contains("oak_stairs")
                && !Files.exists(config.resolve("collapsiblegroups/groups/custom_second.json")), "not claimed back");
            groups.delete("first");
            helper.assertTrue(Files.readString(config.resolve("collapsiblegroups/groups/custom_second.json"))
                .contains("oak_stairs"), "not returned");
            groups.delete("second");

            Session.filled("ABC", Kits.Mode.CRAFT, 3);
            String log = Files.readString(Session.file());
            helper.assertTrue(log.contains("\"event\":\"fill\"") && log.contains("\"mode\":\"craft\""), log);
        } catch (Exception e) {
            helper.fail(e.toString());
        }
        helper.succeed();
    }

    @GameTest(template = "empty")
    public static void ownStoreIsKeptAndTaken(GameTestHelper helper) {
        var player = FakePlayerFactory.getMinecraft(helper.getLevel());
        Crate.Contents stash = Crate.stash(player);
        stash.clearContent();
        player.getInventory().clearContent();
        helper.assertTrue(Crate.stash(player) == stash && stash.stillValid(player), "not the same store");
        stash.setItem(0, new ItemStack(Items.STONE, 5));
        stash.setItem(200, new ItemStack(Items.OAK_STAIRS, 2));
        CrateMenu menu = new CrateMenu(1, player.getInventory(), stash, new ArrayList<>());
        menu.search("stairs");
        menu.clickMenuButton(player, CrateMenu.TAKE_ALL);
        helper.assertTrue(player.getInventory().countItem(Items.OAK_STAIRS) == 2 && stash.getItem(200).isEmpty()
            && stash.getItem(0).getCount() == 5, "took the wrong stacks");
        helper.succeed();
    }

    @GameTest(template = "empty")
    public static void armorIsPutOnAndTakenOff(GameTestHelper helper) {
        var player = FakePlayerFactory.getMinecraft(helper.getLevel());
        Crate.Contents stash = Crate.stash(player);
        stash.clearContent();
        player.getInventory().clearContent();
        CrateMenu menu = new CrateMenu(1, player.getInventory(), stash, new ArrayList<>());
        player.getInventory().setItem(9, new ItemStack(Items.IRON_CHESTPLATE));
        player.getInventory().setItem(10, new ItemStack(Items.IRON_CHESTPLATE));
        helper.assertTrue(!menu.getSlot(CrateMenu.WORN).mayPlace(new ItemStack(Items.IRON_CHESTPLATE)),
            "a chestplate fits on the head");

        menu.quickMoveStack(player, CrateMenu.PLAYER);
        helper.assertTrue(menu.getSlot(CrateMenu.WORN + 1).getItem().is(Items.IRON_CHESTPLATE) && stash.isEmpty(),
            "shift-click did not put it on");
        menu.quickMoveStack(player, CrateMenu.PLAYER + 1);
        helper.assertTrue(stash.getItem(0).is(Items.IRON_CHESTPLATE), "the second one did not go to storage");
        menu.quickMoveStack(player, CrateMenu.WORN + 1);
        helper.assertTrue(!menu.getSlot(CrateMenu.WORN + 1).hasItem()
            && player.getInventory().countItem(Items.IRON_CHESTPLATE) == 1, "not taken off into the inventory");
        helper.succeed();
    }

    @GameTest(template = "empty")
    public static void gearIsOfferedAndMeasured(GameTestHelper helper) {
        var player = FakePlayerFactory.getMinecraft(helper.getLevel());
        var sword = new ItemStack(Items.IRON_SWORD);
        var helmet = new ItemStack(Items.IRON_HELMET);
        helper.assertTrue(Gear.offered(Gear.Place.HEAD, helmet, player) && !Gear.offered(Gear.Place.CHEST, helmet, player)
            && !Gear.offered(Gear.Place.HAND, helmet, player) && Gear.offered(Gear.Place.HAND, sword, player)
            && !Gear.offered(Gear.Place.HAND, new ItemStack(Items.DIRT), player), "wrong choices");
        var hit = Gear.stats(sword, Gear.Place.HAND.slot);
        helper.assertTrue(hit.get("Attack damage") == 6 && Math.abs(hit.get("Attack speed") - 1.6) < 0.001
            && hit.get("Durability") == 250, "sword: " + hit);
        helper.assertTrue(Gear.stats(helmet, Gear.Place.HEAD.slot).containsValue(2.0), "helmet has no armor");

        Crate.Contents stash = Crate.stash(player);
        stash.clearContent();
        player.getInventory().clearContent();
        CrateMenu menu = new CrateMenu(1, player.getInventory(), stash, new ArrayList<>());
        menu.equip(player, Gear.Place.HEAD, "minecraft:iron_helmet");
        menu.equip(player, Gear.Place.HEAD, "minecraft:diamond_helmet");
        helper.assertTrue(menu.getSlot(CrateMenu.WORN).getItem().is(Items.DIAMOND_HELMET)
            && player.getInventory().countItem(Items.IRON_HELMET) == 0, "a plain old helmet was kept");
        menu.equip(player, Gear.Place.HEAD, "");
        helper.assertTrue(player.getInventory().countItem(Items.DIAMOND_HELMET) == 1, "taken off but lost");
        helper.succeed();
    }

    @GameTest(template = "empty")
    public static void enchantmentsShowInThePlayersTotals(GameTestHelper helper) {
        var player = FakePlayerFactory.getMinecraft(helper.getLevel());
        Crate.Contents stash = Crate.stash(player);
        player.getInventory().clearContent();
        CrateMenu menu = new CrateMenu(1, player.getInventory(), stash, new ArrayList<>());
        menu.equip(player, Gear.Place.CHEST, "minecraft:diamond_chestplate");
        var protection = ResourceLocation.parse("minecraft:protection");
        var worn = (java.util.function.Supplier<List<ItemStack>>) () -> java.util.Arrays.stream(Gear.Place.values())
            .map(p -> player.getItemBySlot(p.slot)).toList();
        var bare = Gear.totals(worn.get());
        menu.enchant(player, Gear.Place.CHEST, protection, 4);
        menu.enchant(player, Gear.Place.CHEST, ResourceLocation.parse("minecraft:sharpness"), 1);
        var enchanted = Gear.totals(worn.get());
        helper.assertTrue(bare.get("Armor") == 8 && bare.get("Toughness") == 2 && bare.get("Attack damage") == 1
            && Gear.enchantments(player.getItemBySlot(Gear.Place.CHEST.slot)).size() == 1, "bare: " + bare);
        helper.assertTrue(Math.abs(enchanted.get("A hit of 10 does") - bare.get("A hit of 10 does") * 0.84) < 0.001,
            "Protection IV should block 16%: " + bare + " " + enchanted);
        menu.enchant(player, Gear.Place.CHEST, protection, 0);
        helper.assertTrue(Gear.enchantments(player.getItemBySlot(Gear.Place.CHEST.slot)).isEmpty(), "not taken off");
        player.getInventory().clearContent();
        helper.succeed();
    }

    @GameTest(template = "empty")
    public static void signOffsAreKept(GameTestHelper helper) {
        try {
            Path config = Files.createTempDirectory("signoffs");
            new SignOffs(config).accept("gear-1");
            helper.assertTrue(new SignOffs(config).accepted("gear-1") && !new SignOffs(config).accepted("gear-2"),
                "not kept");
        } catch (Exception e) {
            helper.fail(e.toString());
        }
        helper.succeed();
    }

    @GameTest(template = "empty")
    public static void whatIsInTheHandCanBeTakenOff(GameTestHelper helper) {
        var player = FakePlayerFactory.getMinecraft(helper.getLevel());
        player.getInventory().clearContent();
        player.getInventory().selected = 0;
        CrateMenu menu = new CrateMenu(1, player.getInventory(), Crate.stash(player), new ArrayList<>());
        menu.equip(player, Gear.Place.HAND, "minecraft:diamond_pickaxe");
        menu.equip(player, Gear.Place.HAND, "");
        helper.assertTrue(player.getMainHandItem().isEmpty()
            && player.getInventory().getItem(9).is(Items.DIAMOND_PICKAXE), "the pickaxe went back into the hand");
        helper.assertTrue(Gear.bare("Health") == 20 && Gear.bare("Mining speed") == 1 && Gear.bare("A hit of 10 does") == 10,
            "wrong bare player: " + Gear.bare());
        player.getInventory().clearContent();
        helper.succeed();
    }

    @GameTest(template = "empty")
    public static void clickingAgainTakesOffAndToolsSayWhatTheyAreFor(GameTestHelper helper) {
        var player = FakePlayerFactory.getMinecraft(helper.getLevel());
        player.getInventory().clearContent();
        CrateMenu menu = new CrateMenu(1, player.getInventory(), Crate.stash(player), new ArrayList<>());
        menu.equip(player, Gear.Place.HAND, "minecraft:diamond_pickaxe");
        menu.equip(player, Gear.Place.HAND, "minecraft:diamond_pickaxe");
        helper.assertTrue(player.getMainHandItem().isEmpty() && player.getInventory().isEmpty(), "not taken off");
        Uses iron = Uses.of(new ItemStack(Items.IRON_PICKAXE)), diamond = Uses.of(new ItemStack(Items.DIAMOND_PICKAXE));
        helper.assertTrue(iron.digs().equals(List.of("pickaxe")) && iron.tier().equals("Iron")
            && diamond.tier().equals("Diamond"), "pickaxes: " + iron + diamond);
        Uses axe = Uses.of(new ItemStack(Items.STONE_AXE));
        helper.assertTrue(axe.digs().equals(List.of("axe")) && axe.actions().contains("strips logs"), "axe: " + axe);
        helper.assertTrue(Uses.of(new ItemStack(Items.COAL_BLOCK)).none(), "a block is not a tool");
        helper.succeed();
    }

    @GameTest(template = "empty")
    public static void enchantmentsThatCannotGoTogetherAreRefused(GameTestHelper helper) {
        var player = FakePlayerFactory.getMinecraft(helper.getLevel());
        player.getInventory().clearContent();
        CrateMenu menu = new CrateMenu(1, player.getInventory(), Crate.stash(player), new ArrayList<>());
        menu.equip(player, Gear.Place.HAND, "minecraft:diamond_pickaxe");
        menu.enchant(player, Gear.Place.HAND, ResourceLocation.parse("minecraft:silk_touch"), 1);
        menu.enchant(player, Gear.Place.HAND, ResourceLocation.parse("minecraft:fortune"), 3);
        menu.enchant(player, Gear.Place.HAND, ResourceLocation.parse("minecraft:efficiency"), 5);
        var on = Gear.enchantments(player.getMainHandItem());
        var stats = Gear.stats(player.getMainHandItem(), Gear.Place.HAND.slot);
        helper.assertTrue(on.size() == 2, "Fortune went on beside Silk Touch: " + on);
        helper.assertTrue(stats.get("Mining speed") == 34, "Efficiency is not in the mining speed: " + stats);
        menu.enchant(player, Gear.Place.HAND, ResourceLocation.parse("minecraft:silk_touch"), 0);
        menu.enchant(player, Gear.Place.HAND, ResourceLocation.parse("minecraft:fortune"), 3);
        helper.assertTrue(Gear.enchantments(player.getMainHandItem()).size() == 2, "Fortune should now go on");
        player.getInventory().clearContent();
        helper.succeed();
    }

    @GameTest(template = "empty")
    public static void modifiersAreExplainedAndCounted(GameTestHelper helper) {
        try (var in = CreatorTests.class.getResourceAsStream("/assets/packforge/lang/en_us.json")) {
            var lang = com.google.gson.JsonParser.parseReader(new java.io.InputStreamReader(in)).getAsJsonObject();
            var missing = helper.getLevel().registryAccess()
                .registryOrThrow(net.minecraft.core.registries.Registries.ENCHANTMENT).keySet().stream()
                .filter(id -> id.getNamespace().equals("minecraft"))
                .filter(id -> !lang.has("enchantment.minecraft." + id.getPath() + ".desc")
                    || !lang.has("enchantment.minecraft." + id.getPath() + ".short"))
                .toList();
            helper.assertTrue(missing.isEmpty(), "no words for " + missing);
        } catch (Exception e) {
            helper.fail(e.toString());
        }
        var player = FakePlayerFactory.getMinecraft(helper.getLevel());
        player.getInventory().clearContent();
        CrateMenu menu = new CrateMenu(1, player.getInventory(), Crate.stash(player), new ArrayList<>());
        menu.equip(player, Gear.Place.HAND, "minecraft:diamond_sword");
        menu.enchant(player, Gear.Place.HAND, ResourceLocation.parse("minecraft:sharpness"), 5);
        menu.enchant(player, Gear.Place.HAND, ResourceLocation.parse("minecraft:unbreaking"), 3);
        var sword = Gear.stats(player.getMainHandItem(), Gear.Place.HAND.slot);
        helper.assertTrue(sword.get("Attack damage") == 10 && sword.get("Lasts about") == 6244, "sword: " + sword);
        player.getInventory().clearContent();
        helper.succeed();
    }

    @GameTest(template = "empty")
    public static void recipesSayWhatWouldBreak(GameTestHelper helper) {
        var level = helper.getLevel();
        var all = level.getRecipeManager().getRecipes();
        var registries = level.registryAccess();
        Recipes wooden = Recipes.of(Items.WOODEN_PICKAXE, all, registries, java.util.Set.of());
        Recipes diamond = Recipes.of(Items.DIAMOND_PICKAXE, all, registries, java.util.Set.of());
        Recipes planks = Recipes.of(Items.OAK_PLANKS, all, registries, java.util.Set.of());
        helper.assertTrue(wooden.makes().size() == 1 && wooden.makes().get(0).slots().stream().filter(s -> !s.isEmpty()).count() == 5, "wooden: " + wooden);
        helper.assertTrue(diamond.uses().stream().anyMatch(u -> u.result().is(Items.NETHERITE_PICKAXE) && u.breaks()),
            "the netherite upgrade should break without the diamond pickaxe: " + diamond.uses());
        helper.assertTrue(planks.uses().stream().anyMatch(u -> u.result().is(Items.STICK) && !u.breaks()),
            "sticks take any planks");
        helper.succeed();
    }

    @GameTest(template = "empty")
    public static void removalsAreKeptWithTheirSubstitute(GameTestHelper helper) {
        try {
            Path config = Files.createTempDirectory("removals");
            new Removals(config).flag("minecraft:wooden_pickaxe", "minecraft:stone_pickaxe");
            Removals read = new Removals(config);
            helper.assertTrue(read.substitute("minecraft:wooden_pickaxe").equals("minecraft:stone_pickaxe"), "lost");
            read.keep("minecraft:wooden_pickaxe");
            helper.assertTrue(!new Removals(config).flagged("minecraft:wooden_pickaxe"), "still flagged");
        } catch (Exception e) {
            helper.fail(e.toString());
        }
        helper.succeed();
    }

    @GameTest(template = "empty")
    public static void removalsChangeTheRecipes(GameTestHelper helper) {
        var server = helper.getLevel().getServer();
        var registries = server.registryAccess();
        var changes = RecipeChanges.plan(server,
            java.util.Map.of("minecraft:diamond_pickaxe", "minecraft:iron_pickaxe"));
        var netherite = changes.stream()
            .filter(c -> c.id().toString().equals("minecraft:netherite_pickaxe_smithing")).findFirst().orElse(null);
        helper.assertTrue(netherite != null && netherite.recipe() != null
            && ((net.minecraft.world.item.crafting.SmithingRecipe) netherite.recipe().value())
                .isBaseIngredient(new ItemStack(Items.IRON_PICKAXE)), "the substitute is not in: " + netherite);
        helper.assertTrue(changes.stream().anyMatch(c -> c.recipe() == null
            && c.id().toString().equals("minecraft:diamond_pickaxe")), "the recipe that makes it stayed");
        var bare = RecipeChanges.plan(server, java.util.Map.of("minecraft:diamond_pickaxe", ""));
        helper.assertTrue(bare.stream().anyMatch(c -> c.recipe() == null
            && c.id().toString().equals("minecraft:netherite_pickaxe_smithing")), "a broken recipe stayed");
        try {
            Path folder = Files.createTempDirectory("recipes");
            RecipeChanges.write(folder, bare);
            helper.assertTrue(Files.readString(folder.resolve("data/minecraft/recipe/diamond_pickaxe.json"))
                .contains("neoforge:false"), "no file that takes the recipe out");
        } catch (java.io.IOException e) {
            helper.fail(e.toString());
        }
        var manager = server.getRecipeManager();
        int before = manager.getRecipes().size();
        RecipeChanges.use(server, bare);
        int during = manager.getRecipes().size();
        RecipeChanges.use(server, List.of());
        helper.assertTrue(during == before - bare.size() && manager.getRecipes().size() == before,
            before + " " + during + " " + bare.size());
        helper.succeed();
    }

    @GameTest(template = "empty")
    public static void searchTakesAModName(GameTestHelper helper) {
        ItemStack pickaxe = new ItemStack(Items.IRON_PICKAXE);
        helper.assertTrue(CrateMenu.matches(pickaxe, "@minec"), "part of a mod id");
        helper.assertTrue(CrateMenu.matches(pickaxe, "@Minecraft pickaxe"), "a mod and a word");
        helper.assertTrue(CrateMenu.matches(pickaxe, "iron @mine"), "a word and a mod");
        helper.assertFalse(CrateMenu.matches(pickaxe, "@create"), "another mod");
        helper.assertFalse(CrateMenu.matches(pickaxe, "@minecraft shovel"), "another item");
        helper.succeed();
    }

    @GameTest(template = "empty")
    public static void captureSkipsModsThatAreNotInstalled(GameTestHelper helper) {
        var ids = dev.packforge.export.Exporters.ids();
        helper.assertTrue(ids.contains("items"), "the game's own data is still captured: " + ids);
        helper.assertFalse(ids.contains("emc"), "ProjectE is not installed");
        helper.assertFalse(ids.contains("generators"), "Cobble Gen Galore is not installed");
        helper.succeed();
    }

    @GameTest(template = "empty")
    public static void everyItemIsTakenAsInCreativeAndTheInventoryEmpties(GameTestHelper helper) {
        var player = FakePlayerFactory.getMinecraft(helper.getLevel());
        var inventory = player.getInventory();
        inventory.clearContent();
        CrateMenu menu = new CrateMenu(1, inventory, null, new ArrayList<>());
        ItemStack stone = new ItemStack(Items.STONE), dirt = new ItemStack(Items.DIRT);
        menu.take(stone, 1, false, -1);
        helper.assertTrue(menu.getCarried().getCount() == 1, "a right click takes one");
        menu.take(stone, 0, false, -1);
        menu.take(stone, 0, false, -1);
        menu.take(stone, 1, false, -1);
        helper.assertTrue(menu.getCarried().getCount() == 2, "left adds one, right takes one back");
        menu.take(stone, 0, true, -1);
        helper.assertTrue(menu.getCarried().getCount() == 64, "shift takes a stack");
        menu.take(dirt, 0, false, -1);
        helper.assertTrue(menu.getCarried().isEmpty(), "a left click on another item empties the cursor");
        menu.take(dirt, 0, false, 3);
        helper.assertTrue(inventory.getItem(3).getCount() == 64, "a number key fills that place");

        inventory.setItem(12, stone.copy());
        inventory.setItem(39, new ItemStack(Items.IRON_HELMET));
        menu.clickMenuButton(player, CrateMenu.EMPTY_BAR);
        helper.assertTrue(inventory.getItem(3).isEmpty() && !inventory.getItem(12).isEmpty(), "only the hotbar");
        inventory.setItem(3, dirt.copy());
        menu.clickMenuButton(player, CrateMenu.EMPTY_BAG);
        helper.assertTrue(inventory.getItem(12).isEmpty() && !inventory.getItem(3).isEmpty(), "only above it");
        helper.assertTrue(!inventory.getItem(39).isEmpty(), "what is worn stayed");
        menu.clickMenuButton(player, CrateMenu.EMPTY_ALL);
        helper.assertTrue(inventory.isEmpty(), "everything");
        helper.succeed();
    }

    @GameTest(template = "empty")
    public static void machinesAreKnownForEveryKindOfRecipeAndCanBeNamed(GameTestHelper helper) {
        var server = helper.getLevel().getServer();
        var recipes = server.getRecipeManager().getRecipes();
        try {
            Path config = Files.createTempDirectory("machines");
            var jobs = new Machines(config).jobs(recipes, server.registryAccess());
            var smelting = jobs.stream().filter(j -> j.type().equals("minecraft:smelting")).findFirst().orElseThrow();
            helper.assertTrue(smelting.machines().get(0).is(Items.FURNACE), "smelting is the furnace's");
            helper.assertTrue(smelting.results().stream().anyMatch(s -> s.is(Items.GLASS)), "no glass from it");
            var sample = recipes.stream().map(h -> h.value())
                .filter(r -> Machines.type(r).equals("minecraft:smelting")).findFirst().orElseThrow();
            new Machines(config).toggle(sample, Items.BLAST_FURNACE);
            helper.assertTrue(new Machines(config).of(sample).size() == 2, "the added machine was not kept");
            new Machines(config).toggle(sample, Items.FURNACE);
            helper.assertTrue(new Machines(config).of(sample).get(0).is(Items.BLAST_FURNACE), "not taken off");
        } catch (java.io.IOException e) {
            helper.fail(e.toString());
        }
        helper.succeed();
    }

    @GameTest(template = "empty")
    public static void workThatIsNoRecipeIsReadFromTheGame(GameTestHelper helper) {
        var level = helper.getLevel();
        var brewing = level.potionBrewing();
        var registries = level.registryAccess();
        helper.assertTrue(gives(Worked.of(Worked.STRIPPING, brewing, registries), Items.OAK_LOG,
            Items.STRIPPED_OAK_LOG), "an axe strips a log");
        helper.assertTrue(gives(Worked.of(Worked.WAXING, brewing, registries), Items.COPPER_BLOCK,
            Items.WAXED_COPPER_BLOCK), "honeycomb waxes copper");
        helper.assertTrue(gives(Worked.of(Worked.SCRAPING, brewing, registries), Items.EXPOSED_COPPER,
            Items.COPPER_BLOCK), "an axe scrapes it back");
        helper.assertTrue(gives(Worked.of(Worked.LOOM, brewing, registries), Items.CREEPER_BANNER_PATTERN,
            Items.WHITE_BANNER), "a pattern item makes a banner");
        helper.assertTrue(Worked.of(Worked.GRINDSTONE, brewing, registries).size() == 3, "three things it does");
        helper.assertTrue(Worked.of(Worked.CARTOGRAPHY, brewing, registries).size() == 3, "three things it does");
        helper.assertTrue(gives(Trades.all(level), Items.PAPER, Items.EMERALD), "a librarian buys paper");
        var job = Trades.job(level);
        helper.assertTrue(job.machines().stream().anyMatch(s -> s.is(Items.LECTERN)), "no lectern for librarians");
        var loot = Loot.all(level.getServer());
        helper.assertTrue(loot.stream().anyMatch(r -> r.result().is(Items.ROTTEN_FLESH)), "zombies drop flesh");
        helper.assertTrue(loot.stream().anyMatch(r -> r.result().is(Items.SADDLE)), "chests hold saddles");
        helper.assertTrue(!gives(loot, Items.OAK_PLANKS, Items.OAK_PLANKS), "a block that only drops itself");
        helper.succeed();
    }

    @GameTest(template = "empty")
    public static void beaconEffectsShowInTheTotalsAndToolsListTheirBlocks(GameTestHelper helper) {
        var none = java.util.Collections.nCopies(Gear.Place.values().length, ItemStack.EMPTY);
        var bare = Gear.totals(none);
        var with = Gear.totals(none, java.util.Map.of(Gear.Beacon.STRENGTH, 2, Gear.Beacon.RESISTANCE, 1,
            Gear.Beacon.SPEED, 1));
        helper.assertTrue(with.get("Attack damage") == bare.get("Attack damage") + 6, "Strength II adds six");
        helper.assertTrue(with.get("A hit of 10 does") == 8, "Resistance takes a fifth");
        helper.assertTrue(with.get("Movement %") > bare.get("Movement %"), "Speed");
        var tiers = Uses.of(new ItemStack(Items.IRON_PICKAXE)).tiers();
        helper.assertTrue(tiers.stream().anyMatch(t -> t.name().equals("Iron") && t.gets()
            && t.blocks().stream().anyMatch(s -> s.is(Items.DIAMOND_ORE))), "iron gets diamond ore");
        helper.assertTrue(tiers.stream().anyMatch(t -> t.name().equals("Diamond") && !t.gets()
            && t.blocks().stream().anyMatch(s -> s.is(Items.OBSIDIAN))), "iron does not get obsidian");
        helper.succeed();
    }

    @GameTest(template = "empty")
    public static void plannedQuestsAreKeptAndCheckedAgainstTheStart(GameTestHelper helper) {
        var server = helper.getLevel().getServer();
        try {
            Path config = Files.createTempDirectory("quests");
            var plan = new QuestPlan(config);
            var planks = plan.add("minecraft:oak_planks");
            var table = plan.add("minecraft:crafting_table");
            helper.assertTrue(plan.link(table, planks.id), "planks come first");
            helper.assertFalse(plan.link(planks, table.id), "a loop was let in");
            plan.move(planks, "First steps");
            var read = new QuestPlan(config);
            helper.assertTrue(read.quest(table.id).after.contains(planks.id), "the order was not kept");
            helper.assertTrue(read.chapters().contains("First steps"), "the chapter was not kept");

            var recipes = server.getRecipeManager().getRecipes();
            var reach = new Reach(recipes, server.registryAccess(), new Machines(config), Loot.all(server),
                helper.getLevel().potionBrewing(), read.start(), java.util.Set.of());
            helper.assertTrue(reach.can(Items.CRAFTING_TABLE), "a tree gives a table");
            helper.assertTrue(reach.can(Items.WOODEN_PICKAXE), "and a pickaxe");
            helper.assertTrue(reach.can(Items.APPLE), "leaves drop apples");
            helper.assertFalse(reach.can(Items.DIAMOND), "no diamonds from a tree and dirt");
            var why = reach.missing(Items.DIAMOND_PICKAXE);
            helper.assertTrue(why.size() > 1 && why.get(0) == Items.DIAMOND_PICKAXE, "no way back: " + why);
            var iron = reach.missing(Items.IRON_INGOT);
            helper.assertFalse(iron.contains(Items.IRON_BLOCK), "a block of itself explained it: " + iron);
            var without = new Reach(recipes, server.registryAccess(), new Machines(config), Loot.all(server),
                helper.getLevel().potionBrewing(), read.start(), java.util.Set.of(Items.STICK));
            helper.assertFalse(without.can(Items.WOODEN_PICKAXE), "a flagged item still counted");
        } catch (java.io.IOException e) {
            helper.fail(e.toString());
        }
        helper.succeed();
    }

    @GameTest(template = "empty")
    public static void recipesNoFileHasAreToldApart(GameTestHelper helper) {
        var server = helper.getLevel().getServer();
        var scripted = Scripted.of(server);
        helper.assertTrue(scripted.note("minecraft:oak_planks").isEmpty(), "a data pack's own recipe was marked");
        helper.assertTrue(scripted.added().stream().noneMatch(id -> id.equals("minecraft:stick")), "marked");
        helper.succeed();
    }

    private static boolean gives(List<Recipes.Use> rows, net.minecraft.world.item.Item in,
                                 net.minecraft.world.item.Item out) {
        return rows.stream().anyMatch(r -> r.result().is(out) && r.slots().get(0).stream().anyMatch(s -> s.is(in)));
    }

    private static boolean has(List<ItemStack> list, net.minecraft.world.item.Item item, int count) {
        return list.stream().anyMatch(s -> s.is(item) && s.getCount() == count);
    }
}
