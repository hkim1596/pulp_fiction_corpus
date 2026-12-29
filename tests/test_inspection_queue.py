"""The inspection queue's builder (scripts/build_inspection_queue.py, 27 December 2026): the blocks and their order,
the counts checked against the candidate, an issue and a record in the queue once, the records' places in the release
files, and nothing written outside data/review/inspection/."""
import csv
import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "pipeline")]
import build_inspection_queue as B

COLS = ["id", "ia_identifier", "magazine", "cover_date", "cover_date_source", "cover_date_archive", "year", "decade", "genre", "format", "status", "set_aside_class", "kind",
        "presented_as_true", "rules_version", "paratext_postprocess", "contents_reading", "corrected_by_people", "pages", "empty_pages", "ocr_status", "pages_lost_at_source",
        "records", "words", "story_records", "story_words", "story_share", "story_likely_records", "story_likely_words", "merge_suspect_records", "read_records", "needs_look",
        "verified"]
STORY = ("He rode into the valley at dusk and saw the lights of the ranch. " * 12).strip()
AD = "SEND NO MONEY! Mail the coupon today to Dept. 44-B for your FREE booklet. Only $1.98 postpaid, money back guarantee if not satisfied."


def rec(iid, n, typ="story", title=None, words=600, pages=(5, 6), text=None, **kw):
    text = text if text is not None else " ".join(["word"] * words)
    r = {"story_id": f"{iid}_a{n:03d}", "issue": iid, "kind": "magazine", "type": typ, "title": title or f"Piece {n}", "author": "A. Writer", "n_words": len(text.split()),
         "pages": list(range(pages[0], pages[1] + 1)), "fragments": [f"{p}:0" for p in range(pages[0], pages[1] + 1)], "text": text,
         "text_sha1": hashlib.sha1(text.encode()).hexdigest(), "corpus": "story-level" if typ == "story" and len(text.split()) >= 50 else "parallel", "status": "auto",
         "flags": [], "needs_look": False, "serial": None, "ocr_quality": 0.97, "story_likely": False, "merge_suspect": False, "contents_inside": [], "reader_type": None}
    r.update(kw)
    return r


class Fixture(unittest.TestCase):
    """A release of a dozen issues in a temporary project folder."""

    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.rel = os.path.join(self.root, "data", "release", "1.0rc-2026-12-27t")
        os.makedirs(self.rel)
        self.issues, self.records = [], []

        def issue(iid, mag, date, decade, toc=True, ocr="complete", lost="", recs=()):
            st = [r for r in recs if r["type"] == "story" and r["n_words"] >= 50]
            self.issues.append({"id": iid, "ia_identifier": "IA_" + iid, "magazine": mag, "cover_date": date, "decade": decade, "status": "in the corpus", "kind": "magazine",
                                "rules_version": "2.15", "contents_reading": str(toc), "pages": "40", "ocr_status": ocr, "pages_lost_at_source": lost, "records": str(len(recs)),
                                "words": str(sum(r["n_words"] for r in recs)), "story_records": str(len(st)), "story_words": str(sum(r["n_words"] for r in st)),
                                "story_likely_records": str(sum(1 for r in recs if r.get("story_likely"))), "merge_suspect_records": str(sum(1 for r in recs if r.get("merge_suspect")))})
            self.records += list(recs)

        # block A: three issues without a story record; the two named ones go first whatever their date
        issue("zz_1925_01", "Complete Story", "1925-01", "1920s", recs=[rec("zz_1925_01", 1, "feature", words=6000, story_likely=True, narrative_per100=9.0), rec("zz_1925_01", 2, "ad", words=80)])
        issue("argosy_1897_09_oundvolume", "Argosy", "1897-09", "1890s", toc=False,
              recs=[rec("argosy_1897_09_oundvolume", 1, "feature", words=9000, story_likely=True), rec("argosy_1897_09_oundvolume", 2, "feature", words=7000, story_likely=True)])
        issue("argosy_1897_06_oundvolume", "Argosy", "1897-06", "1890s", toc=False, recs=[rec("argosy_1897_06_oundvolume", 1, "feature", words=8000, story_likely=True)])
        # block C: early, no contents reading
        issue("black_cat_1899_05", "The Black Cat", "1899-05", "1890s", toc=False, recs=[rec("black_cat_1899_05", 1), rec("black_cat_1899_05", 2, text=STORY + "\n\n" + AD + "\n\n" + AD)])
        issue("black_cat_1905_02", "The Black Cat", "1905-02", "1900s", toc=False, recs=[rec("black_cat_1905_02", 1)])
        issue("popular_1911_03", "Popular", "1911-03", "1910s", toc=False, recs=[rec("popular_1911_03", 1)])            # the 1910s are not in block C
        # block B
        issue("adv_1930_01", "Adventure", "1930-01", "1930s", recs=[rec("adv_1930_01", 1, title="The River", pages=(5, 9)),            # the contents page lists a story no record begins
                                                                     rec("adv_1930_01", 2, "feature", title="Camp-Fire", pages=(20, 30))])
        issue("adv_1930_02", "Adventure", "1930-02", "1930s", recs=[rec("adv_1930_02", 1, title="Long One", words=9000, pages=(5, 40), merge_suspect=True,
                                                                         contents_inside=[{"title": "Hidden Story", "type": "story", "scan": 22, "confidence": 0.9}]),
                                                                     rec("adv_1930_02", 2, text=STORY + "\n\n" + AD)])
        issue("wt_1934_05", "Weird Tales", "1934-05", "1930s", recs=[rec("wt_1934_05", 1), rec("wt_1934_05", 2, words=20), rec("wt_1934_05", 3, words=10), rec("wt_1934_05", 4, words=30)])
        issue("wt_1934_06", "Weird Tales", "1934-06", "1930s", recs=[rec("wt_1934_06", 1, "feature", words=7000, story_likely=True), rec("wt_1934_06", 2, words=12),
                                                                    rec("wt_1934_06", 3, text=STORY + "\n\n" + AD + "\n\n" + AD + "\n\n" + AD)])
        issue("ast_1938_07", "Astounding", "1938-07", "1930s", recs=[rec("ast_1938_07", 1, "feature", words=6500, story_likely=True, reader_type="story"),           # read already
                                                                     rec("ast_1938_07", 2, words=900, serial={"part_n": 2, "part_total": 3, "prev": None, "next": None}),
                                                                     rec("ast_1938_07", 3, words=900, serial={"part_n": 1, "part_total": 2, "prev": None, "next": "ast_1938_08_a001"}),
                                                                     rec("ast_1938_07", 4, words=400, ocr_quality=0.71), rec("ast_1938_07", 5, words=100, ocr_quality=0.5)])
        issue("bed_1930_01", "Bedtime Tales", "1930-01", "1930s", ocr="recognition_incomplete", recs=[rec("bed_1930_01", 1)])
        issue("ow_1950_01", "Other Worlds", "1950-01", "1950s", lost="1", recs=[rec("ow_1950_01", 1)])
        self.set_aside = {"id": "gone_1930", "magazine": "Gone", "status": "set aside", "kind": ""}
        self.toc = {"adv_1930_01": [{"title": "The River", "type": "story", "scan": 5, "confidence": 1.0},          # has its record
                                    {"title": "Lost Gold", "type": "story", "scan": 24, "page": 22, "confidence": 0.9},     # no record begins there: missing
                                    {"title": "A Faint One", "type": "story", "scan": 33, "confidence": 0.4},               # placed with little confidence: not counted
                                    {"title": "The Camp-Fire", "type": "feature", "scan": 20, "confidence": 1.0}],
                    "adv_1930_02": [{"title": "Hidden Story", "type": "story", "scan": 22, "confidence": 0.9}]}   # held by the merge suspect: not missing
        self.write()

    def write(self):
        with open(os.path.join(self.rel, "issues.csv"), "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, COLS)
            w.writeheader()
            for r in self.issues + [self.set_aside]:
                w.writerow({k: r.get(k, "") for k in COLS})
        files = {}
        for name, keep in (("stories", lambda r: r["corpus"] == "story-level"), ("parallel", lambda r: r["corpus"] != "story-level")):
            p = os.path.join(self.rel, name + ".jsonl")
            with open(p, "w", encoding="utf-8") as f:
                n = 0
                for r in self.records:
                    if keep(r):
                        f.write(json.dumps(r, ensure_ascii=False) + "\n")
                        n += 1
            files[name + ".jsonl"] = {"lines": n, "bytes": os.path.getsize(p), "sha256": "x" * 64}
        json.dump({"label": "1.0rc-2026-12-27t", "code": {"commit": "abc1234567"}, "files": files,
                   "counts": {"magazine_issues_without_a_story_record": sum(1 for r in self.issues if r["story_records"] == "0")}}, open(os.path.join(self.rel, "manifest.json"), "w"))
        for iid, toc in self.toc.items():
            d = os.path.join(self.root, "data", "assembly_v2", "rules", iid)
            os.makedirs(d, exist_ok=True)
            json.dump({"toc": toc, "toc_page": 3, "toc_kind": "pieces"}, open(os.path.join(d, "analysis.json"), "w"))

    def build(self, **kw):
        return B.build(self.rel, self.root, kw.pop("per_category", 8), log=lambda *a: None, **kw)


class Queue(Fixture):
    def test_blocks_in_order_and_the_named_issues_first(self):
        q, issues, _ = self.build(lead=["teamlead"])
        its = q["items"]
        self.assertEqual([it["n"] for it in its], list(range(1, len(its) + 1)))
        self.assertEqual([it["issue"] for it in its if it["block"] == "A"], ["argosy_1897_06_oundvolume", "argosy_1897_09_oundvolume", "zz_1925_01"])
        blocks = [it["block"] for it in its]
        self.assertEqual(blocks, sorted(blocks))                                                   # A, then B, then C
        cats = [it["category"] for it in its if it["block"] == "B"]
        order = [k for k, _ in B.CATEGORIES]
        self.assertEqual(cats, sorted(cats, key=order.index))                                      # B by kind, in the order asked for
        self.assertEqual(q["leads"], ["teamlead"])
        self.assertEqual(q["purpose"], "The inspection queue is a purposive collection of cases for review and correction. Independent evaluation samples "
                                       "will be designed separately, with prior inspection and correction histories documented.")   # the project lead's wording, word for word

    def test_block_a_counts_agree_with_the_candidate(self):
        q, _, _ = self.build()
        a = q["report"]["blocks"]["A"]
        self.assertEqual((a["issues"], a["story_likely_records"], a["issues_with_story_likely"]), (3, 4, 3))
        self.assertTrue(all(c["ok"] for c in q["report"]["checks"]), q["report"]["checks"])
        first = q["items"][1]                                                                      # Argosy, September 1897: its two long features, the longer first
        self.assertEqual([f["record"] for f in first["focus"]], ["argosy_1897_09_oundvolume_a001", "argosy_1897_09_oundvolume_a002"])

    def test_a_count_that_differs_from_the_candidate_is_reported(self):
        self.issues[0]["story_likely_records"] = "5"
        self.write()
        q, _, _ = self.build()
        bad = [c for c in q["report"]["checks"] if not c["ok"]]
        self.assertEqual(len(bad), 1)
        self.assertIn("story_likely", bad[0]["what"])

    def test_early_issues_without_a_contents_reading(self):
        q, _, _ = self.build()
        c = q["report"]["blocks"]["C"]
        self.assertEqual((c["issues_without_contents_reading"], c["already_in_A"], c["items"]), (4, 2, 2))
        self.assertEqual([it["issue"] for it in q["items"] if it["block"] == "C"], ["black_cat_1899_05", "black_cat_1905_02"])     # by date; the 1910s are not in it
        argosy = next(it for it in q["items"] if it["issue"] == "argosy_1897_06_oundvolume")
        self.assertEqual((argosy["block"], argosy["reasons"]), ("A", ["no story record of fifty words or more", "no contents reading (1890s)"]))
        self.assertIn("of the 1890s and 1900s whose", q["rules"]["C"])
        q, _, _ = self.build(early=("1890s", "1900s", "1910s"))                                     # the decades are the caller's to widen
        self.assertEqual([it["issue"] for it in q["items"] if it["block"] == "C"], ["black_cat_1899_05", "black_cat_1905_02", "popular_1911_03"])
        self.assertIn("of the 1890s and 1900s and 1910s whose", q["rules"]["C"])

    def test_nothing_is_in_the_queue_twice(self):
        q, _, _ = self.build()
        ids = [it["id"] for it in q["items"]]
        self.assertEqual(len(ids), len(set(ids)))
        recs = [it["record"] for it in q["items"] if it["unit"] == "record"] + [f["record"] for it in q["items"] for f in it["focus"]]
        self.assertEqual(len(recs), len(set(recs)))
        whole = {it["issue"] for it in q["items"] if it["unit"] == "issue"}
        self.assertFalse([it["id"] for it in q["items"] if it["unit"] == "record" and it["issue"] in whole])      # a record of a queued issue is listed in that issue's item

    def test_missing_stories(self):
        q, _, _ = self.build()
        it = next(it for it in q["items"] if it.get("category") == "missing")
        self.assertEqual(it["issue"], "adv_1930_01")
        self.assertEqual([e["title"] for e in it["missing_entries"]], ["Lost Gold"])               # not the story with its record, not the faintly placed one, not the feature
        self.assertEqual(it["focus"][0]["record"], "adv_1930_01_a002")                             # the record whose pages hold the place
        self.assertEqual(q["report"]["categories"]["available"]["missing"]["entries"], 1)          # the story the merge suspect holds is not counted as missing

    def test_the_kinds_of_block_b(self):
        q, _, _ = self.build()
        by = {}
        for it in q["items"]:
            if it["block"] == "B":
                by.setdefault(it["category"], []).append(it)
        self.assertEqual([it["id"] for it in by["merged"]], ["record:adv_1930_02_a001"])
        self.assertEqual([it["issue"] for it in by["fragmented"]], ["wt_1934_05", "wt_1934_06"])   # three fragments, then one
        self.assertEqual(len(by["fragmented"][0]["focus"]), 3)
        # the long feature of wt_1934_06 lies in an issue queued as a whole: listed there; the one read already is not a case
        self.assertNotIn("misclassified", by)
        wt = by["fragmented"][1]
        self.assertIn("wt_1934_06_a001", [f["record"] for f in wt["focus"]])
        self.assertIn("misclassified (a record listed below)", wt["reasons"])
        self.assertEqual([it["id"] for it in by["advertisement"]], ["record:adv_1930_02_a002"])    # the others lie in issues queued as wholes
        self.assertEqual(by["advertisement"][0]["facts"]["sell_paragraphs"], [1])
        self.assertEqual([it["id"] for it in by["serial"]], ["record:ast_1938_07_a002"])           # a part with a link is not a case
        self.assertEqual([it["id"] for it in by["ocr"]], ["issue:bed_1930_01", "issue:ow_1950_01", "record:ast_1938_07_a004"])   # under 300 words is not a case
        self.assertEqual(q["report"]["categories"]["available"]["misclassified"], {"story_likely": 6, "not_yet_read": 5})

    def test_one_per_title_unless_too_few(self):
        for k in range(3):
            iid = f"adv_1931_0{k + 1}"
            r = [rec(iid, 1, title="Big", words=9000 + k, pages=(5, 40), merge_suspect=True, contents_inside=[{"title": "In It", "type": "story", "scan": 9}])]
            self.issues.append({"id": iid, "magazine": "Adventure", "cover_date": f"1931-0{k + 1}", "decade": "1930s", "status": "in the corpus", "kind": "magazine", "contents_reading": "False",
                                "story_records": "1", "story_likely_records": "0", "ocr_status": "complete"})
            self.records += r
        self.issues.append({"id": "bb_1931_01", "magazine": "Blue Book", "cover_date": "1931-01", "decade": "1930s", "status": "in the corpus", "kind": "magazine", "contents_reading": "False",
                            "story_records": "1", "story_likely_records": "0", "ocr_status": "complete"})
        self.records.append(rec("bb_1931_01", 1, title="Small", words=1200, pages=(5, 9), merge_suspect=True, contents_inside=[{"title": "In It", "type": "story", "scan": 7}]))
        self.write()
        two = [it["issue"] for it in self.build(per_category=2)[0]["items"] if it.get("category") == "merged"]
        self.assertEqual(two, ["adv_1931_03", "bb_1931_01"])                                       # the longest of Adventure, then another title before a second Adventure
        four = [it["issue"] for it in self.build(per_category=4)[0]["items"] if it.get("category") == "merged"]
        self.assertEqual(four, ["adv_1931_03", "bb_1931_01", "adv_1931_02", "adv_1930_02"])        # too few titles: the rest in their order (by length, then id)

    def test_the_issue_files_point_into_the_release(self):
        q, issues, index = self.build()
        out = os.path.join(self.root, "data", "review", "inspection")
        n = B.write_sidecars(q, issues, index, self.rel, out, log=lambda *a: None)
        self.assertEqual(n, len(issues))
        self.assertEqual(set(issues), {it["issue"] for it in q["items"]})
        side = json.load(open(os.path.join(out, "issues", "adv_1930_02.json")))
        self.assertEqual([r["id"] for r in side["records"]], ["adv_1930_02_a001", "adv_1930_02_a002"])
        for r in side["records"]:
            self.assertNotIn("text", r)
            with open(os.path.join(self.rel, r["file"] + ".jsonl"), "rb") as f:
                f.seek(r["offset"])
                full = json.loads(f.read(r["length"]))
            self.assertEqual((full["story_id"], full["text_sha1"]), (r["id"], r["text_sha1"]))
        self.assertTrue(side["records"][0]["merge_suspect"])
        self.assertEqual(side["records"][0]["fragments"][0], "5:0")

    def test_an_odd_record_is_named_and_does_not_stop_the_build(self):
        p = os.path.join(self.rel, "stories.jsonl")
        lines = open(p, "rb").read().splitlines(keepends=True)
        odd = json.loads(lines[0])
        odd.update(story_id=odd["issue"] + "_odd", serial="the second part")                      # a serial that is not a mapping
        with open(p, "ab") as f:
            f.write((json.dumps(odd) + "\n").encode("utf-8"))
        q, _, index = self.build()
        nr = q["report"]["not_read"]
        self.assertEqual((nr["records"], nr["first_records"][0]["id"]), (1, odd["story_id"]))
        self.assertNotIn(odd["story_id"], [t[0] for t in index[odd["issue"]]])                    # in the index and its kinds, or in neither
        self.assertIn("Left out because a field could not be read", B.report_md(q))
        self.assertFalse([c for c in q["report"]["checks"] if not c["ok"] and "lines and bytes" not in c["what"]])

    def test_building_writes_nothing(self):
        before = sorted(str(p) for p in Path(self.root).rglob("*"))
        self.build()
        self.assertEqual(before, sorted(str(p) for p in Path(self.root).rglob("*")))

    def test_the_purpose_is_the_project_leads_wording(self):
        self.assertEqual(B.PURPOSE, "The inspection queue is a purposive collection of cases for review and correction. Independent evaluation samples "
                                    "will be designed separately, with prior inspection and correction histories documented.")
        doc = " ".join((ROOT / "docs" / "inspection-queue.md").read_text(encoding="utf-8").split())
        self.assertIn(B.PURPOSE, doc)

    def test_the_report(self):
        q, _, _ = self.build()
        text = B.report_md(q)
        for s in (B.PURPOSE, "block A, magazine issues without a story record: **3**", "argosy_1897_06_oundvolume, argosy_1897_09_oundvolume", "## The rules", "| 1 | A |"):
            self.assertIn(s, text)
        self.assertNotIn("DIFFERS", text)


if __name__ == "__main__":
    unittest.main()
