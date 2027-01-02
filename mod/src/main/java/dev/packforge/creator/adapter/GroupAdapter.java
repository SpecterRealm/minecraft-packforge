package dev.packforge.creator.adapter;

import dev.packforge.creator.Groups;
import net.minecraft.server.packs.resources.ResourceManager;
import net.minecraft.world.item.ItemStack;

import java.io.IOException;
import java.util.List;
import java.util.Set;

/**
 * One grouping mod. The groups in {@code config/packforge/groups/} are the source; an adapter writes them the way its
 * mod wants them and reads back the groups the mod has from elsewhere.
 */
public interface GroupAdapter {
    /** A group the mod has that was not made here. */
    record Found(String id, String name, boolean fromPack, Set<String> items) {}

    /**
     * Gives the mod the group, and switches off the one it replaces. {@code items} are those the group shows: a group
     * may hold more, which another group shows.
     */
    void publish(Groups.Group group, Set<String> items) throws IOException;

    /** Takes the group away again, and brings back the one it replaced. */
    void withdraw(Groups.Group group) throws IOException;

    List<Found> read(List<ItemStack> all);

    /** Has the running game pick up what was written; false if it cannot. */
    boolean reload(ResourceManager resources);
}
