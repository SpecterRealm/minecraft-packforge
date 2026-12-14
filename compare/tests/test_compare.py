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


if __name__ == "__main__":
    unittest.main()
