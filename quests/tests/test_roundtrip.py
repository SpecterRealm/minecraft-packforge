"""Every quest in the local workspaces' quest books writes back with the same data (numbers keep their type).
Skips when no workspace has a quest book (they are not in git)."""
import unittest
from pathlib import Path

from quests import cleanup, snbt

ROOT = Path(__file__).resolve().parents[2] / "workspace"
FILES = sorted(ROOT.glob("*/quests/chapters/*.snbt"))


@unittest.skipUnless(FILES, "no local quest books")
class RoundTripTests(unittest.TestCase):
    def test_every_quest_writes_back_the_same(self):
        n = 0
        for f in FILES:
            t = f.read_text(encoding="utf-8")
            for qid, s, e in cleanup._quests(t)[1]:
                typed = snbt.loads(t[s:e], typed=True)
                self.assertEqual(snbt.loads(snbt.dumps(typed, 2), typed=True), typed, f"{f.name} {qid}")
                n += 1
        self.assertGreater(n, 0)
