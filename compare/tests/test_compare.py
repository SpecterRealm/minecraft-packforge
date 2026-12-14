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

    def test_merge_hand_wins_per_field(self):
        m = c.merge({"output": 10, "unit": "FE/t", "system": "FE", "source": "tooltip"}, {"output": "20"})
        self.assertEqual((m["output"], m["unit"], m["source"]), (20.0, "FE/t", "hand"))
        self.assertEqual(c.merge(None, {"unit": "EU/t"})["output"], None)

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
