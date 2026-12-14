PACK           ?= liminal
AUTO           ?= jei,keybindings

.PHONY: serve textures lint test check instances names import export mod-build mod-install mod-collect mod-remove

serve:
	@python3 server.py

textures:
	@python3 -m registry icons --pack "$(PACK)"

lint:
	@bash scripts/lint.sh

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
mod-build:
	@python3 mod/modctl.py build

mod-install:        ## copy the jar into the pack's dev instance (EXIT=1 quits the game when the dump is done)
	@python3 mod/modctl.py install --pack "$(PACK)" --auto "$(AUTO)" $(if $(EXIT),--exit,)

mod-collect:
	@python3 mod/modctl.py collect --pack "$(PACK)"

mod-remove:
	@python3 mod/modctl.py remove --pack "$(PACK)"
