PRISM_DATA     := $(HOME)/Library/Application Support/PrismLauncher
PRISM_INSTANCE ?= CP-Liminal-Dev
MODS_DIR       ?= $(PRISM_DATA)/instances/$(PRISM_INSTANCE)/minecraft/mods
VERDANT_ROOT   ?= $(HOME)/Projects/specterrealm/minecraft-modpack-cp-verdant
PACK           ?= liminal
TEXTURES_OUT   ?= $(VERDANT_ROOT)/packs/$(PACK)/capture/textures

.PHONY: serve textures

serve:
	@python3 server.py

textures:
	@python3 extract_textures.py --mods-dir "$(MODS_DIR)" --out-dir "$(TEXTURES_OUT)"
