package dev.packforge.creator;

import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.util.RandomSource;
import net.minecraft.world.entity.EntityType;
import net.minecraft.world.entity.npc.Villager;
import net.minecraft.world.entity.npc.VillagerProfession;
import net.minecraft.world.entity.npc.VillagerTrades;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.Items;
import net.minecraft.world.item.alchemy.PotionBrewing;
import net.minecraft.world.item.trading.MerchantOffer;
import net.minecraft.world.level.Level;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.WeakHashMap;

/**
 * What villagers and the wandering trader offer. A trade is code that makes an offer by chance, so each is asked many
 * times and the different offers kept. Treasure maps are left out: asking for one searches the world for the place.
 */
public final class Trades {
    public static final String TYPE = "packforge:trading";
    private static final int TRIES = 48;
    private static final Map<PotionBrewing, List<Recipes.Use>> READ = new WeakHashMap<>();

    private Trades() {}

    public static synchronized List<Recipes.Use> all(Level level) {
        return READ.computeIfAbsent(level.potionBrewing(), k -> read(level));
    }

    public static Machines.Job job(Level level) {
        List<ItemStack> machines = new ArrayList<>();
        machines.add(new ItemStack(Items.EMERALD));
        // the block that gives a villager each job
        for (VillagerProfession profession : BuiltInRegistries.VILLAGER_PROFESSION) {
            BuiltInRegistries.POINT_OF_INTEREST_TYPE.holders()
                .filter(poi -> profession != VillagerProfession.NONE && profession != VillagerProfession.NITWIT
                    && profession.heldJobSite().test(poi))
                .flatMap(poi -> poi.value().matchingStates().stream()).map(state -> state.getBlock().asItem())
                .filter(item -> item != Items.AIR).distinct().forEach(item -> machines.add(new ItemStack(item)));
        }
        return new Machines.Job(TYPE, machines, all(level).stream().map(Recipes.Use::result).toList());
    }

    private static List<Recipes.Use> read(Level level) {
        var villager = new Villager(EntityType.VILLAGER, level);
        List<Recipes.Use> out = new ArrayList<>();
        for (VillagerProfession profession : BuiltInRegistries.VILLAGER_PROFESSION) {
            var levels = VillagerTrades.TRADES.get(profession);
            if (levels == null) continue;
            String name = capital(BuiltInRegistries.VILLAGER_PROFESSION.getKey(profession).getPath());
            levels.keySet().intStream().sorted().forEach(rank ->
                offers(out, villager, levels.get(rank), name + ", level " + rank));
        }
        VillagerTrades.WANDERING_TRADER_TRADES.values()
            .forEach(listings -> offers(out, villager, listings, "Wandering trader"));
        return out;
    }

    private static String capital(String word) {
        return Character.toUpperCase(word.charAt(0)) + word.substring(1).replace('_', ' ');
    }

    private static void offers(List<Recipes.Use> out, Villager trader, VillagerTrades.ItemListing[] listings,
                               String who) {
        var random = RandomSource.create(1);
        Map<String, MerchantOffer> found = new LinkedHashMap<>();
        Map<String, Boolean> varies = new LinkedHashMap<>();
        for (var listing : listings) {
            if (listing.getClass().getSimpleName().contains("TreasureMap")) continue;
            for (int i = 0; i < TRIES; i++) {
                MerchantOffer offer;
                try {
                    offer = listing.getOffer(trader, random);
                } catch (RuntimeException e) {
                    break; // a mod's trade that needs more of the world than there is here
                }
                if (offer == null) continue;
                String key = offer.getBaseCostA().getItem() + " " + offer.getCostB().getItem() + " "
                    + offer.getResult().getItem();
                var kept = found.putIfAbsent(key, offer);
                if (kept == null) continue;
                if (kept.getBaseCostA().getCount() != offer.getBaseCostA().getCount()) varies.put(key, true);
                if (offer.getBaseCostA().getCount() < kept.getBaseCostA().getCount()) found.put(key, offer);
            }
        }
        found.forEach((key, offer) -> {
            List<ItemStack> second = offer.getCostB().isEmpty() ? List.of() : List.of(offer.getCostB().copy());
            out.add(Worked.use(TYPE, who + "/" + key, List.of(offer.getBaseCostA().copy()), second,
                offer.getResult().copy(), "1\n" + who + (varies.containsKey(key) ? "\nThe price varies; the lowest is shown"
                    : "")));
        });
    }
}
