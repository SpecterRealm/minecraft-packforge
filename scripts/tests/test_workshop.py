import importlib.util
import tempfile
import unittest
from pathlib import Path

SPEC = importlib.util.spec_from_file_location("workshop", Path(__file__).resolve().parents[1] / "workshop.py")
workshop = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(workshop)


class WorkshopTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.source = self.root / "source"
        (self.source / "minecraft/mods").mkdir(parents=True)
        (self.source / "minecraft/mods/a-1.jar").write_text("a")
        (self.source / "mmc-pack.json").write_text("{}")
        (self.source / "instance.cfg").write_text("[General]\nname=source\nPreLaunchCommand=sync\ntotalTimePlayed=9\n")
        self.own = self.root / "own.jar"
        self.own.write_text("o")
        self.manifest = self.root / "mods.toml"
        self.instance = self.root / "Workshop"

    def jars(self, on):
        self.manifest.write_text(f'[groups.a]\non = {str(on).lower()}\nmods = ["a-*.jar"]\n')
        return workshop.wanted(self.manifest, self.source, self.own)

    def test_a_group_turned_off_takes_its_jars_out_and_hand_added_ones_stay(self):
        workshop.create(self.instance, self.source)
        workshop.sync(self.instance, self.jars(True))
        (self.instance / "minecraft/mods/mine.jar").write_text("m")
        self.assertEqual(workshop.sync(self.instance, self.jars(False)), ([], ["a-1.jar"]))
        self.assertEqual(sorted(p.name for p in (self.instance / "minecraft/mods").iterdir()), ["mine.jar", "own.jar"])

    def test_the_new_instance_does_not_pull_the_source_pack(self):
        workshop.create(self.instance, self.source)
        cfg = (self.instance / "instance.cfg").read_text()
        self.assertIn("name=Pack Forge Workshop", cfg)
        self.assertNotIn("sync", cfg)
        self.assertNotIn("totalTimePlayed", cfg)

    def test_branding_marks_the_instance_for_the_start_screen(self):
        workshop.create(self.instance, self.source)
        workshop.brand(self.instance, self.root / "icons")
        self.assertIn("name=Pack Forge Workshop", (self.instance / "instance.cfg").read_text())
        self.assertTrue((self.instance / "minecraft/config/packforge/workshop").exists())
        self.assertTrue((self.root / "icons/packforge_workshop.png").exists())

    def test_automatic_capture_is_turned_off_and_other_settings_stay(self):
        workshop.create(self.instance, self.source)
        settings = self.instance / "minecraft/config/packforge.properties"
        settings.parent.mkdir(parents=True)
        settings.write_text("auto=all\ndelay=100\n")
        workshop.capture_off(self.instance / "minecraft")
        self.assertEqual(settings.read_text(), "delay=100\nauto=\n")

    def test_play_settings_go_back_on_every_run_and_other_options_stay(self):
        workshop.create(self.instance, self.source)
        options = self.instance / "minecraft/options.txt"
        options.parent.mkdir(parents=True, exist_ok=True)
        options.write_text("guiScale:4\nfov:0.5\n")
        fml = self.instance / "minecraft/config/fml.toml"
        fml.parent.mkdir(parents=True, exist_ok=True)
        fml.write_text("earlyWindowControl = true\nmaxThreads = -1\n")
        workshop.play_settings(self.instance, workshop.GUI_SCALE)
        self.assertIn("guiScale:2\nfov:0.5\n", options.read_text())
        self.assertIn("MinecraftWinWidth=1920", (self.instance / "instance.cfg").read_text())
        self.assertEqual(fml.read_text(), "earlyWindowControl = false\nmaxThreads = -1\n")
        workshop.play_settings(self.instance, 3)
        self.assertIn("guiScale:3\n", options.read_text())

    def test_starter_quests_do_not_overwrite_quests_made_in_the_game(self):
        game = self.instance / "minecraft"
        workshop.starter_quests(game)
        chapter = game / "config/ftbquests/quests/chapters/starting_out.snbt"
        chapter.write_text("mine")
        workshop.starter_quests(game)
        self.assertEqual(chapter.read_text(), "mine")

    def test_a_pattern_that_finds_nothing_stops(self):
        self.manifest.write_text('[groups.a]\non = true\nmods = ["b-*.jar"]\n')
        with self.assertRaises(ValueError):
            workshop.wanted(self.manifest, self.source, self.own)


if __name__ == "__main__":
    unittest.main()
