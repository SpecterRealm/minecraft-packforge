import json
import unittest
from pathlib import Path

import mcmeta


class T(unittest.TestCase):
    def test_neoforge_mc(self):
        self.assertEqual(mcmeta.neoforge_mc("21.1.268"), "1.21.1")
        self.assertEqual(mcmeta.neoforge_mc("21.0.5-beta"), "1.21")
        self.assertEqual(mcmeta.neoforge_mc("26.4.0.32-beta"), "26.4")
        self.assertEqual(mcmeta.neoforge_mc("26.1.2.7"), "26.1.2")

    def test_build(self):
        raw = {"mojang": json.dumps({"versions": [{"id": "1.21.1", "type": "release", "releaseTime": "2024-08-08T00:00:00"},
                                                  {"id": "26.4", "type": "release", "releaseTime": "2026-12-01T00:00:00"},
                                                  {"id": "26.5-snap", "type": "snapshot", "releaseTime": "2026-12-10T00:00:00"}]}),
               "neoforge": "<version>21.1.1</version><version>21.1.2</version><version>26.4.0.1-beta</version>",
               "forge": json.dumps({"1.21.1": ["1.21.1-52.0.1"]}),
               "fabric": json.dumps([{"version": "26.4", "stable": True}, {"version": "26.5-snap", "stable": False}]),
               "quilt": json.dumps([])}
        d = mcmeta.build(raw)
        self.assertEqual([r["mc"] for r in d["releases"]], ["1.21.1", "26.4"])
        self.assertEqual(d["loaders"]["NeoForge"]["1.21.1"]["builds"], 2)
        self.assertFalse(d["loaders"]["NeoForge"]["26.4"]["stable"])
        self.assertIn("1.21.1", d["loaders"]["Forge"])
        self.assertEqual(list(d["loaders"]["Fabric"]), ["26.4"])


    def test_notes_sections(self):
        got = mcmeta.notes_sections("<p>Intro</p><h2>New Features</h2><ul><li>Added <b>penguins</b></li></ul><h2>Fixes</h2><p>Lots</p>")
        self.assertEqual([s["heading"] for s in got], ["", "New Features", "Fixes"])
        self.assertEqual(got[1]["items"], ["Added penguins"])

    def test_java_needed(self):
        self.assertEqual([mcmeta.java_needed(v) for v in ("1.20.4", "1.20.5", "1.21.11", "26.1")], [17, 21, 21, 25])
        self.assertEqual(mcmeta.java_command("docker:img", Path("/w"))[:2], ["docker", "run"])

    def test_diff(self):
        d = mcmeta.diff({"item": ["a", "b"], "biome": ["x"]}, {"item": ["a", "c"], "biome": ["x"]})
        self.assertEqual(d, {"item": {"added": ["c"], "removed": ["b"]}})

    def test_link_text_fast_matches_regex(self):
        """The word-index linker gives exactly what the regex of every name gives: longest name first, plurals,
        lowercase words left alone (and still consumed), punctuation and word boundaries."""
        reg = {"entity_type": ["minecraft:bee", "minecraft:iron_golem", "minecraft:creeper"],
               "item": ["minecraft:bee_nest", "minecraft:iron_ingot", "minecraft:tnt", "minecraft:music_disc_5"],
               "block": ["minecraft:stone", "minecraft:beehive"]}
        idx = mcmeta.name_index(reg, {"entity_type": ["minecraft:bee"]})
        names = sorted(idx, key=len, reverse=True)
        import re
        rx = re.compile(r"\b(?:" + "|".join(re.escape(n) for n in names) + r")s?\b", re.I)
        by_first = mcmeta.name_starts(idx)
        for text in ["Bees now leave the Bee Nest; Iron Golems ignore TNTs.", "iron golem and Iron Golem", "Beehives, Beehive",
                     "Stone. stones, Stones!", "Music Disc 5 drops", "Creepers' fuse", "Bees", "", "no links here",
                     "Iron Golem's Iron Ingots", "BEES and bee and Bee"]:
            self.assertEqual(mcmeta.link_text_fast(text, idx, by_first), mcmeta.link_text(text, idx, rx), text)
        notes = {"title": "t", "sections": [{"heading": "Bees", "items": ["The Iron Golem"]}]}
        a = mcmeta.linked_notes(notes, reg)
        self.assertIs(mcmeta.linked_notes(notes, reg), a)          # cached for the same notes and registries
        self.assertEqual(a["sections"][0]["segs"][0][1][0], "Iron Golem")


if __name__ == "__main__":
    unittest.main()
