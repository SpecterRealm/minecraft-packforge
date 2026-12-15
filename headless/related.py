"""Which mods actually touch each other, from the full pack's recipes: a pair is related when a recipe of one uses an item or tag of the other."""
from __future__ import annotations

import json
import re
from collections import Counter

REF = re.compile(r'"(?:item|tag|id)":\s*"#?([a-z0-9_.-]+):')
SKIP = {"minecraft", "c", "neoforge", "forge"}


def pairs(recipes: dict, mods: set, min_links: int = 3) -> list[tuple[str, str, int]]:
    """[(a, b, links)] strongest first; a < b. Only mods in ``mods``, never minecraft or the shared tag namespace."""
    n: Counter = Counter()
    for rid, rec in recipes.items():
        owner = rid.split(":", 1)[0]
        if owner in SKIP or owner not in mods:
            continue
        for ref in set(REF.findall(json.dumps(rec))):
            if ref != owner and ref not in SKIP and ref in mods:
                n[tuple(sorted((owner, ref)))] += 1
    return sorted(((a, b, c) for (a, b), c in n.items() if c >= min_links), key=lambda t: (-t[2], t[0], t[1]))
