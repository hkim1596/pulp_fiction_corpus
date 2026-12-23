"""scripts/issue_duplicates.py (23 December 2026): issues the corpus holds twice, found from the issues' whole texts —
the classes of a pair, the scan that is kept, a partial overlap counted and not listed, and --apply adding only the
confirmed decisions."""
import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import issue_duplicates as ID


class IssueDuplicates(unittest.TestCase):
    def test_selftest(self):
        self.assertTrue(ID.selftest())

    def test_classes(self):
        base = dict(runs_a=50000, runs_b=50000, share_of_a=0.99, share_of_b=0.99, magazine_a="Avon Fantasy Reader", magazine_b="Avon Fantasy Reader")
        self.assertEqual(ID.classify(dict(base, date_a="1950", date_b=None))[0], "B")
        self.assertEqual(ID.classify(dict(base, date_a="1954", date_b="1954"))[0], "B")
        self.assertEqual(ID.classify(dict(base, date_a="1950-03", date_b="1951-07"))[0], "C")
        self.assertEqual(ID.classify(dict(base, date_a="1950", date_b="1950", magazine_b="Avon Fantasy Reader British Ed."))[0], "A")
        both = dict(base, magazine_a="Tops In Science Fiction British Ed.", magazine_b="Tops in Science Fiction (British edition)")
        self.assertEqual(ID.classify(dict(both, date_a="1954", date_b="1954"))[0], "B")       # two scans of the edition itself
        self.assertEqual(ID.classify(dict(base, date_a="1950", date_b="1950", magazine_b="Avon Fantasy Reader 17 Cape 1736"))[0], "B")
        self.assertEqual(ID.classify(dict(base, date_a="1940-01", date_b=None, magazine_a="Unknown", magazine_b="Unknown Worlds"))[0], "B")
        self.assertEqual(ID.classify(dict(base, date_a="1950", date_b="1942", magazine_b="Another Title"))[0], "T")
        self.assertEqual(ID.classify(dict(base, date_a="1950", date_b="1950", runs_b=15000, share_of_a=0.29, share_of_b=0.97))[0], "P")
        self.assertEqual(ID.classify(dict(base, date_a="1950", date_b="1936", share_of_a=0.6, share_of_b=0.55))[0], "E")

    def test_names(self):
        self.assertEqual(ID.norm_name("True Confessions magazine 1951_02FEB"), ID.norm_name("True Confessions"))
        self.assertNotEqual(ID.norm_name("Real Western"), ID.norm_name("Real Western Romances"))


if __name__ == "__main__":
    unittest.main()
