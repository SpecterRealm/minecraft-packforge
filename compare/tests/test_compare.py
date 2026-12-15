import unittest

import compare as c


def row(i, layer, out, emc=None, system="FE", unit="FE/t"):
    return {"id": i, "name": i, "layer": layer, "output": out, "emc": emc, "system": system, "unit": unit}


class T(unittest.TestCase):
    def test_tooltip(self):
        self.assertEqual(c.from_tooltip(["Stored: 0/2M FE", "Generates: 1.5k FE/t"])["output"], 1500)
        self.assertEqual(c.from_tooltip(["Buffer: 64000 FE, output: 2000 FE/t"])["output"], 2000)
        self.assertEqual(c.from_tooltip(["Generation Factor: 1k FE/t"]), None)
        self.assertIsNone(c.from_tooltip(["EMC: 8"]))

    def test_merge_pack_then_library_then_data(self):
        auto = {"output": 10, "unit": "FE/t", "system": "FE", "source": "tooltip"}
        self.assertEqual(c.merge(auto, {"output": "20"}, {"output": 30})["source"], "pack")
        m = c.merge(auto, {}, {"output": 30, "unit": "items/s"})
        self.assertEqual((m["output"], m["unit"], m["source"]), (30.0, "items/s", "library"))
        self.assertEqual(c.merge(auto, None)["source"], "tooltip")

    def test_plan_flags(self):
        rows = [row("create", 8, 40), row("stone", 2, 2), row("diamond", 3, 64)]
        for r in rows:
            r["flags"], r["used_in"] = [], 0
        c.plan_flags(rows, ["create", "stone", "diamond"])
        k = {r["id"]: {f["kind"] for f in r["flags"]} for r in rows}
        self.assertEqual(k["create"], set())
        self.assertEqual(k["stone"], {"early", "no_step", "unused"})
        self.assertEqual(k["diamond"], {"early"})
        self.assertEqual([r["id"] for r in c.order(rows, ["diamond"])], ["diamond", "stone", "create"])

    def test_flags(self):
        rows = [row("a", 2, 10), row("b", 3, 10), row("c", 3, 10), row("d", 4, 80), row("e", 4, 5, system="EU", unit="EU/t")]
        c.flags(rows)
        k = {r["id"]: {f["kind"] for f in r["flags"]} for r in rows}
        self.assertEqual(k["a"], set())
        self.assertEqual(k["b"], {"tie", "no_gain"})
        self.assertEqual(k["d"], {"jump"})
        self.assertEqual(k["e"], set())

    def test_order_puts_unknown_layer_last(self):
        rows = [row("x", None, 1), row("y", 3, 1), row("z", 2, 1)]
        self.assertEqual([r["id"] for r in c.order(rows)], ["z", "y", "x"])

    def test_review_tradeoffs_and_no_reason(self):
        def mk(i, layer, out, fp, anim, setup, upkeep, used=0):
            r = row(i, layer, out, unit="items/s", system="items")
            r.update(footprint=fp, animated=anim, setup=setup, upkeep=upkeep, used_in=used)
            return r
        create = mk("create", 8, 40, 6, True, "multiblock", "rotation")
        stone = mk("stone", 2, 2, 4, False, "adjacent blocks", "passive")
        diamond = mk("diamond", 3, 64, 4, False, "adjacent blocks", "passive")
        bad = mk("bad", 9, 1, 9, True, "multiblock", "fuel")
        rows = [create, stone, diamond, bad]
        c.review(rows, ["create", "stone", "diamond", "bad"])
        self.assertEqual(stone["verdict"], "warn")           # built before create (layer 2 < 8)
        self.assertTrue(any(n["level"] == "info" for n in stone["notes"]))   # smaller, no moving parts, but less output
        self.assertTrue(any(n["text"].startswith("No reason") for n in bad["notes"]))
        self.assertTrue(any("hide" in n["text"] for n in bad["notes"]))
        self.assertIn("most output", diamond["best"])
        self.assertEqual(diamond["grade"]["output"], "good")
        self.assertEqual(bad["grade"]["space"], "bad")
        self.assertEqual(create["verdict"], "ok")

    def test_review_tools(self):
        def tool(i, layer, level, speed, dur, area=1, upkeep="manual"):
            r = row(i, layer, None, system="", unit="")
            r.update(level=level, speed=speed, durability=dur, area=area, upkeep=upkeep, used_in=1)
            return r
        iron, hammer, gold = tool("iron", 2, "iron", 6, 250), tool("hammer", 4, "iron", 4, 900, area=9), tool("gold", 3, "gold", 12, 32)
        rows = [iron, hammer, gold]
        c.review(rows, ["iron", "hammer", "gold"], "tool")
        self.assertIn("biggest area", hammer["best"])
        self.assertTrue(any(n["level"] == "info" and "bigger area" in n["text"] for n in hammer["notes"]))
        self.assertTrue(any("faster" in n["text"] for n in gold["notes"]))
        self.assertEqual(iron["grade"]["level"], "good")
        self.assertEqual([a["key"] for a in c.axis_list("tool")], ["level", "speed", "durability", "area", "upkeep"])

    def test_tool_stats_from_probes(self):
        def t(stone, iron, dia, obs, speed, netherite_rule=False):
            rules = [{"blocks": "#minecraft:incorrect_for_netherite_tool" if netherite_rule else "#minecraft:incorrect_for_iron_tool", "drops": False}]
            pr = {"stone": {"speed": speed, "drops": stone}, "iron_ore": {"drops": iron}, "diamond_ore": {"drops": dia}, "obsidian": {"drops": obs}}
            return {"rules": rules, "probes": pr}
        self.assertEqual(c.tool_stats(t(True, True, True, False, 6.0)), {"level": "iron", "speed": 6.0, "jobs": ["stone"]})
        self.assertEqual(c.tool_stats(t(True, True, True, True, 9.0, True))["level"], "netherite")
        self.assertEqual(c.tool_stats(t(False, False, False, False, 1.0)), {"level": None, "jobs": []})
        paxel = {"probes": {"stone": {"speed": 8, "drops": True}, "dirt": {"speed": 8}, "oak_log": {"speed": 8}}}
        self.assertEqual(c.tool_stats(paxel)["jobs"], ["stone", "dirt", "wood"])
        self.assertEqual(c.tool_stats(None), {})


if __name__ == "__main__":
    unittest.main()
