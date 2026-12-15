import unittest

from configs import guess_mod, parse_toml

TOML = '''
#.
#Number of ticks between cycles
# Default: 20
# Range: > 0
tickRate = 40

[common]
	#stress * rpm
	# Default: 8
	generatorStress = 8
	#Allowed Values: A, B
	mode = "B"
	[common.generators]
		# Default: true
		basaltEnabled = true
		noDefault = 3
'''


class ConfigTests(unittest.TestCase):
    def setUp(self):
        self.rows = {(r["section"], r["key"]): r for r in parse_toml(TOML)}

    def test_values_defaults_ranges_and_comments(self):
        r = self.rows[("", "tickRate")]
        self.assertEqual((r["value"], r["default"], r["range"], r["comment"]), (40, "20", "> 0", "Number of ticks between cycles"))
        self.assertTrue(r["changed"])

    def test_unchanged_and_sections(self):
        self.assertFalse(self.rows[("common", "generatorStress")]["changed"])
        self.assertTrue(self.rows[("common.generators", "basaltEnabled")]["value"] is True)
        self.assertFalse(self.rows[("common.generators", "basaltEnabled")]["changed"])
        self.assertIsNone(self.rows[("common.generators", "noDefault")]["default"])
        self.assertFalse(self.rows[("common.generators", "noDefault")]["changed"])       # no default known: not called changed

    def test_allowed_values_count_as_range(self):
        self.assertEqual(self.rows[("common", "mode")]["range"], "A, B")

    def test_mod_guess_from_file_name(self):
        ids = {"createcobblestone", "irons_spellbooks", "ae2"}
        self.assertEqual(guess_mod("config/createcobblestone-common.toml", ids), "createcobblestone")
        self.assertEqual(guess_mod("config/irons_spellbooks-server.toml", ids), "irons_spellbooks")
        self.assertEqual(guess_mod("config/ae2/common.toml", ids), "common")           # unknown stays as the file name


if __name__ == "__main__":
    unittest.main()
