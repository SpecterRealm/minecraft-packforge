import unittest

from keybindings import conflicts, owner, view

MODS = {"ae2", "create", "xaerominimap", "ftbquests", "occultism", "jei"}


def k(id, cat, key="key.keyboard.k", ctx="IN_GAME", **kw):
    return {"id": id, "category": cat, "categoryName": kw.get("categoryName", ""), "key": key, "modifier": kw.get("modifier", "NONE"),
            "context": ctx, "unbound": kw.get("unbound", False)}


class KeyTests(unittest.TestCase):
    def test_owner_from_category_name_id_or_override(self):
        self.assertEqual(owner(k("key.attack", "key.categories.gameplay"), MODS, {}), "minecraft")
        self.assertEqual(owner(k("key.ae2.x", "key.ae2.category"), MODS, {}), "ae2")
        self.assertEqual(owner(k("a", "Xaero's Minimap", categoryName="Xaero's Minimap"), MODS, {}), "xaerominimap")
        self.assertEqual(owner(k("a", "jei.key.category.search"), MODS, {}), "jei")
        self.assertEqual(owner(k("a", "Mystery"), MODS, {}), "")
        self.assertEqual(owner(k("a", "Mystery"), MODS, {"Mystery": "create"}), "create")

    def test_conflicts_need_the_same_key_and_overlapping_contexts(self):
        keys = [k("a", "c", ctx="IN_GAME"), k("b", "c", ctx="GUI"), k("c", "c", ctx="UNIVERSAL"),
                k("d", "c", key="key.keyboard.j", ctx="IN_GAME"), k("e", "c", key="key.keyboard.j", ctx="GUI"),
                k("f", "c", unbound=True), k("g", "c", modifier="CONTROL", ctx="IN_GAME")]
        g = conflicts(keys)
        self.assertEqual(len(g), 1)
        self.assertEqual(sorted(g[0]["ids"]), ["a", "b", "c"])        # universal clashes with both; in game and gui do not clash alone

    def test_view_marks_conflicting_rows(self):
        v = view([k("a", "c"), k("b", "c")], MODS, {})
        self.assertTrue(all(r["conflict"] for r in v["rows"]))


if __name__ == "__main__":
    unittest.main()
