package dev.packforge.creator;

import dev.packforge.PackForge;
import net.minecraft.world.entity.player.Player;
import net.neoforged.fml.ModList;

import java.lang.reflect.Method;
import java.util.Optional;

/** Where a player stands with the quest book, asked of FTB Quests on the server. */
public final class Progress {
    public enum State { NONE, OPEN, DONE, LOCKED }

    private final Object file, data;
    private final Method getQuest, isCompleted, depsComplete;

    private Progress(Object file, Object data, Method getQuest, Method isCompleted, Method depsComplete) {
        this.file = file;
        this.data = data;
        this.getQuest = getQuest;
        this.isCompleted = isCompleted;
        this.depsComplete = depsComplete;
    }

    /** Empty without FTB Quests, or before the player has a team. */
    static Optional<Progress> of(Player player) {
        if (!ModList.get().isLoaded("ftbquests")) return Optional.empty();
        try {
            Object file = Class.forName("dev.ftb.mods.ftbquests.quest.ServerQuestFile").getField("INSTANCE").get(null);
            if (file == null) return Optional.empty();
            Optional<?> data = (Optional<?>) file.getClass().getMethod("getTeamData", Player.class).invoke(file, player);
            if (data.isEmpty()) return Optional.empty();
            Class<?> object = Class.forName("dev.ftb.mods.ftbquests.quest.QuestObject");
            Class<?> quest = Class.forName("dev.ftb.mods.ftbquests.quest.Quest");
            Class<?> team = data.get().getClass();
            return Optional.of(new Progress(file, data.get(), file.getClass().getMethod("getQuest", long.class),
                team.getMethod("isCompleted", object), team.getMethod("areDependenciesComplete", quest)));
        } catch (ReflectiveOperationException e) {
            PackForge.LOG.warn("[PACKFORGE] cannot read quest progress", e);
            return Optional.empty();
        }
    }

    State state(String id) {
        try {
            Object quest = getQuest.invoke(file, Long.parseUnsignedLong(id, 16));
            if (quest == null) return State.NONE;
            if ((boolean) isCompleted.invoke(data, quest)) return State.DONE;
            // canStartTasks is true for every quest in a flexible book, locked ones too
            return (boolean) depsComplete.invoke(data, quest) ? State.OPEN : State.LOCKED;
        } catch (ReflectiveOperationException | NumberFormatException e) {
            return State.NONE;
        }
    }
}
