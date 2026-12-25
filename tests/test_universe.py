import tempfile
import unittest
from pathlib import Path
from app import Universe, MAX_AGENTS

class TestUniverse(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "world.db"
        self.world = Universe(self.db, start_worker=False)
    def tearDown(self):
        self.world.close()
        self.tmp.cleanup()
    def test_initial(self):
        s = self.world.snapshot()
        self.assertEqual((s["tick"], len(s["agents"]), s["phase"]), (0, 6, "Dawn"))
    def test_tick(self):
        self.assertEqual(self.world.tick(), 1)
        s = self.world.snapshot()
        self.assertEqual(s["tick"], 1)
        self.assertTrue(any(a["activity"] != "Observing" for a in s["agents"]))
    def test_controls(self):
        self.assertTrue(self.world.control("pause")["paused"])
        self.assertFalse(self.world.control("resume")["paused"])
        self.assertEqual(self.world.control("tick")["tick"], 1)
        with self.assertRaises(ValueError):
            self.world.control("bad")
    def test_restart(self):
        self.world.tick()
        self.world.add_agent("Solis", "Researcher")
        self.world.close()
        self.world = Universe(self.db, start_worker=False)
        s = self.world.snapshot()
        self.assertEqual(s["tick"], 1)
        self.assertEqual(len(s["agents"]), 7)
    def test_chat(self):
        agent = self.world.snapshot()["agents"][0]
        out = self.world.chat(agent["id"], "Hello")
        self.assertTrue(out["reply"])
        self.assertEqual(len(self.world.snapshot()["messages"]), 2)
    def test_validation(self):
        for name in ("", "!", "a", "x"*25, "script<script>"):
            with self.assertRaises(ValueError):
                self.world.add_agent(name)
        with self.assertRaises(ValueError):
            self.world.add_agent("Nova")
        with self.assertRaises(ValueError):
            self.world.chat(999, "Hello")
        with self.assertRaises(ValueError):
            self.world.chat(1, "")
        for i in range(MAX_AGENTS - 6):
            self.world.add_agent("Agent%02d" % i)
        with self.assertRaises(ValueError):
            self.world.add_agent("Extra")

if __name__ == "__main__":
    unittest.main()
