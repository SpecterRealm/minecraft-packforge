package dev.packforge;

import net.neoforged.bus.api.IEventBus;
import net.neoforged.fml.common.Mod;
import net.neoforged.fml.loading.FMLEnvironment;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

/**
 * Pack Forge companion. Reads what the running game knows and writes it to files for the Pack Forge tool, and gives a
 * pack builder a creator world and test kits. It changes nothing in the game unless a command, a system property or
 * that world type asks it to.
 *
 * Use in game:  /packforge list | /packforge dump <exporter>
 * Unattended:   -Dpackforge.auto=jei,registries   (runs each exporter as soon as its data exists)
 *               -Dpackforge.exit=true             (quit the game once the auto exporters have finished)
 *               -Dpackforge.out=<folder>          (default: <game folder>/packforge)
 */
@Mod(PackForge.ID)
public class PackForge {
    public static final String ID = "packforge";
    public static final Logger LOG = LoggerFactory.getLogger("PackForge");

    public PackForge(IEventBus modBus) {
        // Client and server code live in separate classes, so a dedicated server never loads a client class.
        if (FMLEnvironment.dist.isClient()) ClientSide.init(modBus);
        else ServerAuto.init();
        dev.packforge.creator.Creator.init();
        dev.packforge.creator.Crate.register(modBus);
    }
}
