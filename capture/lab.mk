# modpack-lab / capture make targets. Include from a pack Makefile:
#   PACKFORGE_ROOT ?= $(abspath ../../../minecraft-packforge)   # from <cp-verdant>/packs/<pack>
#   -include $(PACKFORGE_ROOT)/capture/lab.mk
# LAB_DIR defaults to this file's own directory (the capture/ dir in packforge), computed at include time.
_CAPTURE_DIR := $(dir $(abspath $(lastword $(MAKEFILE_LIST))))
LAB_DIR     ?= $(_CAPTURE_DIR)
LAB_OUT     ?= .lab
LAB_CAPTURE ?= capture
LAB_ARGS    ?=
EULA        ?= 1
LAB_INSTANCE ?= $(DEV_MC_DIR)

lab-doctor:    ## check Docker and the pack are ready for a server snapshot
	@$(LAB_DIR)/lab.sh doctor --out $(LAB_OUT) --capture $(LAB_CAPTURE) $(LAB_ARGS)

lab-snapshot:  ## boot the pack on a headless server in Docker and write capture/current.json (needs EULA=1; BASELINE=1 for the baseline)
	@$(LAB_DIR)/lab.sh snapshot --out $(LAB_OUT) --capture $(LAB_CAPTURE) $(if $(EULA),--accept-eula,) $(if $(BASELINE),--baseline,) $(LAB_ARGS)

lab-dump: lab-snapshot  ## snapshot, then write docs/recipe_data.json from capture/current.json (not on a BASELINE=1 run)
	@if [ -n "$(BASELINE)" ]; then echo "baseline run: $(LAB_CAPTURE)/baseline.json written; docs/recipe_data.json left alone"; \
	else python3 scripts/snapshot-to-dump.py --snapshot $(LAB_CAPTURE)/current.json; fi

capture-install:  ## no Docker: put the exporter into the dev instance, then open a throwaway single-player world
	@python3 $(LAB_DIR)/instance.py install --instance "$(LAB_INSTANCE)"

capture-finish:   ## no Docker: write capture/current.json from the dev instance's dump and remove the exporter
	@python3 $(LAB_DIR)/instance.py finish --instance "$(LAB_INSTANCE)" --pack . --capture $(LAB_CAPTURE)

lab-test:      ## unit tests for the capture tool (no Docker needed)
	@python3 -m unittest discover -s $(LAB_DIR)/tests

.PHONY: lab-doctor lab-snapshot lab-dump lab-test capture-install capture-finish
