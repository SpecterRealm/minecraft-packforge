PACK           ?= liminal

.PHONY: serve textures lint test check instances names import export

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
