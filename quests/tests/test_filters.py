import unittest

from quests.filters import read

TAGS = {"exmachinis:sieves": {"exdeorum:oak_sieve", "exdeorum:fir_sieve"}}
members = lambda t: TAGS.get(t, set())


class FilterTests(unittest.TestCase):
    def test_a_named_item_is_asked_for(self):
        self.assertEqual(read("item(sophisticatedstorage:chest)", members), (["sophisticatedstorage:chest"], {"sophisticatedstorage:chest"}))

    def test_a_tag_shows_every_member_and_asks_for_none(self):
        self.assertEqual(read("ftbfiltersystem:item_tag(exmachinis:sieves)", members), ([], TAGS["exmachinis:sieves"]))

    def test_or_shows_each_and_unknown_forms_give_nothing(self):
        self.assertEqual(read("or(item(a:b),item(c:d))", members), ([], {"a:b", "c:d"}))   # any of: shows both
        self.assertEqual(read("durability(>1)", members), ([], set()))                       # can't tell
        self.assertEqual(read(None, members), ([], set()))


from quests import filters as F

MODS = {"create": {"create:shaft", "create:cogwheel"}}
mods = lambda m: MODS.get(m, set())


class FilterTreeTests(unittest.TestCase):
    def test_each_form_reads_says_and_writes_back(self):
        cases = {
            "item(minecraft:stick)": "Stick",
            "ftbfiltersystem:item_tag(exmachinis:sieves)": "any item tagged #exmachinis:sieves",
            "mod(create)": "any item from create",
            "or(item(minecraft:stick),mod(create))": "Stick or any item from create",
            "and(mod(create),not(item(create:shaft)))": "(any item from create and not create:shaft)",
            "only_one(item(a:b),item(c:d))": "exactly one of a:b, c:d",
            "block()": "any placeable block",
            "durability(>=10)": "durability >=10",
            "food_value(4)": "food value 4",
            "stack_size(>1)": "a stack of >1",
            "max_stack_size(1)": "an item that stacks to 1",
            "component({foo:1b})": "an item with data {foo:1b}",
            "custom(my_check)": "whatever the script decides (my_check)",
        }
        name = {"minecraft:stick": "Stick"}.get
        for src, words in cases.items():
            n = F.parse(src)
            self.assertEqual(F.say(n, lambda i: name(i) or i), words, src)
            self.assertEqual(F.parse(F.text(n)), n, src)

    def test_what_it_accepts(self):
        self.assertEqual(F.accepts(F.parse("or(item(a:b),ftbfiltersystem:item_tag(exmachinis:sieves))"), members, mods),
                         {"a:b"} | TAGS["exmachinis:sieves"])
        self.assertEqual(F.accepts(F.parse("and(mod(create),not(item(create:shaft)))"), members, mods), {"create:cogwheel"})
        self.assertIsNone(F.accepts(F.parse("or(item(a:b),durability(>1))"), members, mods))   # can't tell

    def test_text_it_cant_read_is_kept(self):
        self.assertEqual(F.parse("or(item(a:b)"), {"form": "expression", "arg": "or(item(a:b)"})
        self.assertEqual(F.text(F.parse("or(item(a:b)")), "or(item(a:b)")
