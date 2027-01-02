"""Windows regression tests using synthetic books only."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import finalize as f


class FinalizeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name).resolve()
        base, vault = root / "PDFtoMD", root / "vault"
        self.archive = base / f.DONE
        self.archive.mkdir(parents=True)
        vault.mkdir()
        settings = patch.multiple(f, CONFIG=root / "test.json", BASE=base, VAULT=vault)
        settings.start()
        self.addCleanup(settings.stop)
        self.src = base / "《시험 [1]》"
        self.dst = vault / self.src.name
        self.saved = self.archive / self.src.name
        self.src.mkdir()
        self.note = "001_본문.md"
        (self.src / self.note).write_bytes(b"abc")
        (self.src / "book.pdf").write_bytes(b"PDF")
        (self.src / ".pdftomd").mkdir()
        (self.src / ".pdftomd/log").write_bytes(b"log")

    def test_discover_select_readonly(self):
        base = self.src.parent
        for name in ("A", "B", "C", ".pdftomd-temp", f.DONE):
            folder = base / name
            folder.mkdir(exist_ok=True)
            (folder / self.note).write_bytes(b"text")
        (base / "A/assets").mkdir()
        (base / "A/assets/file").write_bytes(b"pic")
        (base / "raw").mkdir()
        (base / "invalid").mkdir()
        (base / "invalid/002_gap.md").write_bytes(b"text")
        before = f.snapshot(base)
        rows, held, key = f.discover()
        self.assertEqual(len(rows), 4)
        self.assertEqual(len(held), 1)
        self.assertEqual(rows[0][2], 1)
        self.assertEqual(len(f.selection(rows, "전체", key, key)), 4)
        self.assertEqual(f.selection(rows, "1, 2-3, 2", key, key), ["A", "B", "C"])
        for q in ("0", "5", "2-1", ""):
            with self.assertRaises(ValueError):
                f.selection(rows, q, key, key)
        self.assertEqual(before, f.snapshot(base))
        (self.archive / "A").mkdir()
        new, held, changed = f.discover()
        self.assertEqual(len(held), 2)
        with self.assertRaises(ValueError):
            f.selection(new, "1", key, changed)

    def test_discovery_existing(self):
        self.assertEqual(f.discover()[0][0][-1], "노트만 복사")
        self.dst.mkdir()
        note = self.dst / self.note
        note.write_bytes(b"abc")
        self.assertEqual(f.discover()[0][0][-1], "동일 · 이동만")
        note.write_bytes(b"xyz")
        self.assertIn("불일치", f.discover()[0][0][-1])


    def run_plan(self, prefer=None):
        token = f.finalize(self.src, prefer=prefer)
        self.assertTrue(token)
        f.finalize(self.src, token, prefer=prefer)
        self.assertFalse(self.src.exists())
        self.assertEqual(f.content(f.snapshot(self.saved)), f.content(f.snapshot(self.dst)))
        self.assertEqual((self.saved / "book.pdf").read_bytes(), b"PDF")
        self.assertEqual((self.saved / ".pdftomd/log").read_bytes(), b"log")
        self.assertFalse((self.dst / "book.pdf").exists())

    def conflict(self):
        self.dst.mkdir()
        (self.dst / self.note).write_bytes(b"xyz")
        (self.dst / "002_추가.md").write_bytes(b"second")
        (self.dst / "local.txt").write_bytes(b"local")
        (self.dst / "assets/empty").mkdir(parents=True)
        (self.dst / "assets/p.png").write_bytes(b"png")

    def test_notes_only(self):
        self.run_plan()
        self.assertEqual(list(self.dst.iterdir()), [self.dst / self.note])

    def test_equal_no_copy(self):
        self.dst.mkdir()
        for folder in (self.src, self.dst):
            (folder / self.note).write_bytes(b"abc")
            (folder / "assets").mkdir()
            (folder / "assets/a").write_bytes(b"a")
        with patch.object(f, "replace_tree", side_effect=AssertionError):
            self.run_plan()
        self.assertEqual(list(self.archive.iterdir()), [self.saved])

    def test_pdf_priority(self):
        self.conflict()
        original = f.snapshot(self.dst)
        self.assertIsNone(f.finalize(self.src))
        self.assertEqual(f.snapshot(self.dst), original)
        self.assertEqual(list(self.archive.iterdir()), [])
        self.run_plan("pdf")
        self.check_backup(original, b"abc")
        self.assertFalse((self.dst / "assets").exists())

    def test_obsidian_priority(self):
        self.conflict()
        original = f.snapshot(self.src)
        self.run_plan("obsidian")
        self.check_backup(original, b"xyz")
        self.assertTrue((self.saved / "assets/empty").is_dir())
        self.assertFalse((self.saved / "local.txt").exists())

    def check_backup(self, original, expected):
        backups = list(self.archive.glob(".pdftomd-backup-*"))
        self.assertEqual(len(backups), 1)
        self.assertEqual(f.snapshot(backups[0] / self.src.name), original)
        self.assertEqual((self.dst / self.note).read_bytes(), expected)
        self.assertEqual((self.dst / "local.txt").read_bytes(), b"local")

    def test_stale_approval(self):
        self.conflict()
        token = f.finalize(self.src, prefer="pdf")
        with self.assertRaises(ValueError):
            f.finalize(self.src, token, prefer="obsidian")
        (self.dst / self.note).write_bytes(b"123")
        with self.assertRaises(ValueError):
            f.finalize(self.src, token, prefer="pdf")
        self.assertEqual(list(self.archive.iterdir()), [])

    def test_failed_swap_restores_target(self):
        self.conflict()
        original = f.snapshot(self.dst)
        rename = Path.rename

        def fail_stage(path, target):
            if path.name.startswith(".pdftomd-"):
                raise OSError("simulated rename failure")
            return rename(path, target)

        with patch.object(Path, "rename", fail_stage), self.assertRaises(OSError):
            self.run_plan("pdf")
        self.assertEqual(f.snapshot(self.dst), original)
        self.assertTrue(self.src.exists())
        self.assertFalse(self.saved.exists())


if __name__ == "__main__":
    unittest.main()
