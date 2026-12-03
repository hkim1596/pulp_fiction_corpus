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

    def test_the_check_of_the_remedy(self):
        T = json.load(open(CRV.table_path()))
        feat = lambda aid: {"aid": aid, "title": "The Long Road", "author": "", "words": 9000, "narrative": 9.0, "in_contents": False, "page": 5, "head": "He rode in", "mid": "she said"}
        T["validation"] = {"seed": 20261203, "listed": [{"id": "sf1", "magazine": "Science Stories", "year": 1930, "backend": "2.15", "story_share": .05, "stories": 0, "feature": feat("sf1_a009")}],
                           "elsewhere": [{"id": "wt1", "magazine": "Weird Tales", "year": 1930, "backend": "2.15", "story_share": .8, "stories": 9, "feature": feat("wt1_a003")},
                                         {"id": "wt2", "magazine": "Weird Tales", "year": 1931, "backend": "2.6", "story_share": .8, "stories": 9, "feature": feat("wt2_a004")}]}
        T["retype_rule"] = {"words": 5000, "line": 6.0, "listed": {"records": 383, "words": 8500000, "issues": 202}, "elsewhere": {"records": 1200, "words": 20000000, "issues": 900}}
        T["selection"] = ["mb1", "mb2", "sf1", "sn1", "ar1", "ar2", "td1", "old1"]              # rd1 is not in the corpus
        json.dump(T, open(CRV.table_path(), "w"))
        CRV._CACHE.clear()
        a = CRV.review_page({"queue": ["assembly"], "view": ["check"]}, "sujin")
        for s in ("The check of a remedy", "would retype 383 records", "From the rest of the corpus: 2 shown", "/article/wt1_a003", "nine in ten"):
            self.assertIn(s, a)
        CRV.handle_post("sujin", self.form(action="reading", id="wt1", record="wt1_a003", reading="story"))
        CRV.handle_post("sujin", self.form(action="reading", id="wt2", record="wt2_a004", reading="article"))
        c = CRV.validation_counts(CRV.table()["validation"], CRV.readings())
        self.assertEqual((c["listed"], c["elsewhere"]), ((0, 0, 0, 0, 1), (2, 1, 0, 1, 2)))
        a = CRV.review_page({"queue": ["assembly"], "view": ["check"]}, "sujin")
        self.assertIn("1 stories (50%)", a)
        self.assertIn("From the rest of the corpus: 0 shown", a)
        out, _ = CRV.pending(CRV.table(), CRV.kinds(), CRV.set_aside()[0])
        self.assertEqual(sorted(out), ["mb1", "mb2"])                                           # the click on rd1 has nothing to apply

    def test_cause(self):
        self.assertEqual(CRV.cause(issue("x", "X", 0, 0, toc=None, entries=0, fwords=1000)), "no contents page found")
        self.assertEqual(CRV.cause(issue("x", "X", 0, 0, entries=0, fwords=1000)), "contents page found, no entries read")
        self.assertEqual(CRV.cause(issue("x", "X", 0, 0, fwords=1000)), "contents page found, no entry typed story")
        self.assertEqual(CRV.cause(issue("x", "X", 0, 0, toc_stories=3, fwords=1000)), "contents page with story entries, share still low")

    def test_wired_into_the_site(self):
        src = (ROOT / "webapp" / "app.py").read_text(encoding="utf-8")
        for s in ('APP_VERSION = "0.32.0"', "CRV.review_page(qs, self.user, render=self._page)", "CRV.handle_post(self.user, get)", "CRV.bind(globals())"):
            self.assertIn(s, src)
        self.assertNotIn('"Not a magazine?"', src)


class Table(unittest.TestCase):
    def test_selftest(self):
        self.assertTrue(KT.selftest())


if __name__ == "__main__":
    unittest.main()


class Apply(unittest.TestCase):
    """The apply step of 2 December 2026: an item comes back; conflicting clicks are held; the plan."""
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.sp = os.path.join(self.d, "set_aside.json")
        self.kp = os.path.join(self.d, "kinds.json")
        json.dump({"issues": [{"id": "argosy_1892", "class": "outside the period", "decided": "2026-10-26"},
                              {"id": "dup1", "class": "duplicate scan", "decided": "2026-11-04"},
                              {"id": "same_day", "class": "comic", "decided": "2026-10-29"}], "decisions": []}, open(self.sp, "w"))
        json.dump({"kinds": {"hbook": {"kind": "book"}}}, open(self.kp, "w"))
        self.log = [{"ts": "2026-10-29T20:49:36", "id": "argosy_1892", "decision": "magazine", "note": "returned to the corpus"},
                    {"ts": "2026-10-29T10:00:00", "id": "same_day", "decision": "magazine"},
                    {"ts": "2026-11-20T10:00:00", "id": "dup1", "decision": "magazine"},
                    {"ts": "2026-11-30T17:03:20", "id": "sci1", "decision": "not_fiction"}, {"ts": "2026-11-30T17:03:40", "id": "sci1", "decision": "assembly"},
                    {"ts": "2026-11-30T17:05:00", "id": "tat1", "decision": "not_fiction"}, {"ts": "2026-11-30T17:06:00", "id": "hbook", "decision": "outside"},
                    {"ts": "2026-11-30T17:07:00", "id": "vol1", "decision": "volume"},
                    {"ts": "2026-11-30T17:08:00", "id": "sci2", "decision": "not_fiction"}, {"ts": "2026-11-30T17:09:00", "id": "sci2", "decision": "assembly"},
                    {"ts": "2026-12-01T09:00:00", "id": "sci2", "decision": "magazine"}]

    def test_held_returned_and_plan(self):
        D = AK.latest(self.log)
        held = AK.held_conflicts(self.log)
        self.assertEqual(sorted(held), ["sci1"])                                   # sci2 was settled by a later kind
        kinds = {i: r["decision"] for i, r in D.items() if r["decision"] in AK.KINDS}
        reasons = {i: r["decision"] for i, r in D.items() if r["decision"] in AK.REASONS and i not in held}
        self.assertEqual(AK.returning(kinds, D, path=self.sp), (["argosy_1892"], ["same_day"]))      # never the duplicate scan
        P = AK.plan(kinds, reasons, {}, D, held, kinds_path=self.kp, set_aside_path=self.sp)
        self.assertEqual(P["set_aside"], {"hbook": "outside the period", "tat1": "not a fiction magazine"})
        self.assertEqual((P["returned"], P["kinds_added"], P["kinds_dropped"], P["held"]), (["argosy_1892"], {"vol1": "volume"}, ["hbook"], ["sci1"]))
        self.assertEqual(len(json.load(open(self.sp))["issues"]), 3)               # a plan changes nothing
        back = AK.write_returned(P["returned"], D, "Sujin Kang", "2026-12-02", path=self.sp)
        d = json.load(open(self.sp))
        self.assertEqual((back, [e["id"] for e in d["issues"]]), (["argosy_1892"], ["dup1", "same_day"]))
        r = d["returned"][0]
        self.assertEqual((r["id"], r["class"], r["returned"], r["kind"], r["return_note"]), ("argosy_1892", "outside the period", "2026-12-02", "magazine", "returned to the corpus"))
        self.assertEqual(d["decisions"][-1]["returned"], 1)
        self.assertEqual(AK.write_returned(["argosy_1892"], D, "Sujin Kang", "2026-12-02", path=self.sp), [])     # safe to run again


class TrueStory(unittest.TestCase):
    def test_the_reason_is_its_own_class(self):
        self.assertEqual(AK.REASONS["true_story"][0], "true-story magazine")
        self.assertIn("true_story", CRV.REASONS)
        self.assertIn("true_story", dict((v, l) for v, l, c in CRV.BUTTONS))
        d = tempfile.mkdtemp()
        sp = os.path.join(d, "sa.json")
        a, _ = AK.write_set_aside({"tdm1": "true_story"}, {}, {}, "Sujin Kang", "2026-12-02", path=sp)
        self.assertEqual(json.load(open(sp))["issues"][0]["class"], "true-story magazine")
        self.assertEqual(AK.latest([{"id": "tdm1", "decision": "true_story", "ts": "x"}])["tdm1"]["decision"], "true_story")
