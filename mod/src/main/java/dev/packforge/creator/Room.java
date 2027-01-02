package dev.packforge.creator;

import net.minecraft.core.BlockPos;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.Blocks;

/** A walled, lit floor to set machines up on. */
public final class Room {
    static final int RADIUS = 24;
    static final int HEIGHT = 5;

    private Room() {}

    /** Builds the room with its floor centered on {@code center}, clearing the space above the floor. */
    public static void build(ServerLevel level, BlockPos center) {
        for (int x = -RADIUS; x <= RADIUS; x++) {
            for (int z = -RADIUS; z <= RADIUS; z++) {
                boolean lamp = Math.floorMod(x, 4) == 0 && Math.floorMod(z, 4) == 0;
                set(level, center.offset(x, 0, z), lamp ? Blocks.SEA_LANTERN : Blocks.SMOOTH_QUARTZ);
                boolean edge = Math.abs(x) == RADIUS || Math.abs(z) == RADIUS;
                boolean partition = Math.abs(x) == 12 && Math.abs(z) <= 8;
                for (int y = 1; y <= HEIGHT; y++) {
                    set(level, center.offset(x, y, z), edge || partition ? Blocks.POLISHED_ANDESITE : Blocks.AIR);
                }
            }
        }
    }

    private static void set(ServerLevel level, BlockPos pos, Block block) {
        level.setBlock(pos, block.defaultBlockState(), Block.UPDATE_CLIENTS);
    }
}
