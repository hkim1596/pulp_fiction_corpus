"""The corpus review (site v0.31.0): the kind and the assembly mark are two answers; the earlier ASSEMBLY clicks read
as mark on + fiction magazine; what the page calls a kind is what scripts/apply_kinds.py reads; the reading sample of
long features; what waits to be applied; the table's line between narrative and not comes from the corpus."""
import json
import os
import sys
import tempfile
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "webapp"), str(ROOT / "scripts"), str(ROOT / "pipeline")]
import corpus_review_pages as CRV
import kind_review_table as KT
import apply_kinds as AK


def _esc(s):
    import html
    return html.escape(str(s), quote=True)


def issue(iid, mag, story, narr, year=1930, toc=3, entries=9, toc_stories=0, sample="A", fwords=9000):
    return {"id": iid, "magazine": mag, "year": year, "words": 50000, "stories": int(story * 10), "story_share": story,
            "feature_share": max(narr, 0.2), "ad_share": 0.1, "narrative_feature_share": narr, "backend": "2.15",
            "postprocessed": False, "toc_page": toc, "toc_entries": entries, "toc_stories": toc_stories, "long_features": 1,
            "features": [{"aid": iid + "_a001", "title": "The Star Road", "author": "", "words": fwords, "narrative": 9.0, "department": False,
                          "in_contents": True, "page": 5, "flags": [], "sample": sample, "head": "He rode into the valley at dusk", "mid": "she said"}]}


class Page(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.data = os.path.join(self.d, "data")
        CRV.bind({"DATA": self.data, "ROOT": self.d, "esc": _esc, "howto": lambda t: "<details>" + t + "</details>", "display_name": lambda u: u})
        CRV._CACHE.clear()
        os.makedirs(os.path.join(self.data, "corpus", "p52-2026-10-16"))
        os.makedirs(os.path.join(self.d, "config"))
        rows = [issue("mb1", "Motor Boating", 0.2, 0.02), issue("mb2", "Motor Boating", 0.3, 0.0, sample="B"), issue("sf1", "Science Stories", 0.05, 0.8),
                issue("sn1", "Sunday Novel", 0.0, 0.0, toc=None, entries=0, fwords=40000), issue("ar1", "Argosy", 0.9, 0.0), issue("ar2", "Argosy", 0.1, 0.7, toc_stories=4),
                issue("td1", "True Detective", 0.3, 0.1), issue("rd1", "Real Detective", 0.2, 0.1), issue("old1", "Ken", 0.1, 0.0)]
        titles = KT.build(rows)
        for t in titles:
            for r in t["rows"]:
                if r["features"][0]["sample"] == "B":
                    r["features"][0].pop("head"), r["features"][0].pop("mid")
        json.dump({"written": "2026-11-30T18:00:00", "titles_listed": len(titles), "titles_all": 9, "issues_listed": 8, "magazine_issues": 99,
                   "narrative_threshold": 6.5, "sample": {"seed": 20261130, "A": 7, "B": 1}, "titles": titles}, open(CRV.table_path(), "w"))
        json.dump({"issues": [{"id": "old1", "class": "not a fiction magazine"}], "decisions": [{"decided_by": "Sujin Kang", "decided": "2026-11-11", "added": 1,
                                                                                               "by_class": {"not a fiction magazine": 1}}]},
                  open(CRV.set_aside_path(), "w"))
        # the clicks of /review/fiction, as they stand in the log
        os.makedirs(os.path.dirname(CRV.kind_log()))
        with open(CRV.kind_log(), "w") as f:
            for ts, iid, d in (("2026-11-30T14:02:00", "mb1", "not_fiction"), ("2026-11-30T14:03:00", "sf1", "assembly"), ("2026-11-30T14:04:00", "sn1", "magazine"),
                               ("2026-11-30T14:05:00", "rd1", "not_fiction"), ("2026-11-30T14:06:00", "mb2", "not_fiction"), ("2026-11-30T14:07:00", "mb2", "assembly")):
                f.write(json.dumps({"ts": ts, "user": "sujin", "id": iid, "decision": d, "note": "", "page": "/review/fiction"}) + "\n")

    def form(self, **kw):
        return lambda k: kw.get(k)

    def test_the_earlier_clicks_read_as_kind_and_mark(self):
        K, F = CRV.kinds(), CRV.flags()
        self.assertEqual((K["sf1"]["decision"], K["sf1"].get("implied")), ("magazine", True))     # ASSEMBLY alone: it stays
        self.assertTrue(F["sf1"]["on"])
        self.assertEqual(K["mb2"]["decision"], "not_fiction")                                     # as apply_kinds reads it …
        self.assertEqual(AK.latest(AK.read_log(CRV.kind_log()))["mb2"]["decision"], "not_fiction")
        self.assertIn("mb2", CRV.conflicts())                                                     # … and step 3 says so
        self.assertNotIn("sf1", AK.latest(AK.read_log(CRV.kind_log())))                           # the apply step leaves it where it is

    def test_a_kind_and_a_mark_are_two_answers(self):
        CRV.handle_post("sujin", self.form(action="flag", id="sn1", on="1", note="the novel is one feature"))
        self.assertEqual(CRV.kinds()["sn1"]["decision"], "magazine")
        self.assertTrue(CRV.flags()["sn1"]["on"])
        CRV.handle_post("sujin", self.form(action="flag", id="sf1", on="0"))                      # the mark of the earlier page taken off
        self.assertFalse(CRV.flags()["sf1"]["on"])
        self.assertEqual(CRV.kinds()["sf1"]["decision"], "magazine")
        CRV.handle_post("sujin", self.form(action="kind", id="mb2", decision="magazine"))         # the conflict settled
        self.assertNotIn("mb2", CRV.conflicts())
        CRV.handle_post("sujin", self.form(action="kind", id="mb2", decision="bogus"))
        self.assertEqual(CRV.kinds()["mb2"]["decision"], "magazine")
        self.assertEqual(AK.latest(AK.read_log(CRV.kind_log()))["mb2"]["decision"], "magazine")
        page = CRV.review_page({"title": ["Sunday Novel"]}, "sujin")
        for s in ("FICTION MAGAZINE", "BOOK", "take the mark off", "one record holds most of the issue", "/article/sn1_a001"):
            self.assertIn(s, page)
        self.assertNotIn("<button", CRV.review_page({"title": ["Sunday Novel"]}, "guest"))

    def test_title_click_only_the_undecided(self):
        CRV.handle_post("sujin", self.form(action="kind", title="Science Stories", decision="?", scope="undecided"))
        self.assertEqual(CRV.kinds()["sf1"]["decision"], "?")                                     # an implied kind counts as undecided
        CRV.handle_post("sujin", self.form(action="kind", title="Motor Boating", decision="magazine", scope="undecided"))
        self.assertEqual(CRV.kinds()["mb1"]["decision"], "not_fiction")
        self.assertIn("[by title: Science Stories]", CRV.kinds()["sf1"]["note"])

    def test_queues(self):
        page = CRV.review_page({}, "sujin")                                                       # step 1: the undecided titles
        self.assertIn("True Detective", page)
        self.assertNotIn("Science Stories</a>", page.split("<table>")[1])                         # decided (implied): not in the undecided view
        self.assertNotIn(">Ken<", page)                                                           # set aside in the corpus already
        self.assertNotIn(">Argosy<", page.split("<table>")[1])                                    # a fiction title: its low issue is in step 2
        T, K, (SA, _) = CRV.table(), CRV.kinds(), CRV.set_aside()
        pop = {r["id"] for r in CRV.population(T, K, SA)}
        self.assertEqual(pop, {"sf1", "sn1", "ar2", "td1"})                                       # what stays; mb1, mb2, rd1 leave, old1 has left
        a = CRV.review_page({"queue": ["assembly"]}, "sujin")
        for s in ("The Star Road", "He rode into the valley at dusk", "TRUE STORY", "kept unread", "no contents page found" if False else "contents page"):
            self.assertIn(s, a)
        CRV.handle_post("sujin", self.form(action="reading", id="sf1", record="sf1_a001", reading="story"))
        CRV.handle_post("sujin", self.form(action="reading", id="sf1", record="sf1_a001", reading="bogus"))
        self.assertEqual(CRV.readings()[("sf1", "sf1_a001")]["reading"], "story")
        a = CRV.review_page({"queue": ["assembly"]}, "sujin")
        self.assertIn("1 of 4 read", a)
        self.assertNotIn("/article/sf1_a001", a)                                                  # read: gone from the unread view
        self.assertIn("/article/sf1_a001", CRV.review_page({"queue": ["assembly"], "view": ["sample_all"]}, "sujin"))
        self.assertIn("1 of 1 read are stories", a)                                               # 9.0 is above the line 6.5
        self.assertIn("take the mark off", CRV.review_page({"queue": ["assembly"], "view": ["issues"]}, "sujin"))
        out, back = CRV.pending(T, K, SA)
        self.assertEqual((out, back), ({"mb1": "not_fiction", "mb2": "not_fiction", "rd1": "not_fiction"}, []))
        p3 = CRV.review_page({"queue": ["apply"]}, "sujin")
        for s in ("3 item(s) to set aside", "Motor Boating", "true-crime titles", "Marked ASSEMBLY after a reason to leave"):
            self.assertIn(s, p3)
        self.assertIn("2026-11-11", CRV.review_page({"queue": ["applied"]}, "sujin"))

    def test_cause(self):
        self.assertEqual(CRV.cause(issue("x", "X", 0, 0, toc=None, entries=0, fwords=1000)), "no contents page found")
        self.assertEqual(CRV.cause(issue("x", "X", 0, 0, entries=0, fwords=1000)), "contents page found, no entries read")
        self.assertEqual(CRV.cause(issue("x", "X", 0, 0, fwords=1000)), "contents page found, no entry typed story")
        self.assertEqual(CRV.cause(issue("x", "X", 0, 0, toc_stories=3, fwords=1000)), "contents page with story entries, share still low")

    def test_wired_into_the_site(self):
        src = (ROOT / "webapp" / "app.py").read_text(encoding="utf-8")
        for s in ('APP_VERSION = "0.31.0"', "CRV.review_page(qs, self.user, render=self._page)", "CRV.handle_post(self.user, get)", "CRV.bind(globals())"):
            self.assertIn(s, src)
        self.assertNotIn('"Not a magazine?"', src)


class Table(unittest.TestCase):
    def test_selftest(self):
        self.assertTrue(KT.selftest())


if __name__ == "__main__":
    unittest.main()
