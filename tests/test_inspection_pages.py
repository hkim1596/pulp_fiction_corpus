"""The inspection queue on the site (webapp/inspect_pages.py, site v0.33.0). A draft is one line of the draft log and a
completed reading one line of the readings log; neither changes anything else. A draft never touches a completed
reading; every version is kept; nothing is cut. The record's and the issue's readings are saved apart. Proposed
corrections are repeatable, with several page ranges, and stay proposals. The reader's place is remembered; progress
is counted for items and for the records named in them; an issue is not marked as read over unread named records
without the reader's word. Readers read apart from one another; a lead sees them all and adjudicates."""
import hashlib
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "webapp"), str(ROOT / "scripts"), str(ROOT / "pipeline"), str(ROOT / "tests")]
import build_inspection_queue as B
import inspect_pages as IP
from test_inspection_queue import Fixture


def _esc(s):
    import html
    return html.escape(str(s), quote=True)


class _VP:
    """The contents check's two readers, as inspect_pages uses them."""
    def __init__(self, root):
        self.root = root

    def contents_reading(self, iid):
        try:
            a = json.load(open(os.path.join(self.root, "data", "assembly_v2", "rules", iid, "analysis.json")))
        except Exception:
            return None
        return {"toc": a.get("toc") or [], "toc_page": a.get("toc_page"), "toc_scans": [a["toc_page"]] if a.get("toc_page") else []}

    def latest_checks(self):
        return {"adv_1930_01": {"teamlead": {"ts": "2026-10-25T10:00:00", "n_right": 3, "n_fixed": 0, "n_missing": 1, "n_na": 0, "note": "one story lost"}}}


def tree(root, skip):
    """Every file under root with its checksum, but the ones under skip."""
    out = {}
    for p in sorted(Path(root).rglob("*")):
        if p.is_file() and not str(p).startswith(skip):
            out[str(p)] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


class Site(Fixture):
    def setUp(self):
        super().setUp()
        self.data = os.path.join(self.root, "data")
        q, issues, index = B.build(self.rel, self.root, 8, lead=["teamlead"], log=lambda *a: None)
        self.out = os.path.join(self.data, "review", "inspection")
        os.makedirs(self.out)
        B.write_sidecars(q, issues, index, self.rel, self.out, log=lambda *a: None)
        json.dump(q, open(os.path.join(self.out, "queue.json"), "w"))
        self.q = q
        # the layout of the pages: every page has two regions; region 0 belongs to a record, region 1 to none
        regs = lambda iid, p: [{"bbox": [100, 100, 900, 600], "label": "Text", "order": 0, "text": f"Text of scan {p}, region A."},
                               {"bbox": [100, 700, 900, 760], "label": "PageFooter", "order": 1, "text": str(p)}]
        IP.bind({"DATA": self.data, "ROOT": self.root, "esc": _esc, "howto": lambda t: "<details>" + t + "</details>", "display_name": lambda u: {"teamlead": "Team Lead"}.get(u, u),
                 "is_admin": lambda u: u == "admin1", "issue_by_id": lambda i: {"id": i, "ia_identifier": "IA_" + i}, "pages_of": lambda i: ["page_%04d.jpg" % k for k in range(1, 41)],
                 "layout_of": lambda i, p: {"width": 1000.0, "height": 1400.0}, "page_regions": regs,
                 "stats_html": lambda items: "<div class='stats'>" + " ".join(f"{v} {t}" for v, t in items) + "</div>", "VP": _VP(self.root),
                 "kind_decision": lambda i: None})
        IP._CACHE.clear()
        IP._SIDE.clear()
        self.n = {it["id"]: it["n"] for it in q["items"]}

    def api(self, user, **kw):
        return IP.handle_api(user, json.dumps(kw).encode("utf-8"))

    def draft(self, user, item, record=None, j=None, **kw):
        return self.api(user, action="draft", item=item, unit="record" if record else "issue", record=record, j=j or {}, **kw)

    def read(self, user, item, record=None, j=None, **kw):
        return self.api(user, action="submit", item=item, unit="record" if record else "issue", record=record, j=j or {}, **kw)

    def lines(self, name):
        p = os.path.join(self.out, name)
        return [json.loads(x) for x in open(p, encoding="utf-8")] if os.path.exists(p) else []

    def item(self, key):
        return self.q["items"][self.n[key] - 1]


class Saving(Site):
    R = "adv_1930_02_a001"

    def setUp(self):
        super().setUp()
        self.n1 = self.n["record:" + self.R]

    def test_a_draft_is_one_line_of_the_draft_log_and_nothing_else_changes(self):
        before = tree(self.root, os.path.join(self.out, "drafts.jsonl"))
        code, a = self.draft("teamlead", self.n1, self.R, {"is": "several", "note": "two titles"}, auto=True, p=22)
        self.assertEqual((code, a["saved"], a["completed"]), (200, "draft", None))
        self.assertEqual(tree(self.root, os.path.join(self.out, "drafts.jsonl")), before)          # no other file was written or changed; no readings log exists
        row, = self.lines("drafts.jsonl")
        self.assertEqual((row["user"], row["state"], row["auto"], row["base"], row["p"], row["target"], row["item"], row["issue"], row["record"]),
                         ("teamlead", "open", True, None, 22, "record:" + self.R, self.n1, "adv_1930_02", self.R))
        self.assertEqual((row["j"]["is"], row["j"]["note"], row["j"]["proposals"]), ("several", "two titles", []))
        self.assertEqual(row["text_sha1"], next(r for r in self.records if r["story_id"] == self.R)["text_sha1"])
        code, a = self.draft("teamlead", self.n1, self.R, {"is": "several", "note": "two titles"}, auto=True)       # the same again: nothing to write
        self.assertEqual((code, a["unchanged"], len(self.lines("drafts.jsonl"))), (200, True, 1))
        code, a = self.draft("teamlead", self.n1, "adv_1930_02_a002", {"is": "", "problems": [], "note": ""}, auto=True)        # a form nobody touched
        self.assertEqual((a["saved"], len(self.lines("drafts.jsonl"))), (None, 1))
        self.assertEqual(IP.progress("teamlead")["items_read"], 0)                                     # a draft is not a reading
        self.assertEqual(IP.progress("teamlead")["drafts"], 1)

    def test_marking_as_read_is_one_line_and_every_version_is_kept(self):
        skip = self.out + os.sep
        before = tree(self.root, skip)
        code, a = self.read("teamlead", self.n1, self.R, {"is": "story", "start": "ok", "end": "long", "problems": ["paratext"], "ocr": "some", "note": "first"}, p=9)
        self.assertEqual((code, a["saved"], a["version"], a["revises"]), (200, "reading", 1, None))
        one = open(os.path.join(self.out, "readings.jsonl"), "rb").read()
        code, b = self.read("teamlead", self.n1, self.R, {"is": "several", "note": "second thoughts"}, seen=a["id"])
        self.assertEqual((b["version"], b["revises"], b["elsewhere"]), (2, a["id"], False))
        self.assertTrue(open(os.path.join(self.out, "readings.jsonl"), "rb").read().startswith(one))            # the first line is as it was
        rows = self.lines("readings.jsonl")
        self.assertEqual([(r["version"], r["status"], r["mode"], r["j"]["is"], r["j"]["note"]) for r in rows],
                         [(1, "done", "inspection", "story", "first"), (2, "done", "inspection", "several", "second thoughts")])
        self.assertEqual((rows[0]["queue"], rows[0]["release"], rows[0]["p"], rows[1]["based_on"]), (self.q["name"], "1.0rc-2026-12-27t", 9, a["id"]))
        self.assertEqual([r["id"] for r in IP.history("teamlead", "reading", "record:" + self.R)], [a["id"], b["id"]])
        self.assertEqual(IP.current()[("teamlead", "reading", "record:" + self.R)]["id"], b["id"])
        self.assertEqual(tree(self.root, skip), before)                                            # corpus, release, configuration: as they were
        self.assertEqual(sorted(os.listdir(self.out)), ["issues", "queue.json", "readings.jsonl"])
        page = IP.item_page(self.n1, {"saved": [b["id"]]}, "teamlead")
        for s in ("was marked as read at", "(version 2). Nothing in the corpus was changed.", "History: 2 version(s) marked as read, 0 draft saving(s)", "version 1</b>",
                  "version 2</b>", "· stands", "<div class='hn'>first</div>", "<div class='hn'>second thoughts</div>", "Mark as read (new version)"):
            self.assertIn(s, page)
        code, c = self.read("teamlead", self.n1, self.R, {"is": "story"}, seen=a["id"])                # sent from a page that had not seen version 2
        self.assertEqual((c["version"], c["elsewhere"]), (3, True))

    def test_a_draft_never_touches_a_completed_reading(self):
        t = "record:" + self.R
        code, a = self.read("teamlead", self.n1, self.R, {"is": "story", "note": "as read"})
        code, d = self.draft("teamlead", self.n1, self.R, {"is": "several", "note": "thinking again"}, auto=True)
        self.assertEqual((d["saved"], d["completed"]["id"]), ("draft", a["id"]))
        comp, draft = IP.working("teamlead", t)
        self.assertEqual((comp["id"], comp["j"]["is"], comp["status"], draft["j"]["is"], draft["base"]), (a["id"], "story", "done", "several", a["id"]))
        self.assertEqual(len(self.lines("readings.jsonl")), 1)                                      # the completed reading is as it was, and it stands
        self.assertEqual((IP.progress("teamlead")["items_read"], IP.progress("teamlead")["drafts"]), (1, 1))
        page = IP.item_page(self.n1, {}, "teamlead")
        for s in ("The form shows changes that are not marked", "The version marked as read stands until you mark the form as read again", '"note": "thinking again"',
                  "<div class='hn'>as read</div>", "iqchip done'>read</span> <span class='iqchip draft'"):
            self.assertIn(s, page)
        self.assertIn("+ draft", IP.queue_page({}, "teamlead"))
        self.assertNotIn("thinking again", IP.summary_page({}, "teamlead"))                            # a draft is not listed as a reading
        self.assertNotIn("thinking again", IP.export_json("teamlead"))
        code, r = self.draft("teamlead", self.n1, self.R, {"is": "story", "note": "as read"}, auto=True)            # typed back to the completed reading: no draft is open
        self.assertEqual((r["saved"], r["unchanged"]), (None, True))
        self.assertEqual(IP.working("teamlead", t)[1], None)
        self.assertEqual(self.lines("drafts.jsonl")[-1]["state"], "reverted")
        self.draft("teamlead", self.n1, self.R, {"is": "poem"}, auto=True)
        code, x = self.api("teamlead", action="discard", item=self.n1, unit="record", record=self.R)
        self.assertEqual((x["discarded"], IP.working("teamlead", t)[1], self.lines("drafts.jsonl")[-1]["state"]), (True, None, "discarded"))
        self.assertEqual([r["j"].get("is") for r in self.lines("drafts.jsonl") if r["state"] == "open"], ["several", "poem"])       # the drafts' lines stay in the log
        code, d2 = self.draft("teamlead", self.n1, self.R, {"is": "several", "note": "decided"}, auto=False)
        code, b = self.read("teamlead", self.n1, self.R, {"is": "several", "note": "decided"}, seen=a["id"])
        rows = self.lines("readings.jsonl")
        self.assertEqual((b["version"], rows[1]["from_draft"], rows[1]["revises"], rows[0]["j"]["note"]), (2, d2["id"], a["id"], "as read"))
        self.assertEqual((self.lines("drafts.jsonl")[-1]["state"], self.lines("drafts.jsonl")[-1]["reading"], IP.working("teamlead", t)[1]), ("submitted", b["id"], None))
        self.assertIn("History: 2 version(s) marked as read, 3 draft saving(s)", IP.item_page(self.n1, {}, "teamlead"))

    def test_nothing_is_cut_and_a_saving_too_long_is_refused_whole(self):
        note = ("A long note on what the page shows. " * 9000).strip() + " THE-LAST-WORDS"         # more than 300,000 characters
        title = "T" * 5000
        j = {"is": "several", "note": note, "proposals": [{"kind": "work", "title": title, "note": note}]}
        self.assertGreater(len(note), 300000)
        code, d = self.draft("teamlead", self.n1, self.R, j, auto=True)
        code, a = self.read("teamlead", self.n1, self.R, j)
        for row in (self.lines("drafts.jsonl")[0], self.lines("readings.jsonl")[0]):
            self.assertEqual((row["j"]["note"], row["j"]["proposals"][0]["note"], row["j"]["proposals"][0]["title"]), (note, note, title))
        page = IP.item_page(self.n1, {}, "teamlead")
        self.assertGreaterEqual(page.count("THE-LAST-WORDS"), 3)                                    # in the form's data and, whole, in the history
        self.assertIn("THE-LAST-WORDS", IP.summary_page({}, "teamlead"))
        n_r, n_d = len(self.lines("readings.jsonl")), len(self.lines("drafts.jsonl"))
        code, x = self.read("teamlead", self.n1, self.R, {"note": "x" * (IP.MAX_BODY + 10)})
        self.assertEqual((code, x["ok"], x["too_long"]), (413, False, True))
        self.assertIn("Nothing was saved and nothing was cut", x["error"])
        code, x = self.draft("teamlead", self.n1, self.R, {"note": "x" * (IP.MAX_BODY + 10)}, auto=True)
        self.assertEqual(code, 413)
        self.assertEqual((len(self.lines("readings.jsonl")), len(self.lines("drafts.jsonl"))), (n_r, n_d))
        self.assertEqual(IP.current()[("teamlead", "reading", "record:" + self.R)]["j"]["note"], note)

    def test_a_value_outside_the_pages_lists_is_refused_not_dropped(self):
        for j, word in (({"is": "novel"}, "what it is"), ({"problems": ["paratext", "smudge"]}, "what is wrong with it"), ({"confidence": "very"}, "how sure"),
                        ({"proposals": [{"kind": "rewrite"}]}, "proposed correction 1, what is proposed"), ({"proposals": [{"kind": "work", "type": "novella"}]}, "classification"),
                        ({"proposals": "split it"}, "a list expected"), ({"note": ["a", "b"]}, "note: text expected")):
            for act in (self.draft, self.read):
                code, a = act("teamlead", self.n1, self.R, j)
                self.assertEqual((code, a["ok"]), (400, False), j)
                self.assertIn(word, a["error"])
                self.assertIn("Nothing was saved", a["error"])
        code, a = self.read("teamlead", 1, None, {"stories_seen": "many"}, override=True)
        self.assertEqual(code, 400)
        self.assertIn("a whole number expected", a["error"])
        self.assertEqual(sorted(os.listdir(self.out)), ["issues", "queue.json"])                    # nothing was written at all
        code, a = self.read("teamlead", 1, None, {"stories_seen": "0", "stories_without_record": 0, "contents_scan": "3?"}, override=True)
        j = self.lines("readings.jsonl")[0]["j"]
        self.assertEqual((code, j["stories_seen"], j["stories_without_record"], j["contents_scan"]), (200, 0, 0, "3?"))      # a count of 0 is a count; a doubt is kept as typed

    def test_what_is_refused(self):
        other = self.n["record:adv_1930_02_a002"]
        for user, kw, code, word in (("guest", dict(item=self.n1, unit="record", record=self.R), 403, "named account"),
                                     (None, dict(item=self.n1, unit="record", record=self.R), 403, "named account"),
                                     ("teamlead", dict(item=999, unit="record", record=self.R), 400, "not in your queue"),
                                     ("teamlead", dict(unit="record", record=self.R), 400, "which item"),
                                     ("teamlead", dict(item=self.n1, unit="record", record="wt_1934_05_a001"), 400, "not a record of this item's issue"),
                                     ("teamlead", dict(item=other, unit="issue"), 400, "single record"),
                                     ("teamlead", dict(item=self.n1, unit="page", record=self.R), 400, "record or of the issue"),
                                     ("reader1", dict(item=self.n1, unit="record", record=self.R, role="adjudication"), 400, "Only a lead")):
            for action in ("draft", "submit"):
                if action == "draft" and "role" in kw:
                    continue
                c, a = self.api(user, action=action, j={"is": "story", "note": "n"}, **kw)
                self.assertEqual((c, a["ok"]), (code, False), (user, kw))
                self.assertIn(word, a["error"])
        self.assertEqual(IP.handle_api("teamlead", b"not json")[0], 400)
        self.assertEqual(self.api("teamlead", action="erase", item=self.n1)[0], 400)
        self.assertEqual(sorted(os.listdir(self.out)), ["issues", "queue.json"])

    def test_the_record_and_the_issue_are_saved_apart(self):
        it = self.item("issue:wt_1934_05")
        n, named = it["n"], [f["record"] for f in it["focus"]]
        self.draft("teamlead", n, named[0], {"is": "fragment", "note": "of the record"}, auto=True)
        self.draft("teamlead", n, None, {"overall": "minor", "note": "of the issue"}, auto=True)
        code, a = self.read("teamlead", n, named[0], {"is": "fragment", "note": "of the record"})      # the record is marked as read …
        comp, draft = IP.working("teamlead", "issue:wt_1934_05")
        self.assertEqual((comp, draft["j"]["note"], draft["j"]["overall"]), (None, "of the issue", "minor"))     # … and the issue's draft is as it was
        page = IP.item_page(n, {"rec": [named[0]]}, "teamlead")
        for s in ('"note": "of the issue"', '"note": "of the record"', "Two readings on this item, each saved by itself"):
            self.assertIn(s, page)
        self.draft("teamlead", n, named[0], {"is": "story", "note": "the record, again"}, auto=True)
        code, b = self.read("teamlead", n, None, {"overall": "minor", "note": "of the issue"}, override=True)       # the issue is marked as read …
        comp, draft = IP.working("teamlead", "record:" + named[0])
        self.assertEqual((comp["id"], comp["j"]["note"], draft["j"]["note"]), (a["id"], "of the record", "the record, again"))      # … and the record's reading and draft are as they were
        self.assertEqual([(r["target"], r["state"]) for r in self.lines("drafts.jsonl")],
                         [("record:" + named[0], "open"), ("issue:wt_1934_05", "open"), ("record:" + named[0], "submitted"), ("record:" + named[0], "open"), ("issue:wt_1934_05", "submitted")])
        self.assertEqual([r["target"] for r in self.lines("readings.jsonl")], ["record:" + named[0], "issue:wt_1934_05"])

    def test_proposed_corrections_several_works_and_page_ranges(self):
        props = [{"kind": "work", "title": " A Secret of the South Pacific ", "author": "W. Bert Foster", "type": "story", "certainty": "probable",
                  "ranges": [{"from": "2", "from_region": "2A", "to": "62", "to_region": "62D"}, {"from": "96", "to": "98"}], "note": "runs on after the poems"},
                 {"kind": "missing", "title": "That May Apple", "ranges": [{"from": "63", "from_region": "63C", "to": "", "to_region": ""}]},      # where it ends is not known
                 {"kind": "advertisement", "ranges": [{"from": 193, "to": 200}]},
                 {"kind": "serial", "title": "The Sun God's Secret", "part": "2", "of": "6", "related": "the May issue"},
                 {"kind": "", "note": "something is off on scan 41, cannot say what", "certainty": "uncertain"},        # what is proposed left open
                 {"kind": "", "title": "", "ranges": [{"from": "", "to": ""}]},                                       # an entry nobody filled: not a proposal
                 {"kind": "split", "ranges": [{"from": "p. 386?"}]},
                 {"kind": "join", "related": "adv_1930_02_a002"}, {"kind": "retype", "type": "story"}, {"kind": "metadata", "title": "Long One", "author": "A. Writer"},
                 {"kind": "reread", "ranges": [{"from": "12", "to": "14"}]}, {"kind": "other", "note": "see the note"}]
        code, a = self.read("teamlead", self.n1, self.R, {"is": "several", "confidence": "probable", "proposals": props})
        self.assertEqual(code, 200)
        got = self.lines("readings.jsonl")[0]["j"]["proposals"]
        self.assertEqual([p["kind"] for p in got], ["work", "missing", "advertisement", "serial", None, "split", "join", "retype", "metadata", "reread", "other"])
        self.assertEqual(got[0], {"kind": "work", "title": "A Secret of the South Pacific", "author": "W. Bert Foster", "type": "story",
                                  "ranges": [{"from": 2, "from_region": "2A", "to": 62, "to_region": "62D"}, {"from": 96, "from_region": "", "to": 98, "to_region": ""}],
                                  "related": "", "part": "", "of": "", "certainty": "probable", "note": "runs on after the poems"})
        self.assertEqual(got[1]["ranges"], [{"from": 63, "from_region": "63C", "to": None, "to_region": ""}])
        self.assertEqual((got[2]["ranges"][0]["from"], got[3]["part"], got[3]["of"], got[5]["ranges"][0]["from"]), (193, "2", "6", "p. 386?"))
        self.assertEqual(IP._proposal_text(got[0]), "work “A Secret of the South Pacific” by W. Bert Foster as story scans 2 [2A]–62 [62D], 96–98 (probable) — runs on after the poems")
        self.assertEqual(IP._proposal_text(got[1]), "missing work “That May Apple” scans 63 [63C]")
        self.assertEqual(IP._proposal_text(got[3]), "serial “The Sun God's Secret” with the May issue part 2 of 6")
        it = self.item("issue:wt_1934_05")                                                          # the same on a reading of an issue
        self.read("teamlead", it["n"], None, {"overall": "reassemble", "proposals": props[:2]}, override=True)
        self.assertEqual(len(self.lines("readings.jsonl")[1]["j"]["proposals"]), 2)
        page = IP.summary_page({}, "teamlead")
        for s in ("<h2>Proposed corrections</h2>", "None is applied until the project lead approves it", "A Secret of the South Pacific", "2 [2A]–62 [62D], 96–98", "63 [63C]",
                  "p. 386?", "part 2 of 6", "13</span>" if False else "proposed corrections"):
            self.assertIn(s, page)
        exp = json.loads(IP.export_json("teamlead"))
        self.assertEqual((len(exp["proposals"]), {p["state"] for p in exp["proposals"]}, exp["proposals"][0]["reading"], exp["proposals"][0]["n"], exp["proposals"][11]["target"]),
                         (13, {"proposed"}, a["id"], 1, "issue:wt_1934_05"))
        self.assertIn("none is applied until the project lead approves it", exp["note"])
        form = IP.item_page(self.n1, {}, "teamlead")
        for s in ("Proposed corrections <span class='fine'>— proposals only: nothing is applied until the project lead approves it", "+ add a proposed correction",
                  '"title": "A Secret of the South Pacific"', '"from_region": "63C"'):
            self.assertIn(s, form)

    def test_a_log_is_read_as_it_grows(self):
        p = os.path.join(self.out, "readings.jsonl")
        self.assertEqual(IP.readings(), [])
        open(p, "w").write('{"id": "a", "user": "u", "target": "t"}\n')
        self.assertEqual([r["id"] for r in IP.readings()], ["a"])
        first = IP.readings()
        self.assertIs(IP.readings(), first)                                                         # nothing new: nothing is read again
        with open(p, "a") as f:
            f.write('{"id": "b", "user": "u", "target": "t"}\n{"id": "c", "us')                      # the last line is still being written
        self.assertEqual([r["id"] for r in IP.readings()], ["a", "b"])
        with open(p, "a") as f:
            f.write('er": "u", "target": "t"}\n')
        self.assertEqual([r["id"] for r in IP.readings()], ["a", "b", "c"])
        self.assertEqual(IP.current()[("u", "reading", "t")]["id"], "c")
        os.remove(p)
        open(p, "w").write('{"id": "z", "user": "u", "target": "t"}\n')                             # another file in its place: read from its start
        self.assertEqual([r["id"] for r in IP.readings()], ["z"])
        os.remove(p)
        self.assertEqual(IP.readings(), [])

    def test_only_the_three_logs_are_written(self):
        skip = self.out + os.sep
        before = tree(self.root, skip)
        it = self.item("issue:wt_1934_05")
        self.draft("teamlead", self.n1, self.R, {"note": "a"}, auto=True)
        self.read("teamlead", self.n1, self.R, {"note": "b"}, go="next")
        self.read("reader1", it["n"], None, {"note": "c"}, override=True)
        self.read("teamlead", self.n1, self.R, {"note": "d"}, role="adjudication")
        self.api("teamlead", action="discard", item=self.n1, unit="record", record=self.R)
        self.api("teamlead", action="position", item=self.n1, record=self.R, p=17)
        for page in (IP.queue_page({}, "teamlead"), IP.item_page(self.n1, {}, "teamlead"), IP.item_page(it["n"], {}, "reader1"), IP.summary_page({}, "teamlead"), IP.export_json("teamlead")):
            self.assertTrue(page)
        self.assertEqual(tree(self.root, skip), before)                                            # the corpus's records, its corrections, the release candidate: unchanged
        self.assertEqual(sorted(os.listdir(self.out)), ["drafts.jsonl", "issues", "positions.json", "queue.json", "readings.jsonl"])


class Continuity(Site):
    def setUp(self):
        super().setUp()
        self.it = self.item("issue:wt_1934_05")
        self.n1, self.named = self.it["n"], [f["record"] for f in self.it["focus"]]

    def test_the_place_is_remembered_and_resumed(self):
        self.assertEqual((IP.position("teamlead"), IP.resume_url("teamlead"), IP.next_unread_url("teamlead")), (None, "/review/inspect/1", "/review/inspect/1"))
        code, a = self.api("teamlead", action="position", item=self.n1, record=self.named[1], p=12)
        self.assertEqual((code, a), (200, {"ok": True}))
        self.api("teamlead", action="position", item=self.n1, record=self.named[1], p=13)              # the entry is replaced, not added to
        self.api("reader1", action="position", item=2, record=None, p=4)
        pos = json.load(open(os.path.join(self.out, "positions.json")))
        self.assertEqual((sorted(pos), pos["teamlead"]["item"], pos["teamlead"]["record"], pos["teamlead"]["p"], pos["teamlead"]["issue"]), (["reader1", "teamlead"], self.n1, self.named[1], 13, "wt_1934_05"))
        self.assertEqual(IP.resume_url("teamlead"), f"/review/inspect/{self.n1}?rec={self.named[1]}&p=13")
        self.assertEqual(IP.resume_url("reader1"), "/review/inspect/2?p=4")
        self.assertEqual(IP.resume_url("reader2"), "/review/inspect/1")                             # no place yet: the first unread item
        self.assertEqual(IP.resume_url("guest"), "/review/inspect")
        page = IP.item_page(self.n1, {}, "teamlead")                                                   # opened without a record or a scan: where the reader was
        self.assertIn(f"data-rec='{self.named[1]}' data-item='{self.n1}' data-start='13'", page)
        self.assertIn(f"data-rec='{self.named[0]}'", IP.item_page(self.n1, {}, "reader2"))          # another reader: the first record named
        asked = IP.item_page(self.n1, {"rec": [self.named[2]], "p": ["3"]}, "teamlead")                # a record and a scan asked for win
        self.assertIn(f"data-rec='{self.named[2]}' data-item='{self.n1}' data-start='3'", asked)
        q = IP.queue_page({}, "teamlead")
        for s in (f"RESUME where you stopped: item {self.n1}, scan 13", "href='/review/inspect/resume'", "NEXT UNREAD: item 1", "href='/review/inspect/next'"):
            self.assertIn(s, q)
        self.assertNotIn("RESUME where you stopped", IP.queue_page({}, "reader2"))
        self.assertIn("NEXT UNREAD: item 1", IP.queue_page({}, "reader2"))
        self.assertNotIn("NEXT UNREAD: item", IP.queue_page({}, "guest"))
        self.assertEqual(self.api("guest", action="position", item=1, p=2)[0], 403)
        self.api("teamlead", action="position", item=self.n1, record="not_a_record", p="x")            # an unknown record or scan is left out, the item is kept
        self.assertEqual((IP.position("teamlead")["record"], IP.position("teamlead")["p"]), (None, None))
        json.dump({"reader1": {"items": [1]}}, open(IP.assignments_path(), "w"))                    # the place is outside the reader's share now
        IP._CACHE.clear()
        self.assertIsNone(IP.position("reader1"))

    def test_progress_at_both_levels(self):
        n_issue = sum(1 for it in self.q["items"] if it["unit"] == "issue")
        named = {f["record"] for it in self.q["items"] for f in it.get("focus", [])} | {it["record"] for it in self.q["items"] if it["unit"] == "record"}
        self.assertEqual(IP.progress("teamlead"), {"items": len(self.q["items"]), "items_read": 0, "issues": n_issue, "issues_read": 0, "records": len(named), "records_read": 0,
                                                "drafts": 0, "first_unread": 1})
        self.read("teamlead", self.n1, self.named[0], {"is": "fragment"})
        self.draft("teamlead", self.n1, self.named[1], {"is": "fragment"}, auto=True)
        pr = IP.progress("teamlead")
        self.assertEqual((pr["items_read"], pr["issues_read"], pr["records_read"], pr["drafts"]), (0, 0, 1, 1))
        page = IP.item_page(self.n1, {}, "teamlead")
        for s in ("<b>0</b> of", "records named for reading: <b>1</b> of", "1 open draft(s)", "this item: 1 of 3 named records read", "2 of the records named for the item wait to be read"):
            self.assertIn(s, page)
        self.read("teamlead", self.n1, None, {"overall": "minor"}, override=True)
        rn = self.n["record:adv_1930_02_a001"]
        self.read("teamlead", rn, "adv_1930_02_a001", {"is": "several"})
        pr = IP.progress("teamlead")
        self.assertEqual((pr["items_read"], pr["issues_read"], pr["records_read"], pr["first_unread"]), (2, 1, 2, 1))
        q = IP.queue_page({}, "teamlead")
        for s in ("2 items read", f"1 / {n_issue} whole issues read", f"2 / {len(named)} named records read", "1 open drafts", "<td class='num'>1 / 3</td>", "named records</th>",
                  "Readers (items read): Team Lead 2"):
            self.assertIn(s, q)
        self.assertEqual(IP.progress("reader1")["items_read"], 0)                                   # each reader's own

    def test_an_issue_is_not_marked_as_read_over_unread_named_records_without_the_readers_word(self):
        code, a = self.read("teamlead", self.n1, None, {"overall": "minor"})
        self.assertEqual((code, a["ok"], a["need_override"], [u["record"] for u in a["unread"]]), (409, False, True, self.named))
        self.assertTrue(all(u["title"] and u["type"] == "story" for u in a["unread"]))
        self.assertEqual(sorted(os.listdir(self.out)), ["issues", "queue.json"])                    # nothing was written
        self.read("teamlead", self.n1, self.named[0], {"is": "fragment"})
        code, a = self.read("teamlead", self.n1, None, {"overall": "minor"})
        self.assertEqual((code, [u["record"] for u in a["unread"]]), (409, self.named[1:]))
        code, a = self.read("teamlead", self.n1, None, {"overall": "minor"}, override=True)            # the reader's word: marked as read, and the line says over what
        row = self.lines("readings.jsonl")[-1]
        self.assertEqual((code, row["target"], row["override_unread"]), (200, "issue:wt_1934_05", self.named[1:]))
        self.assertIn("marked as read with 2 named record(s) unread", IP.summary_page({}, "teamlead"))
        self.assertEqual(self.draft("teamlead", self.n1, None, {"overall": "usable"}, auto=True)[0], 200)        # a draft is never held back
        for r in self.named:
            self.read("reader1", self.n1, r, {"is": "fragment"})
        code, a = self.read("reader1", self.n1, None, {"overall": "minor"})                         # every named record read: no question asked
        self.assertEqual((code, "override_unread" in self.lines("readings.jsonl")[-1]), (200, False))
        bare = next(x for x in self.q["items"] if x["unit"] == "issue" and not x["focus"])
        self.assertEqual(self.read("teamlead", bare["n"], None, {"overall": "usable"})[0], 200)        # an issue with no record named

    def test_going_on(self):
        go = lambda *a, **kw: self.read(*a, go="next", **kw)[1]["next"]
        self.assertTrue(go("teamlead", self.n1, self.named[0], {"is": "fragment"}).startswith(f"/review/inspect/{self.n1}?") )
        self.assertIn("rec=" + self.named[1], go("teamlead", self.n1, self.named[0], {"is": "fragment"}))            # the next record named for the item that is not read
        go("teamlead", self.n1, self.named[1], {"is": "fragment"})
        last = go("teamlead", self.n1, self.named[2], {"is": "fragment"})
        self.assertTrue(last.endswith("listed=done#iqf-issue"))                                     # then the reading of the issue
        self.assertIn("Every record named for this item is read", IP.item_page(self.n1, {"saved": [self.lines("readings.jsonl")[-1]["id"]], "listed": ["done"]}, "teamlead"))
        nxt = go("teamlead", self.n1, None, {"overall": "minor"})
        after = next(it["n"] for it in self.q["items"] if it["n"] > self.n1)
        self.assertTrue(nxt.startswith(f"/review/inspect/{after}?saved="))                          # then the next item that is not read
        self.assertEqual(self.read("teamlead", after, self.item_record(after), {"note": "read"}, override=True)[0], 200)
        again = go("teamlead", self.n1, self.named[0], {"is": "story"})                                # the issue is read already: on to the next unread item, past the one just read
        self.assertFalse(again.startswith(f"/review/inspect/{after}?"))
        self.assertFalse(again.startswith(f"/review/inspect/{self.n1}?"))
        json.dump({"reader1": {"items": [1, self.n1]}}, open(IP.assignments_path(), "w"))
        IP._CACHE.clear()
        self.read("reader1", 1, None, {}, override=True)
        self.assertIn("end=1", go("reader1", self.n1, None, {}, override=True))                     # the reader's share is done
        self.assertIn("Every item of your queue is marked as read", IP.queue_page({"end": ["1"]}, "reader1"))

    def item_record(self, n):
        it = self.q["items"][n - 1]
        return it.get("record") if it["unit"] == "record" else None


class Readers(Site):
    R = "adv_1930_02_a001"

    def setUp(self):
        super().setUp()
        self.n1 = self.n["record:" + self.R]
        for u, what, note in (("reader1", "story", "one long story"), ("reader2", "several", "a second title on scan 22")):
            self.read(u, self.n1, self.R, {"is": what, "note": note})

    def test_a_reader_sees_only_their_own(self):
        p1 = IP.item_page(self.n1, {}, "reader1")
        self.assertIn("one long story", p1)
        self.assertNotIn("a second title on scan 22", p1)
        self.assertNotIn("Other readings of this", p1)
        self.assertNotIn("Save as adjudication", p1)
        self.assertNotIn("a second title", IP.summary_page({}, "reader1"))
        self.assertIsNone(IP.export_json("reader1"))
        self.assertNotIn("<th>read by</th>", IP.queue_page({}, "reader1"))
        self.assertIn("<th>read by</th>", IP.queue_page({}, "teamlead"))
        self.draft("reader2", self.n1, self.R, {"is": "poem", "note": "reader2 is still thinking"}, auto=True)
        for page in (IP.item_page(self.n1, {}, "reader1"), IP.item_page(self.n1, {}, "teamlead"), IP.summary_page({}, "teamlead"), IP.export_json("teamlead")):
            self.assertNotIn("still thinking", page)                                                # a draft is its reader's alone, even for a lead

    def test_a_lead_sees_them_all_and_adjudicates(self):
        for lead in ("teamlead", "admin1"):                                                           # named in the queue; an administrator of the site
            page = IP.item_page(self.n1, {}, lead)
            for s in ("Other readings of this", "one long story", "a second title on scan 22", "Save as adjudication"):
                self.assertIn(s, page)
        self.assertIn("Records the readers read differently", IP.summary_page({}, "teamlead"))
        self.draft("teamlead", self.n1, self.R, {"is": "several", "note": "my own draft"}, auto=True)
        code, a = self.read("teamlead", self.n1, self.R, {"is": "several", "note": "two stories; split"}, role="adjudication")
        self.assertEqual((code, a["role"]), (200, "adjudication"))
        cur = IP.current()
        self.assertEqual(cur[("teamlead", "adjudication", "record:" + self.R)]["j"]["is"], "several")
        self.assertNotIn(("teamlead", "reading", "record:" + self.R), cur)                             # the lead's own reading is a line of its own, not yet made …
        self.assertEqual(IP.working("teamlead", "record:" + self.R)[1]["j"]["note"], "my own draft")   # … and its draft is as it was
        exp = json.loads(IP.export_json("teamlead"))
        self.assertEqual((exp["queue"], len(exp["readings"]), exp["versions_in_the_log"], exp["open_drafts_not_included"]), (self.q["name"], 3, 3, 1))
        self.assertIn("(adjudication)", IP.summary_page({}, "teamlead"))

    def test_assignments_limit_a_queue_and_the_blind_mode_is_closed_until_it_is_built(self):
        json.dump({"reader1": {"items": [1, 2, self.n1]}, "reader3": {"items": [1, 2], "mode": "blind"}, "teamlead": {"items": [1], "mode": "blind"}}, open(IP.assignments_path(), "w"))
        IP._CACHE.clear()
        self.assertEqual([it["n"] for it in IP.visible_items("reader1")], [1, 2, self.n1])
        self.assertEqual(len(IP.visible_items("reader2")), len(self.q["items"]))                   # no share named: the whole queue
        self.assertEqual(len(IP.visible_items("teamlead")), len(self.q["items"]))                     # a lead reads everything, whatever the file says
        self.assertIn("No such item in your queue", IP.item_page(3, {}, "reader1"))
        self.assertIn("3 items in your queue", IP.queue_page({}, "reader1"))
        self.assertEqual(self.read("reader1", 3, None, {}, override=True)[0], 400)                  # outside the share: not taken
        self.assertEqual((IP.reader_mode("reader1"), IP.reader_mode("reader3"), IP.reader_mode("teamlead")), ("inspection", "blind", "inspection"))
        for page in (IP.queue_page({}, "reader3"), IP.item_page(1, {}, "reader3")):
            self.assertIn("independent verification, in which the earlier judgments are hidden", page)
            self.assertNotIn("Argosy", page)                                                        # nothing of the item is shown
            self.assertNotIn("one long story", page)
        code, a = self.read("reader3", 1, None, {}, override=True)
        self.assertEqual(code, 400)
        self.assertIn("Independent verification is not served", a["error"])
        self.assertIn("Argosy", IP.item_page(1, {}, "teamlead"))


class Pages(Site):
    def test_no_queue_yet(self):
        os.remove(os.path.join(self.out, "queue.json"))
        IP._CACHE.clear()
        self.assertIn("No queue has been written", IP.queue_page({}, "teamlead"))
        self.assertIn("No queue has been written", IP.item_page(1, {}, "teamlead"))
        code, a = self.read("teamlead", 1, None, {})
        self.assertEqual(code, 400)
        self.assertIn("No queue is on this server", a["error"])
        self.assertEqual((IP.resume_url("teamlead"), IP.next_unread_url("teamlead")), ("/review/inspect", "/review/inspect"))

    def test_the_queue_page(self):
        page = IP.queue_page({}, "teamlead")
        for s in ("1.0rc-2026-12-27t", "A · Magazine issues without a story record", "B · Selected cases · missing", "C · Early magazines without a contents reading",
                  "Argosy — 1897-06", "/review/inspect/1'", "The inspection queue is a purposive collection of cases for review and correction. Independent evaluation samples will be designed "
                  "separately, with prior inspection and correction histories documented.</p>", "no story record of fifty words or more", "every correction is a proposal until the project lead approves it"):
            self.assertIn(s, page)
        self.assertLess(page.index("Argosy — 1897-06"), page.index("Argosy — 1897-09"))
        self.assertNotIn("documented..", page)
        self.assertNotIn("not a sample", page)
        self.assertEqual((IP._sentence("a line"), IP._sentence("A line."), IP._sentence(""), IP._sentence(None)), ("A line.", "A line.", "", ""))

    def test_an_issue_item(self):
        n = self.n["issue:adv_1930_01"]
        page = IP.item_page(n, {}, "teamlead")
        for s in (f"data-issue='adv_1930_01' data-pages='40' data-rec='adv_1930_01_a002' data-item='{n}' data-start='20'",       # the record named for the item opens, at its first scan
                  "/img/adv_1930_01/page_0020.png", "/issue/adv_1930_01/p/20", "The records of the issue</b> (2; 1 named for this item",
                  "Contents page</b> as the assembly read it: 4 entries", "no record begins at its place under its title", "class='iqgo' data-p='24'",
                  "Listed stories without a record at their place", "“Lost Gold”", "contents check by Team Lead on 2026-10-25: 3 right, 0 fixed, 1 missing",
                  "<p id='b-20-0' data-p='20' data-r='0'><span class='k'>20A</span>Text of scan 20, region A.</p>", "Your reading of this record", "Your reading of the issue",
                  "the text as released in the candidate", "https://archive.org/details/IA_adv_1930_01", "the record before", "id='iqfollow' checked", "class='noimgnote'",
                  "Nothing saved yet. What you enter is saved as a draft by itself.", "data-act='submit-go'", "data-act='draft'", "data-role='override'",
                  "<script type='application/json' id='iqlists'>", "a work that has no record of its own", "leave open</a>"):
            self.assertIn(s, page)
        self.assertEqual(page.count("<form class='iqform1'"), 2)                                    # two forms, each with its own data and its own saving
        self.assertEqual(page.count("<script type='application/json' class='iqdata'>"), 2)
        self.assertNotIn("method='POST'", page)                                                     # nothing on the page posts a form: the script saves
        lists = json.loads(page.split("<script type='application/json' id='iqlists'>")[1].split("</script>")[0])
        self.assertEqual((lists["item"], lists["record"], lists["can"], lists["max"], [k for k, _ in lists["kinds"]][:4], lists["certainty"]),
                         (n, "adv_1930_01_a002", True, IP.MAX_BODY, ["work", "split", "join", "missing"], ["sure", "probable", "uncertain"]))
        datas = [json.loads(x.split("</script>")[0]) for x in page.split("<script type='application/json' class='iqdata'>")[1:]]
        self.assertEqual(sorted((d["unit"], d["target"], d["user"], d["can"], d["lead"], d["completed"], d["draft"]) for d in datas),
                         [("issue", "issue:adv_1930_01", "teamlead", True, True, None, None), ("record", "record:adv_1930_01_a002", "teamlead", True, True, None, None)])
        other = IP.item_page(n, {"rec": ["adv_1930_01_a001"], "p": ["7"]}, "teamlead")                # another record of the issue, another page
        self.assertIn("data-rec='adv_1930_01_a001'", other)
        self.assertIn("data-start='7'", other)
        guest = IP.item_page(n, {}, "guest")
        self.assertNotIn("data-act='submit'", guest)
        self.assertNotIn("+ add a proposed correction", guest)
        self.assertIn("disabled", guest)
        self.assertIn("Reading needs a named account; guests can look.", guest)

    def test_a_closing_tag_in_a_note_does_not_break_the_page(self):
        n = self.n["issue:adv_1930_01"]
        self.draft("teamlead", n, None, {"note": "the page prints </script><b>bold</b> & more"}, auto=True)
        page = IP.item_page(n, {}, "teamlead")
        self.assertNotIn("</script><b>bold", page)
        data = [json.loads(x.split("</script>")[0]) for x in page.split("<script type='application/json' class='iqdata'>")[1:]]
        self.assertIn("the page prints </script><b>bold</b> & more", [d["j"].get("note") for d in data])

    def test_which_form_comes_first_on_an_issue_item(self):
        it = self.item("issue:wt_1934_05")
        n, named = it["n"], [f["record"] for f in it["focus"]]
        first = lambda page: "issue" if page.index("id='iqf-issue'") < page.index("id='iqf-record'") else "record"
        page = IP.item_page(n, {}, "teamlead")
        self.assertEqual(first(page), "record")                                                    # records named for the item wait: the record's form first
        self.assertIn("3 of the records named for the item wait to be read", page)
        for r in named:
            self.read("teamlead", n, r, {"is": "fragment"}, go="next")
        self.assertEqual(first(IP.item_page(n, {"rec": [named[2]], "listed": ["done"]}, "teamlead")), "issue")      # all read: the issue's form first
        self.assertEqual(first(IP.item_page(n, {}, "teamlead")), "issue")
        self.assertEqual(first(IP.item_page(n, {"rec": [named[0]]}, "teamlead")), "record")           # a record asked for: its form first
        self.assertIn("The item counts as read when the reading of the issue is marked as read", IP.item_page(n, {}, "teamlead"))
        self.assertEqual(first(IP.item_page(n, {}, "reader9")), "record")                          # another reader has read none of them
        bare = next(x for x in self.q["items"] if x["unit"] == "issue" and not x["focus"])         # an issue with no record named: the issue's form first
        self.assertEqual(first(IP.item_page(bare["n"], {}, "teamlead")), "issue")
        rec = next(x for x in self.q["items"] if x["unit"] == "record")
        self.assertNotIn("id='iqf-issue'", IP.item_page(rec["n"], {}, "teamlead"))                    # a record item has one form

    def test_the_last_scan_and_a_page_read_once(self):
        it = self.item("issue:adv_1930_01")
        recs = IP.sidecar("adv_1930_01")["records"]
        self.assertEqual(IP.last_scan("adv_1930_01", it, recs), 40)                                # the highest page image on the server
        IP.bind({"pages_of": lambda i: ["page_0001.jpg", "page_0002.jpg"]})                        # two images only: no page of the issue is out of reach
        self.assertEqual(IP.last_scan("adv_1930_01", it, recs), max(int(it["facts"]["pages"]), max(r["last"] or 0 for r in recs)))
        self.assertGreater(IP.last_scan("adv_1930_01", it, recs), 2)
        calls = []
        IP.bind({"page_regions": lambda iid, p: calls.append(p) or [{"bbox": [0, 0, 1, 1], "order": 0, "text": "t"}] * 3})
        self.assertEqual([(p, len(b)) for p, b in IP.boxes_by_page("x", {"fragments": ["8:0", "8:1", "8:2", "9:0-1"]})], [(8, 3), (9, 2)])
        self.assertEqual(calls, [8, 9])                                                            # a page is read once, however many regions the record has on it

    def test_a_record_item(self):
        n = self.n["record:adv_1930_02_a002"]                                                      # advertising inside a story
        page = IP.item_page(n, {}, "teamlead")
        self.assertEqual(page.count("<form class='iqform1'"), 1)                                    # the record's form only
        self.assertIn("<details class='iqbox' open><summary><b>the text as released in the candidate</b>", page)
        self.assertEqual(page.count("<p class='sell'"), 1)                                         # the paragraph that passes the selling test is shaded
        self.assertIn("SEND NO MONEY", page)
        other = IP.item_page(n, {"rec": ["adv_1930_02_a001"]}, "teamlead")
        self.assertIn("You are looking at another record of the issue", other)
        self.assertIn("marked merge_suspect: the contents page places inside it: “Hidden Story”", other)

    def test_the_text_is_the_candidates_and_the_live_record_is_said_to_be_live(self):
        rec = IP.sidecar("adv_1930_02")["by_id"]["adv_1930_02_a002"]
        text, src, warn = IP.record_text("adv_1930_02", rec)
        self.assertEqual((src, warn), ("release", ""))
        self.assertIn("SEND NO MONEY", text)
        os.rename(self.rel, self.rel + ".away")                                                    # the release file is not there: the live export, and a word on it
        d = os.path.join(self.data, "export", "corpus")
        os.makedirs(d)
        live = dict(next(r for r in self.records if r["story_id"] == "adv_1930_02_a002"), text="changed since", text_sha1="0" * 40)
        open(os.path.join(d, "adv_1930_02.jsonl"), "w").write(json.dumps(live) + "\n")
        text, src, warn = IP.record_text("adv_1930_02", rec)
        self.assertEqual((text, src), ("changed since", "live"))
        self.assertIn("differs from the candidate", warn)
        os.remove(os.path.join(d, "adv_1930_02.jsonl"))
        self.assertEqual(IP.record_text("adv_1930_02", rec)[1], "none")

    def test_a_page_for_the_viewer(self):
        d = IP.page_json("adv_1930_02", 22, {})
        self.assertEqual((d["width"], d["height"], d["n_pages"], len(d["boxes"])), (1000.0, 1400.0, 40, 2))
        self.assertEqual((d["boxes"][0]["o"], d["boxes"][0]["n"], d["boxes"][1]["o"]), ("adv_1930_02_a001", "22A", None))     # region A in the long record, the footer in none
        self.assertEqual([r["id"] for r in d["records"]], ["adv_1930_02_a001"])
        self.assertEqual(IP.page_json("adv_1930_02", 3, {})["records"], [])                        # a page of the issue no record has text on
        self.assertIsNone(IP.page_json("popular_1911_03", 5, {}))                                  # an issue the queue does not touch

    def test_wired_into_the_site(self):
        src = (ROOT / "webapp" / "app.py").read_text(encoding="utf-8")
        for s in ('APP_VERSION = "0.33.0"', "IP.bind(globals())", "IP.queue_page(qs, self.user, render=self._page)", "IP.item_page(int(m.group(1)), qs, self.user, render=self._page)",
                  "IP.handle_api(self._user(), self.rfile.read(ln) if ln > 0 else b\"\")", '("/review/inspect", "Inspection")', 'if path == "/review/inspect/api":',
                  "IP.resume_url(self.user)", "IP.next_unread_url(self.user)", "if ln > IP.MAX_BODY:"):
            self.assertTrue(s in src, s)
        self.assertNotIn("IP.handle_post", src)
        self.assertLess(src.index('if path == "/review/inspect/api":'), src.index("form = urllib.parse.parse_qs("))      # the saving call is read before any form is parsed

    def test_the_page_script(self):
        js = IP.JS
        for s in ("action:'draft'", "action:'submit'", "action:'discard'", "action:'position'", "window.localStorage", "NOT SAVED on the server", "Recovered: what you typed",
                  "need_override", "Mark the issue as read all the same", "flushOthers", "pagehide", "window.IQpick", "Nothing was saved and nothing was cut"):
            self.assertIn(s, js)
        self.assertNotIn("alert(", js)
        self.assertNotIn("confirm(", js)

    def test_fragments(self):
        self.assertEqual(list(IP.frag_keys({"fragments": ["8:2", "8:3-5", "m:17", "x", "9:0"]})), [(8, 2), (8, 3), (8, 5), (9, 0)])
        self.assertEqual((IP.box_name(8, 2), IP.box_name(8, 30)), ("8C", "8Z30"))


class SelfCheck(Site):
    """scripts/check_inspection.py, the check run on the server once the queue is built."""

    def test_the_check_saves_into_a_copy_and_leaves_everything_as_it_was(self):
        import check_inspection as C
        os.makedirs(os.path.join(self.root, "config"))
        json.dump({"issues": []}, open(os.path.join(self.root, "config", "corpus_issues.json"), "w"))
        self.read("reader1", 1, None, {"note": "a real reading, made before the check"}, override=True)
        before = tree(self.root, os.path.join(self.root, "nothing"))
        said = []
        self.assertEqual(C.run(IP, self.data, self.root, "teamlead", say=said.append), 0)
        self.assertEqual(tree(self.root, os.path.join(self.root, "nothing")), before)              # not a byte under the project changed, the real logs included
        self.assertEqual(IP.base(), self.out)                                                       # and the module reads the real folder again
        self.assertEqual(len(said), 3)
        self.assertTrue(all(x.startswith("SELF-CHECK ok — ") for x in said))
        for s in ("Item 1 is argosy_1897_06_oundvolume", "asked (1 named record(s) unread), then taken at the reader's word", "a note of 100,000 characters kept whole",
                  "readings.jsonl"):
            self.assertIn(s, " ".join(said))
        self.assertEqual(len(self.lines("readings.jsonl")), 1)

    def test_the_check_says_what_fails(self):
        import check_inspection as C
        with self.assertRaises(C.Failed) as e:
            C.run(IP, self.data, self.root, "reader1", say=lambda x: None)
        self.assertIn("reader1 is not a lead of this queue", str(e.exception))
        os.remove(os.path.join(self.out, "issues", "argosy_1897_06_oundvolume.json"))
        IP._SIDE.clear()
        with self.assertRaises(Exception):
            C.run(IP, self.data, self.root, "teamlead", say=lambda x: None)
        self.assertEqual(IP.base(), self.out)
        os.remove(os.path.join(self.out, "queue.json"))
        IP._CACHE.clear()
        with self.assertRaises(C.Failed) as e:
            C.run(IP, self.data, self.root, "teamlead", say=lambda x: None)
        self.assertIn("no queue is written", str(e.exception))


if __name__ == "__main__":
    import unittest
    unittest.main()
