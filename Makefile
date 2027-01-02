PACK           ?= liminal
AUTO           ?= all

.PHONY: lint-setup mc-fetch mc-notes mc-registries upgrade-check review library-scan serve textures lint test check instances names import export mod-build workshop mod-install mod-collect mod-remove headless-setup headless-mods headless-run headless-series headless-summary headless-overnight

serve:
	@python3 server.py

textures:
	@python3 -m registry icons --pack "$(PACK)"

lint:
	@bash scripts/lint.sh

lint-setup:         ## once per clone: run the lint gate before every push
	git config core.hooksPath .githooks

test:
	@bash scripts/test.sh

check: lint test

instances:
	@python3 -m registry instances

names:
	@python3 -m registry names --pack "$(PACK)"

import:
	@python3 -m registry import --pack "$(PACK)"

export:
	@python3 -m registry export --pack "$(PACK)"

# The Pack Forge game mod (mod/): reads what JEI and the game know and writes it to files.
review:             ## add a mod for review: JAR=path or URL=direct .jar link; EULA=1 to run it headless (you accept the Minecraft EULA)
	@python3 -m library review --pack "$(PACK)" $(if $(JAR),--jar "$(JAR)",) $(if $(URL),--url "$(URL)",) $(if $(EULA),--accept-eula,)

mc-fetch:           ## refresh Minecraft releases and which loaders support each (metadata only)
	@python3 -m mcmeta fetch

mc-notes:           ## Mojang's patch notes for every Minecraft release
	@python3 -m mcmeta notes

mc-registries:      ## what each release has (items, blocks, mobs, biomes…): downloads each server jar, runs the data generator, deletes the jar
	@python3 -m mcmeta registries --since "$(or $(SINCE),1.20)"

upgrade-check:      ## ask Modrinth which of the pack's mods have builds for newer Minecraft versions (metadata only)
	@python3 -m library upgrade --pack "$(PACK)"

library-scan:       ## read every jar and config in the pack into the shared mod library (no game needed)
	@python3 -m library scan --pack "$(PACK)"

mod-build:
	@python3 mod/modctl.py build

mod-install:        ## copy the jar into the pack's dev instance (EXIT=1 quits the game when the dump is done)
	@python3 mod/modctl.py install --pack "$(PACK)" --auto "$(AUTO)" $(if $(EXIT),--exit,)

workshop: mod-build   ## small instance for trying the creator tools, mods as in workshop/mods.toml; then start it; GUI=3 tries another GUI scale
	@python3 scripts/workshop.py $(if $(GUI),--gui $(GUI))
	@"/Applications/Prism Launcher.app/Contents/MacOS/prismlauncher" --launch PackForge-Workshop --show-window &

mod-collect:
	@python3 mod/modctl.py collect --pack "$(PACK)"

mod-remove:
	@python3 mod/modctl.py remove --pack "$(PACK)"

# Headless captures: a dedicated server with chosen mods (see docs/headless.md). MODS=a,b,c  MODE=each|cumulative|pairs|all
headless-setup:     ## install one NeoForge server (downloads it, needs Java 21)
	@python3 -m headless setup --pack "$(PACK)" $(if $(NEOFORGE),--neoforge $(NEOFORGE),)

headless-mods:      ## list the mods in the pack's mods folder
	@python3 -m headless mods --pack "$(PACK)"

headless-run:       ## one run: make headless-run MODS=create,ae2 NAME=x EULA=1
	@python3 -m headless run --pack "$(PACK)" --name "$(or $(NAME),run)" --mods "$(MODS)" $(if $(CONFIG),--with-config,) $(if $(EULA),--accept-eula,)

headless-series:    ## baseline plus a run per mod (or cumulative, pairs, all): make headless-series MODS=a,b MODE=each EULA=1
	@python3 -m headless series --pack "$(PACK)" --mods "$(MODS)" --mode "$(or $(MODE),each)" $(if $(CONFIG),--with-config,) $(if $(EULA),--accept-eula,)

headless-summary:   ## what each run captured and added
	@python3 -m headless summary --pack "$(PACK)"

headless-overnight: ## every mod alone, then the pairs whose recipes reference each other; keeps the Mac awake. make headless-overnight EULA=1 JOBS=2
	@caffeinate -i python3 -m headless series --pack "$(PACK)" --mods all --mode related --jobs $(or $(JOBS),2) $(if $(CONFIG),--with-config,) $(if $(EULA),--accept-eula,)
