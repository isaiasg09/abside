"""Folder sizes for the treemap: only the list of files is read, and a link inside is never followed."""
import unittest
from core import disk, scan
from tests.helpers import *

class Sizes(Case):
    def test_bytes_and_a_link_inside(self):
        d = self.s.skills / "cro"; before = scan.sizes(self.cfg)["cro"]; self.assertEqual(sum(p.stat().st_size for p in d.rglob("*") if p.is_file()), before)
        (d / "deep/er").mkdir(parents=True); (d / "deep/er/x.bin").write_bytes(b"x" * 1000); self.assertEqual(before + 1000, scan.sizes(self.cfg)["cro"]); self.assertEqual(set(scan.skills(self.cfg)), set(scan.sizes(self.cfg)))
        disk.make_junction(d / "out", self.s.backups); self.assertIsNone(scan.sizes(self.cfg)["cro"])

if __name__ == "__main__": unittest.main()
