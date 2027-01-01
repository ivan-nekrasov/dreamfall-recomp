"""tools/recomp/build_id.py: what makes a built game library stale."""

from pathlib import Path
import shutil
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools/recomp"))
import build_id  # noqa: E402


class BuildIdTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.game = Path(self.temporary.name) / "game"
        shutil.copytree(ROOT / "games/stub", self.game)
        (self.game / "manifest").mkdir()
        (self.game / "manifest/a.tsv").write_text("entry\tranges\n")

    def ids(self):
        return build_id.translation_id(self.game), build_id.build_id(self.game)

    def edit(self, name, old, new):
        path = self.game / name
        text = path.read_text()
        self.assertIn(old, text)
        path.write_text(text.replace(old, new, 1))

    def test_ids_are_stable_and_independent_of_the_directory(self):
        before = self.ids()
        self.assertEqual(before, self.ids())
        self.game = self.game.rename(self.game.with_name("moved"))
        self.assertEqual(before, self.ids())

    def test_presentation_and_comments_keep_the_build(self):
        before = self.ids()
        self.edit("game.toml", "Stub Game", "Another Title")
        with (self.game / "game.toml").open("a") as fh:
            fh.write("\n# a remark\n")
        self.assertEqual(before, self.ids())

    def test_code_inputs_change_both_ids(self):
        for name, old, new in (("game.toml", "0x00401000", "0x00401010"),
                               ("manifest/a.tsv", "entry", "entries")):
            before = self.ids()
            self.edit(name, old, new)
            after = self.ids()
            self.assertNotEqual(before[0], after[0], name)
            self.assertNotEqual(before[1], after[1], name)

    def test_a_runtime_header_changes_only_the_build(self):
        kit = Path(self.temporary.name) / "kit"
        for name in build_id.TRANSLATOR + build_id.ABI:
            (kit / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(ROOT / name, kit / name)
        original = build_id.KIT
        self.addCleanup(setattr, build_id, "KIT", original)
        build_id.KIT = kit
        before = self.ids()
        with (kit / "runtime/x86.h").open("a") as fh:
            fh.write("/* changed */\n")
        after = self.ids()
        self.assertEqual(before[0], after[0])
        self.assertNotEqual(before[1], after[1])


if __name__ == "__main__":
    unittest.main()
