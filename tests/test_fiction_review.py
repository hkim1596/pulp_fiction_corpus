"""The fiction-magazine review (site v0.30.0): the table's suggestions keep "not a fiction magazine" apart from "the
assembly read the stories as features"; a click on a title writes one line per listed issue to the shared log, which
scripts/apply_kinds.py reads ("assembly" it does not); the page is in the workroom row."""
import json
import os
import sys
import tempfile
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "webapp"), str(ROOT / "scripts"), str(ROOT / "pipeline")]
import fiction_review_pages as FR
import kind_review_table as KT
import apply_kinds as AK


def _esc(s):
    import html
    return html.escape(str(s), quote=True)


def issue(iid, mag, story, narr, feat=None, year=1930):
    return {"id": iid, "magazine": mag, "year": year, "words": 50000, "stories": int(story * 10), "story_share": story,
            "feature_share": feat if feat is not None else max(narr, 0.2), "ad_share": 0.1, "narrative_feature_share": narr, "backend": "2.15",
            "postprocessed": False, "toc_page": 3, "toc_entries": 9, "toc_stories": 0, "long_features": 2,
            "features": [{"title": "The Star Road", "author": "", "words": 9000, "narrative": 30.0, "department": False, "in_contents": True, "page": 5, "flags": []}]}


class Table(unittest.TestCase):
    def test_selftest(self):
        self.assertTrue(KT.selftest())

    def test_build_and_suggest(self):
        rows = [issue("sf1", "Science Stories", 0.05, 0.80), issue("mb1", "Motor Boating", 0.20, 0.02), issue("am1", "The American Magazine", 0.40, 0.03),
                issue("ar1", "Argosy", 0.90, 0.0), issue("ar2", "Argosy", 0.10, 0.70), issue("bb1", "Blue Book", 0.9, 0.0)]
        t = {x["title"]: x for x in KT.build(rows)}
        self.assertEqual(t["Science Stories"]["suggestion"], "assembly")
        self.assertEqual(t["Motor Boating"]["suggestion"], "not fiction?")
        self.assertEqual(t["The American Magazine"]["suggestion"], "mixed")
        self.assertEqual((t["Argosy"]["show"], [r["id"] for r in t["Argosy"]["rows"]]), ("low issues", ["ar2"]))   # only the low issue is shown
        self.assertNotIn("Blue Book", t)


class Page(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        FR.bind({"DATA": self.d, "esc": _esc, "howto": lambda t: "<details>" + t + "</details>", "display_name": lambda u: u})
        FR._CACHE.update(table=(None, None), log=(None, None))
        os.makedirs(os.path.join(self.d, "corpus", "p52-2026-10-16"))
        rows = [issue("mb1", "Motor Boating", 0.2, 0.02), issue("mb2", "Motor Boating", 0.3, 0.0), issue("sf1", "Science Stories", 0.05, 0.8)]
        titles = KT.build(rows)
        json.dump({"written": "2026-11-30T14:00:00", "titles_listed": len(titles), "titles_all": 9, "issues_listed": 3, "magazine_issues": 99,
                   "by_suggestion": {"not fiction?": 1, "assembly": 1}, "narrative_threshold": 12.0, "titles": titles}, open(FR.table_path(), "w"))

    def form(self, **kw):
        return lambda k: kw.get(k)

    def test_list_and_title_pages(self):
        html = FR.review_page({}, "sujin")
        self.assertIn("Motor Boating", html)
        self.assertNotIn("Science Stories", html)                       # the default view is the "not fiction?" titles
        self.assertIn("Science Stories", FR.review_page({"suggestion": ["assembly"]}, "sujin"))
        page = FR.review_page({"title": ["Motor Boating"]}, "sujin")
        for s in ("mb1", "mb2", "NOT FICTION", "ASSEMBLY", "The Star Road", "contents page p.3"):
            self.assertIn(s, page)
        self.assertNotIn("<button", FR.review_page({"title": ["Motor Boating"]}, "guest"))

    def test_title_click_writes_a_line_per_issue_and_apply_kinds_reads_them(self):
        FR.handle_post("sujin", self.form(title="Motor Boating", decision="not_fiction", back="/review/fiction"))
        FR.handle_post("sujin", self.form(id="mb2", decision="magazine", note="has serials", back="/review/fiction"))
        FR.handle_post("sujin", self.form(title="Science Stories", decision="assembly", back="/review/fiction"))
        FR.handle_post("sujin", self.form(title="Motor Boating", decision="bogus"))
        D = FR.decisions()
        self.assertEqual({k: v["decision"] for k, v in D.items()}, {"mb1": "not_fiction", "mb2": "magazine", "sf1": "assembly"})
        self.assertIn("[by title: Motor Boating]", D["mb1"]["note"])
        latest = AK.latest(AK.read_log(FR.log_path()))                  # what the apply step sees
        self.assertEqual({k: v["decision"] for k, v in latest.items()}, {"mb1": "not_fiction", "mb2": "magazine"})   # "assembly" changes nothing
        self.assertIn("not_fiction", AK.REASONS)
        # only the undecided of a title
        FR.handle_post("sujin", self.form(title="Motor Boating", decision="?", scope="undecided"))
        self.assertEqual(FR.decisions()["mb1"]["decision"], "not_fiction")
        page = FR.review_page({"title": ["Motor Boating"]}, "sujin")
        self.assertIn("not a fiction magazine", page)

    def test_wired_into_the_site(self):
        src = (ROOT / "webapp" / "app.py").read_text(encoding="utf-8")
        self.assertNotIn('("/review/fiction", "Fiction magazine?")', src)      # since v0.31.0 the corpus review holds it
        self.assertIn('("/review/corpus", "Corpus review")', src)
        self.assertIn("FR.handle_post(self.user, get)", src)


if __name__ == "__main__":
    unittest.main()
