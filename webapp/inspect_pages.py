"""The inspection queue (site v0.33.0): reading a release candidate on the site, item by item.

One sequential queue — the magazine issues without a story record, selected cases of what goes wrong in the
reconstruction, the early magazines whose contents page was not read — with the scan, the contents page and the
extracted text side by side. Each reader reads independently; a lead can adjudicate.

  /review/inspect                 the queue: the blocks, every item with the reader's own state, where to resume
  /review/inspect/<n>             item n: the scan (any page of the issue, the record's regions marked), the records
                                  of the issue, the contents page as the assembly read it, the record's text region
                                  by region and as released, what is already known of it, and the reader's forms
  /review/inspect/page/<issue>/<p>.json   one page for the viewer: its regions and the records they belong to
  /review/inspect/summary         what the readings say so far: the judgments and the corrections proposed
  /review/inspect/export.json     every reading that stands, for the record (leads)

**A reading changes nothing in the corpus.** Saving writes three files under data/review/inspection/ and nothing
else: readings.jsonl (append-only: one line each time a form is marked as read; a later change is a new version and
the earlier lines stay), drafts.jsonl (append-only: the reader's working copies, kept apart from completed readings)
and positions.json (each reader's place). The corrections a reading proposes are words in that log until a person
approves them and a separate step applies them.

The queue is a file, data/review/inspection/queue.json, written by scripts/build_inspection_queue.py from a release
candidate; issues/<issue>.json beside it lists each queued issue's records and where their lines lie in the release
files, so the text shown is the candidate's own (the live record is shown, and said to be, when the release file is
not there). The queue file carries its purpose ("purpose"); the queue page shows it.

Readers. A reading is kept under the reader's account, and a reader sees only their own. An account named in the
queue's "leads", or an administrator, also sees the other readers' readings of an item — folded, to be opened after
their own — and can save an adjudication, which is a reading with role "adjudication" kept beside the readers'.
data/review/inspection/assignments.json, when present ({"<account>": {"items": [1, 2, …]}}), limits a reader's queue
to their items.

Bound to the site's helpers with bind(globals()) from app.py, like the other page modules.
"""
import hashlib
import json
import os
import re
import threading
import time
import urllib.parse
from collections import Counter, OrderedDict

_G = {}
_CACHE = {}
_SIDE = OrderedDict()
_LOCK = threading.Lock()

# ---- what a reader can say of a record -------------------------------------------------------------------------
RECORD_IS = (("story", "a story or a serial instalment, whole"),
             ("fragment", "a piece of a story (the rest is elsewhere or missing)"),
             ("several", "more than one piece in one record"),
             ("true_story", "narrative presented as true"),
             ("feature", "an article or feature, not a story"),
             ("department", "a department, letters, editorial matter"),
             ("poem", "a poem"),
             ("paratext", "advertisement, house matter, contents, cover"),
             ("unclear", "cannot tell"))
START = (("ok", "right"), ("early", "begins before the piece (foreign text at the head)"), ("late", "begins after the piece's start (the head is missing)"), ("unclear", "cannot tell"))
END = (("ok", "right"), ("short", "stops before the piece ends (the rest is missing or elsewhere)"), ("long", "runs past the piece's end (foreign text at the foot)"), ("unclear", "cannot tell"))
RECORD_PROBLEMS = (("paratext", "advertisement or other paratext inside the text"), ("order", "text out of reading order"), ("gap", "text missing in the middle"),
                   ("repeat", "text repeated"), ("ocr", "reading (OCR) errors that hinder reading"), ("title", "title wrong or missing"),
                   ("author", "author wrong or missing"), ("serial", "serial part or link wrong"))
OCR_READ = (("clean", "reads cleanly"), ("some", "some errors, readable"), ("hard", "hard to read"), ("lost", "unreadable in places"))
# a proposed correction: one entry per thing proposed, as many as the reader needs; every field may be left open
PROPOSAL_KINDS = (("work", "a work on these pages — title, author, class and pages as they should be"),
                  ("split", "split the record: a new piece begins at the place given"),
                  ("join", "join with another record"),
                  ("missing", "a work that has no record of its own"),
                  ("advertisement", "advertising or other paratext to take out of the text"),
                  ("serial", "a serial connection: its part, the part before or after"),
                  ("retype", "change the classification"),
                  ("metadata", "correct the title or the author as printed"),
                  ("reread", "pages to be read (OCR) again"),
                  ("other", "other — say what in the note"))
PROPOSAL_SHORT = {"work": "work", "split": "split", "join": "join", "missing": "missing work", "advertisement": "advertisement", "serial": "serial",
                  "retype": "reclassify", "metadata": "title/author", "reread": "read again", "other": "other"}
CERTAINTY = (("sure", "sure"), ("probable", "probable"), ("uncertain", "uncertain"))
TYPES = ("story", "poem", "feature", "letters", "house", "ad", "toc", "other")

# ---- what a reader can say of an issue --------------------------------------------------------------------------
ISSUE_IS = (("as_recorded", "the issue it is recorded as (title and date)"), ("other_issue", "another issue or date than recorded"),
            ("not_issue", "not one magazine issue (a book, a bound volume, an excerpt, other)"), ("unclear", "cannot tell"))
CONTENTS = (("none", "the issue has no contents page"), ("unread", "a contents page the machine did not read"), ("read", "a contents page, read right"),
            ("misread", "a contents page, read wrongly"), ("unclear", "cannot tell"))
ISSUE_PROBLEMS = (("missing", "stories without a record"), ("as_features", "stories typed as features"), ("merged", "stories merged in one record"),
                  ("fragmented", "stories in pieces"), ("paratext", "advertising inside stories"), ("serial", "serial parts not linked"),
                  ("ocr", "reading (OCR) hinders use"), ("pages", "pages missing, repeated or out of order"), ("identity", "title or date of the issue wrong"),
                  ("duplicate", "the same issue as another item"))
OVERALL = (("usable", "usable as it stands"), ("minor", "usable after small corrections"), ("reassemble", "needs to be assembled or read again"),
           ("leave", "should leave the corpus"), ("unclear", "cannot tell"))
ROLES = ("reading", "adjudication")
MODES = ("inspection", "blind")       # "blind": independent verification with the earlier judgments hidden — designed, not served yet
MAX_BODY = 2_000_000                  # bytes of one saving; a longer one is refused whole and said so, never cut


def bind(g):
    _G.update(g)


def _esc(s):
    return _G["esc"]("" if s is None else s)


def base():
    return os.path.join(_G["DATA"], "review", "inspection")


def queue_path():
    return os.path.join(base(), "queue.json")


def readings_path():
    return os.path.join(base(), "readings.jsonl")


def drafts_path():
    return os.path.join(base(), "drafts.jsonl")


def positions_path():
    return os.path.join(base(), "positions.json")


def assignments_path():
    return os.path.join(base(), "assignments.json")


def _sig(p):
    try:
        st = os.stat(p)
        return (st.st_mtime_ns, st.st_size)
    except OSError:
        return None


def _cached(key, path, loader):
    sig = _sig(path)
    hit = _CACHE.get(key)
    if hit and hit[0] == sig:
        return hit[1]
    try:
        val = loader(path) if sig else None
    except Exception:
        val = None
    _CACHE[key] = (sig, val)
    return val


def _load_queue(p):
    with open(p, encoding="utf-8") as f:
        q = json.load(f)
    q["by_n"] = {it["n"]: it for it in q.get("items", [])}
    q["by_id"] = {it["id"]: it for it in q.get("items", [])}
    return q


def queue():
    return _cached("queue", queue_path(), _load_queue)


def _load_jsonl(p):
    rows = []
    with open(p, encoding="utf-8") as f:
        for line in f:
            try:
                rows.append(json.loads(line))
            except Exception:
                pass
    return rows


def _log(key, path):
    """The lines of a log that only ever grows, oldest first. When the file has grown since it was last read, only the
    new part is read; when it is shorter or another file, all of it."""
    try:
        st = os.stat(path)
    except OSError:
        _CACHE.pop(key, None)
        return []
    hit = _CACHE.get(key)
    if hit and hit[0] == path and hit[1] == st.st_ino and hit[2] == st.st_size:
        return hit[3]
    pos, rows = (hit[2], hit[3]) if hit and hit[0] == path and hit[1] == st.st_ino and hit[2] < st.st_size else (0, [])
    rows = list(rows)
    with open(path, "rb") as f:
        f.seek(pos)
        chunk = f.read()
    end = chunk.rfind(b"\n") + 1                             # a line still being written is left for the next reading
    for line in chunk[:end].splitlines():
        try:
            rows.append(json.loads(line.decode("utf-8")))
        except Exception:
            pass
    _CACHE[key] = (path, st.st_ino, pos + end, rows)
    return rows


def readings():
    """Every completed reading, oldest first: one line per time a reader marked an issue or record as read."""
    return _log("readings", readings_path())


def drafts():
    """Every line of the draft log, oldest first: the working copies, saved by the page as the reader types."""
    return _log("drafts", drafts_path())


def positions():
    def load(p):
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    d = _cached("positions", positions_path(), load)
    return d if isinstance(d, dict) else {}


def assignments():
    def load(p):
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    a = _cached("assignments", assignments_path(), load)
    return a if isinstance(a, dict) else {}


def is_lead(user):
    if not user or user == "guest":
        return False
    q = queue() or {}
    try:
        admin = bool(_G["is_admin"](user))
    except Exception:
        admin = False
    return admin or user in (q.get("leads") or [])


def visible_items(user):
    """The items of a reader's queue, in order: all of them, or the reader's share when assignments.json names it."""
    q = queue()
    if not q:
        return []
    its = q.get("items", [])
    mine = assignments().get(user or "")
    if isinstance(mine, dict) and isinstance(mine.get("items"), list) and not is_lead(user):
        want = set(mine["items"])
        its = [it for it in its if it["n"] in want]
    return its


def target_of(it):
    return it["id"]                      # "issue:<id>" or "record:<id>"


def current(rows=None):
    """(reader, role, target) -> the completed reading that stands (the last one the reader marked as read)."""
    out = {}
    for r in (readings() if rows is None else rows):
        out[(r.get("user"), r.get("role") or "reading", r.get("target"))] = r
    return out


def history(user, role, target):
    """Every completed reading of a target by a reader, oldest first. Nothing is ever taken out of it."""
    return [r for r in readings() if r.get("user") == user and (r.get("role") or "reading") == role and r.get("target") == target]


def open_drafts(rows=None):
    """(reader, role, target) -> the draft that is open: the last line of the draft log for it, unless that line closes
    the draft (the reader marked it as read, discarded it, or typed it back to the completed reading)."""
    out = {}
    for r in (drafts() if rows is None else rows):
        k = (r.get("user"), r.get("role") or "reading", r.get("target"))
        if r.get("state") == "open":
            out[k] = r
        else:
            out.pop(k, None)
    return out


def working(user, target, role="reading"):
    """(the completed reading that stands, the open draft) for a reader's form. A draft never replaces a completed
    reading: the completed one stands until the reader marks the form as read again."""
    comp = current().get((user, role, target))
    draft = open_drafts().get((user, role, target))
    if draft and comp and comp.get("from_draft") == draft.get("id"):
        draft = None                     # the line that closes it was not written (a crash between the two lines)
    return comp, draft


def draft_savings(user, target, role="reading"):
    return sum(1 for r in drafts() if r.get("user") == user and (r.get("role") or "reading") == role and r.get("target") == target and r.get("state") == "open")


def reader_mode(user):
    """"inspection" (everything is shown), or "blind" when the reader's assignment says so and the reader is not a lead."""
    mine = assignments().get(user or "")
    if isinstance(mine, dict) and mine.get("mode") == "blind" and not is_lead(user):
        return "blind"
    return "inspection"


# ---- the issue's records and their text -------------------------------------------------------------------------

def sidecar(iid):
    """issues/<issue>.json: the queued issue's records without their text, by reading order; None when not queued."""
    p = os.path.join(base(), "issues", iid + ".json")
    sig = _sig(p)
    if not sig:
        return None
    hit = _SIDE.get(iid)
    if hit and hit[0] == sig:
        _SIDE.move_to_end(iid)
        return hit[1]
    try:
        with open(p, encoding="utf-8") as f:
            d = json.load(f)
    except Exception:
        return None
    d["by_id"] = {r["id"]: r for r in d.get("records", [])}
    owner = {}
    for k, r in enumerate(d.get("records", [])):
        for pno, reg in frag_keys(r):
            owner.setdefault(pno, {}).setdefault(reg, k)
    d["owner"] = owner
    _SIDE[iid] = (sig, d)
    while len(_SIDE) > 8:
        _SIDE.popitem(last=False)
    return d


def frag_keys(rec):
    """The (scan, region) pairs of a record's fragments ("8:2", "8:2-3"); a manual segment ("m:…") has none."""
    for fr in rec.get("fragments") or []:
        try:
            pno, regs = str(fr).split(":", 1)
            pno = int(pno)
        except ValueError:
            continue
        for x in regs.split("-"):
            if x.isdigit():
                yield pno, int(x)


def release_record(rec):
    """The record's own line in the release files (with its text), or None when the file or the line is not there."""
    q = queue() or {}
    d = q.get("release_dir")
    if not d or rec.get("offset") is None:
        return None
    p = os.path.join(d if os.path.isabs(d) else os.path.join(_G["ROOT"], d), str(rec.get("file")) + ".jsonl")
    try:
        with open(p, "rb") as f:
            f.seek(rec["offset"])
            r = json.loads(f.read(rec["length"]))
        return r if r.get("story_id") == rec.get("id") else None
    except Exception:
        return None


def live_record(iid, sid):
    p = os.path.join(_G["DATA"], "export", "corpus", iid + ".jsonl")
    try:
        with open(p, encoding="utf-8") as f:
            for line in f:
                if sid in line:
                    r = json.loads(line)
                    if r.get("story_id") == sid:
                        return r
    except Exception:
        pass
    return None


def record_text(iid, rec):
    """(text, where it comes from, a warning or '')."""
    r = release_record(rec)
    if r is not None:
        return r.get("text") or "", "release", ""
    r = live_record(iid, rec["id"])
    if r is not None:
        warn = "" if r.get("text_sha1") == rec.get("text_sha1") else "The live record's text differs from the candidate's (it was changed after the candidate was written)."
        return r.get("text") or "", "live", warn
    return "", "none", "The record's text is not on this server (neither the release file nor the live export)."


def boxes_by_page(iid, rec):
    """[(scan, [(region, text), …]), …] in the record's reading order."""
    out, pages = [], {}
    for pno, reg in frag_keys(rec):
        if pno not in pages:                                 # a long record has many regions on a page: the page is read once
            pages[pno] = _G["page_regions"](iid, pno)
        regs = pages[pno]
        text = (regs[reg].get("text") or "") if 0 <= reg < len(regs) else ""
        if not out or out[-1][0] != pno:
            out.append((pno, []))
        out[-1][1].append((reg, text))
    return out


def box_name(pno, reg):
    return f"{pno}{chr(65 + reg) if reg < 26 else 'Z' + str(reg)}"


def page_json(iid, pno, qs):
    """One page for the viewer: size, regions (box, record, label, the first words), the records on it."""
    sc = sidecar(iid)
    if not sc:
        return None
    lay = _G["layout_of"](iid, pno) or {}
    regs = _G["page_regions"](iid, pno)
    owner = sc["owner"].get(pno, {})
    recs = sc.get("records", [])
    boxes, seen, on = [], [], []
    for i, r in enumerate(regs):
        bb = r.get("bbox")
        if not bb or len(bb) != 4:
            continue
        k = owner.get(i)
        rid = recs[k]["id"] if k is not None else None
        if k is not None and k not in seen:
            seen.append(k)
        boxes.append({"i": i, "n": box_name(pno, i), "b": [round(float(x), 1) for x in bb], "o": rid, "l": r.get("label") or "",
                      "t": " ".join(str(r.get("text") or "").split())[:240]})
    for k in seen:
        r = recs[k]
        on.append({"id": r["id"], "type": r.get("type"), "title": (r.get("title") or "")[:90], "n_words": r.get("n_words"), "first": r.get("first"), "last": r.get("last")})
    return {"issue": iid, "page": pno, "width": lay.get("width") or 1000, "height": lay.get("height") or 1400, "boxes": boxes, "records": on,
            "n_pages": len(_G["pages_of"](iid))}


# ---- saving ----------------------------------------------------------------------------------------------------

class Refused(Exception):
    """A saving that is not taken. The message says why, in words for the reader; nothing is written."""


def _line(v, what):
    """A one-line text as typed, without the blanks around it. It is never shortened."""
    if v is None:
        return ""
    if isinstance(v, bool) or not isinstance(v, (str, int, float)):
        raise Refused(f"{what}: text expected")
    return str(v).strip()


def _note(v, what):
    """A text of any length, kept whole: only the line ends are made uniform and the blanks at its very end dropped."""
    if v is None:
        return ""
    if not isinstance(v, str):
        raise Refused(f"{what}: text expected")
    return v.replace("\r\n", "\n").replace("\r", "\n").rstrip()


def _choice(v, options, what):
    if v in (None, ""):
        return None
    if not isinstance(v, str) or v not in dict(options):
        raise Refused(f"{what}: {str(v)[:40]!r} is not one of the page's choices")
    return v


def _choices(v, options, what):
    if v in (None, ""):
        return []
    if not isinstance(v, list):
        raise Refused(f"{what}: a list expected")
    known = dict(options)
    for x in v:
        if not isinstance(x, str) or x not in known:
            raise Refused(f"{what}: {str(x)[:40]!r} is not one of the page's choices")
    return [k for k, _ in options if k in v]


def _count(v, what):
    """A whole number, or nothing."""
    s = _line(v, what)
    if not s:
        return None
    if not (s.isascii() and s.isdigit()):
        raise Refused(f"{what}: a whole number expected, not {s[:20]!r}")
    return int(s)


def _scan(v, what):
    """A scan as the reader gave it: a number when it is one, otherwise the text as typed (a doubt is not thrown away)."""
    s = _line(v, what)
    if not s:
        return None
    return int(s) if s.isascii() and s.isdigit() else s


def _proposals(v):
    """The proposed corrections as stored. Any field may be empty; an entry with nothing in it is not kept."""
    if v in (None, ""):
        return []
    if not isinstance(v, list):
        raise Refused("the proposed corrections: a list expected")
    out = []
    for i, p in enumerate(v, 1):
        w = f"proposed correction {i}"
        if not isinstance(p, dict):
            raise Refused(f"{w}: not in the expected form")
        rs = p.get("ranges") or []
        if not isinstance(rs, list):
            raise Refused(f"{w}: its page ranges are not a list")
        ranges = []
        for r in rs:
            if not isinstance(r, dict):
                raise Refused(f"{w}: a page range is not in the expected form")
            g = {"from": _scan(r.get("from"), w + ", from scan"), "from_region": _line(r.get("from_region"), w + ", from region"),
                 "to": _scan(r.get("to"), w + ", to scan"), "to_region": _line(r.get("to_region"), w + ", to region")}
            if any(x not in (None, "") for x in g.values()):
                ranges.append(g)
        e = {"kind": _choice(p.get("kind"), PROPOSAL_KINDS, w + ", what is proposed"), "title": _line(p.get("title"), w + ", title"),
             "author": _line(p.get("author"), w + ", author"), "type": _choice(p.get("type"), tuple((t, t) for t in TYPES), w + ", classification"),
             "ranges": ranges, "related": _line(p.get("related"), w + ", other record"), "part": _line(p.get("part"), w + ", part"),
             "of": _line(p.get("of"), w + ", of"), "certainty": _choice(p.get("certainty"), CERTAINTY, w + ", how sure"),
             "note": _note(p.get("note"), w + ", note")}
        if any(e.values()):
            out.append(e)
    return out


def judgment(j, unit):
    """The reading as stored, from what the page sent. Every text is kept whole; a value outside the page's own lists
    is refused (Refused) and nothing is written — it is never dropped silently."""
    if j is None:
        j = {}
    if not isinstance(j, dict):
        raise Refused("the reading is not in the expected form")
    if unit == "record":
        out = {"is": _choice(j.get("is"), RECORD_IS, "what it is"), "start": _choice(j.get("start"), START, "its start"),
               "end": _choice(j.get("end"), END, "its end"), "problems": _choices(j.get("problems"), RECORD_PROBLEMS, "what is wrong with it"),
               "ocr": _choice(j.get("ocr"), OCR_READ, "how the text reads")}
    else:
        out = {"is": _choice(j.get("is"), ISSUE_IS, "the item is"), "contents": _choice(j.get("contents"), CONTENTS, "its contents page"),
               "contents_scan": _scan(j.get("contents_scan"), "the contents page is at scan"),
               "stories_seen": _count(j.get("stories_seen"), "stories you find in the issue"),
               "stories_without_record": _count(j.get("stories_without_record"), "stories without a record of their own"),
               "problems": _choices(j.get("problems"), ISSUE_PROBLEMS, "what is wrong in the issue"), "overall": _choice(j.get("overall"), OVERALL, "as a whole")}
    out["nothing_to_correct"] = j.get("nothing_to_correct") is True
    out["confidence"] = _choice(j.get("confidence"), CERTAINTY, "how sure you are")
    out["proposals"] = _proposals(j.get("proposals"))
    out["note"] = _note(j.get("note"), "note")
    return out


def is_blank(j):
    """Nothing entered at all (a count of 0 is something entered)."""
    return not any(v not in (None, "", [], False) for v in (j or {}).values())


def _target(user, d):
    """(item, issue, unit, target, record, the record's checksum in the candidate) of what the page sent, or Refused."""
    q = queue()
    if not q:
        raise Refused("No queue is on this server.")
    try:
        n = int(d.get("item"))
    except (TypeError, ValueError):
        raise Refused("The page did not say which item this is.")
    it = q["by_n"].get(n)
    if not it or (not is_lead(user) and n not in {x["n"] for x in visible_items(user)}):
        raise Refused("That item is not in your queue.")
    if reader_mode(user) == "blind":
        raise Refused("Independent verification is not served by this version of the site yet.")
    iid = it["issue"]
    if d.get("unit") == "issue":
        if it["unit"] != "issue":
            raise Refused("This item is a single record; it has no reading of the issue.")
        return it, iid, "issue", "issue:" + iid, None, None
    if d.get("unit") != "record":
        raise Refused("The page did not say whether this is a reading of a record or of the issue.")
    sid = d.get("record")
    rec = ((sidecar(iid) or {}).get("by_id") or {}).get(sid) if isinstance(sid, str) else None
    if not rec:
        raise Refused("That record is not a record of this item's issue.")
    return it, iid, "record", "record:" + sid, sid, rec.get("text_sha1")


def _p(d):
    try:
        p = int(d.get("p"))
        return p if p > 0 else None
    except (TypeError, ValueError):
        return None


def _new_id(*parts):
    return hashlib.sha1(("|".join(str(x) for x in parts) + f"|{time.time_ns()}").encode("utf-8")).hexdigest()[:12]


def _now():
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def _append(path, row):
    """One line at the end of a log, written through to the disk before the page is told it is saved."""
    os.makedirs(base(), exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
        f.flush()
        os.fsync(f.fileno())


def _where(q, it, iid, unit, target, sid, sha):
    return {"queue": q.get("name"), "release": q.get("release"), "item": it["n"], "item_id": it["id"], "target": target, "unit": unit,
            "issue": iid, "record": sid, "text_sha1": sha}


def unread_named(user, it, cur=None):
    """The records named for an issue item that the reader has not marked as read, in the item's order."""
    cur = current() if cur is None else cur
    return [f["record"] for f in it.get("focus", []) if (user, "reading", "record:" + f["record"]) not in cur]


def save_draft(user, d):
    """The working copy of a form, as one line of the draft log. It never touches a completed reading: that one stands,
    and counts as read, until the reader marks the form as read again. No line is written when nothing changed."""
    it, iid, unit, target, sid, sha = _target(user, d)
    j = judgment(d.get("j"), unit)
    q = queue()
    with _LOCK:
        comp, draft = working(user, target)
        if comp and comp.get("j") == j:                      # typed back to the completed reading: no draft is open any more
            if draft:
                ts = _now()
                _append(drafts_path(), {"id": _new_id(ts, user, target, "reverted"), "ts": ts, "user": user, "role": "reading", "state": "reverted",
                                        "closes": draft["id"], **_where(q, it, iid, unit, target, sid, sha)})
            return {"ok": True, "saved": None, "unchanged": True, "completed": _brief(comp)}
        if (draft and draft.get("j") == j) or (not draft and not comp and is_blank(j)):
            return {"ok": True, "saved": "draft" if draft else None, "unchanged": True, "id": (draft or {}).get("id"), "ts": (draft or {}).get("ts"),
                    "completed": _brief(comp)}
        ts = _now()
        row = {"id": _new_id(ts, user, target, "draft"), "ts": ts, "user": user, "role": "reading", "state": "open", "auto": d.get("auto") is True,
               "base": comp["id"] if comp else None, "p": _p(d), **_where(q, it, iid, unit, target, sid, sha), "j": j}
        _append(drafts_path(), row)
    return {"ok": True, "saved": "draft", "id": row["id"], "ts": row["ts"], "completed": _brief(comp)}


def _brief(row):
    return {"id": row["id"], "ts": row["ts"], "version": row.get("version")} if row else None


def submit(user, d):
    """A reading marked as read: one line of the readings log (and the line that closes its draft). Every earlier
    version stays in the log. Returns (HTTP status, answer); 409 asks for the reader's word before an issue is marked
    as read while records named for it are not."""
    it, iid, unit, target, sid, sha = _target(user, d)
    role = "reading"
    if d.get("role") == "adjudication":
        if not is_lead(user):
            raise Refused("Only a lead saves an adjudication.")
        role = "adjudication"
    j = judgment(d.get("j"), unit)
    q = queue()
    with _LOCK:
        cur = current()
        waiting = unread_named(user, it, cur) if unit == "issue" and role == "reading" else []
        if waiting and d.get("override") is not True:
            by_id = (sidecar(iid) or {}).get("by_id") or {}
            return 409, {"ok": False, "need_override": True, "unread": [{"record": r, "title": (by_id.get(r) or {}).get("title") or "(untitled)",
                                                                            "type": (by_id.get(r) or {}).get("type")} for r in waiting]}
        prev = cur.get((user, role, target))
        draft = working(user, target)[1] if role == "reading" else None
        ts = _now()
        row = {"id": _new_id(ts, user, role, target), "ts": ts, "user": user, "role": role, "status": "done", "mode": reader_mode(user),
               **_where(q, it, iid, unit, target, sid, sha), "version": len(history(user, role, target)) + 1,
               "revises": prev["id"] if prev else None, "based_on": d.get("seen") if isinstance(d.get("seen"), str) else None,
               "from_draft": draft["id"] if draft else None, "p": _p(d), "j": j}
        if waiting:
            row["override_unread"] = waiting                 # marked as read with these named records unread, at the reader's word
        _append(readings_path(), row)
        if draft:
            _append(drafts_path(), {"id": _new_id(ts, user, target, "submitted"), "ts": ts, "user": user, "role": "reading", "state": "submitted",
                                    "closes": draft["id"], "reading": row["id"], **_where(q, it, iid, unit, target, sid, sha)})
    out = {"ok": True, "saved": "reading", "id": row["id"], "ts": row["ts"], "version": row["version"], "revises": row["revises"], "role": role,
           "elsewhere": bool(prev and row["based_on"] and row["based_on"] != prev["id"])}
    if d.get("go") == "next" and role == "reading":
        out["next"] = where_next(user, it, unit, sid, row["id"])
    return 200, out


def discard_draft(user, d):
    """The open draft of a form is closed; the completed reading, if there is one, is what the form shows again. The
    draft's lines stay in the log."""
    it, iid, unit, target, sid, sha = _target(user, d)
    q = queue()
    with _LOCK:
        comp, draft = working(user, target)
        if draft:
            ts = _now()
            _append(drafts_path(), {"id": _new_id(ts, user, target, "discarded"), "ts": ts, "user": user, "role": "reading", "state": "discarded",
                                    "closes": draft["id"], **_where(q, it, iid, unit, target, sid, sha)})
    return {"ok": True, "discarded": bool(draft), "completed": _brief(comp)}


def where_next(user, it, unit, sid, saved):
    """After "mark as read, go on": the next record named for the item that is not read; then the reading of the
    issue; then the next item of the reader's queue that is not read (after this one, else the first)."""
    cur = current()
    here = f"/review/inspect/{it['n']}"
    if unit == "record" and it["unit"] == "issue" and (user, "reading", "issue:" + it["issue"]) not in cur:
        todo = unread_named(user, it, cur)
        if todo:
            return here + "?" + urllib.parse.urlencode({"saved": saved, "rec": todo[0]})
        return here + "?" + urllib.parse.urlencode({"saved": saved, "rec": sid, "listed": "done"}) + "#iqf-issue"
    unread = [x["n"] for x in visible_items(user) if (user, "reading", target_of(x)) not in cur and x["n"] != it["n"]]
    later = [n for n in unread if n > it["n"]] or unread
    if later:
        return f"/review/inspect/{later[0]}?" + urllib.parse.urlencode({"saved": saved})
    return "/review/inspect?" + urllib.parse.urlencode({"saved": saved, "end": "1"})


def save_position(user, d):
    """Where the reader is — item, record, scan — so that the next session can begin there. One small file, the
    reader's own entry replaced; it is not a judgment and has no history."""
    q = queue()
    if not q:
        raise Refused("No queue is on this server.")
    try:
        it = q["by_n"].get(int(d.get("item")))
    except (TypeError, ValueError):
        it = None
    if not it:
        raise Refused("No such item.")
    sid = d.get("record") if isinstance(d.get("record"), str) else None
    if sid and sid not in ((sidecar(it["issue"]) or {}).get("by_id") or {}):
        sid = None
    row = {"queue": q.get("name"), "item": it["n"], "item_id": it["id"], "issue": it["issue"], "record": sid, "p": _p(d), "ts": _now()}
    with _LOCK:
        try:
            with open(positions_path(), encoding="utf-8") as f:
                allp = json.load(f)
        except Exception:
            allp = {}
        if not isinstance(allp, dict):
            allp = {}
        allp[user] = row
        os.makedirs(base(), exist_ok=True)
        tmp = positions_path() + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(allp, f, ensure_ascii=False, indent=1)
        os.replace(tmp, positions_path())
        _CACHE.pop("positions", None)
    return {"ok": True}


def position(user):
    """Where the reader last was, when that item is still in the reader's queue; None otherwise."""
    q = queue()
    p = positions().get(user or "")
    if not q or not isinstance(p, dict) or p.get("queue") != q.get("name"):
        return None
    it = q["by_id"].get(p.get("item_id"))
    if not it or (not is_lead(user) and it["n"] not in {x["n"] for x in visible_items(user)}):
        return None
    return dict(p, item=it["n"])


def handle_api(user, raw):
    """One call of the page's script: {"action": "draft" | "submit" | "discard" | "position", …}. Returns (HTTP status,
    answer). It writes at most the lines named in the functions above, all under data/review/inspection/; nothing in
    the corpus is opened for writing here or anywhere in this module."""
    if not user or user == "guest":
        return 403, {"ok": False, "error": "Reading needs a named account; you are not logged in under one.", "login": True}
    if len(raw) > MAX_BODY:
        return 413, {"ok": False, "too_long": True, "size": len(raw), "limit": MAX_BODY,
                     "error": f"This reading is {len(raw):,} bytes long; the server takes up to {MAX_BODY:,} in one saving. Nothing was saved and nothing was cut."}
    try:
        d = json.loads(raw.decode("utf-8"))
        assert isinstance(d, dict)
    except Exception:
        return 400, {"ok": False, "error": "The page sent something that could not be read; nothing was saved."}
    try:
        action = d.get("action")
        if action == "position":
            return 200, save_position(user, d)
        if action == "draft":
            return 200, save_draft(user, d)
        if action == "submit":
            return submit(user, d)
        if action == "discard":
            return 200, discard_draft(user, d)
    except Refused as e:
        return 400, {"ok": False, "error": str(e) + " Nothing was saved."}
    return 400, {"ok": False, "error": "The page asked for something this server does not know; nothing was saved."}


# ---- the queue page --------------------------------------------------------------------------------------------

CSS = """
<style>
.wrap{max-width:1780px}
.iqtop{display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin:8px 0 10px}
.iqtop a.b,.iqbtn{font-size:13.5px;padding:5px 12px;border:1px solid var(--grid2);background:var(--surface);border-radius:8px;text-decoration:none;color:inherit;cursor:pointer;font-family:inherit}
.iqtop a.b.go,.iqbtn.go{background:var(--okbg)}
.iqtop a.b.off{opacity:.4;pointer-events:none}
.iq{display:grid;grid-template-columns:minmax(330px,36%) minmax(0,1fr) 372px;gap:12px;align-items:start}
.iqscan{position:sticky;top:6px;max-height:calc(100vh - 12px);overflow:auto}
.iqmid,.iqform{max-height:calc(100vh - 12px);overflow:auto;min-width:0}
@media (max-width:1180px){.iq{grid-template-columns:minmax(320px,44%) minmax(0,1fr)}.iqmid,.iqform{grid-column:2;max-height:none}}
@media (max-width:860px){.iq{grid-template-columns:1fr}.iqscan{position:static;max-height:none}.iqmid,.iqform{grid-column:1}}
.iqbar{display:flex;gap:6px;flex-wrap:wrap;align-items:center;font-size:12.5px;margin:0 0 6px}
.iqbar button,.iqbar a.j{font-size:12px;padding:2px 8px;border:1px solid var(--grid2);background:var(--surface);border-radius:6px;cursor:pointer;font-family:inherit;color:inherit;text-decoration:none}
.iqbar input{width:52px;font-family:inherit;font-size:12.5px}
.iqscan .scanwrap{margin:0}
.iqscan .noimgnote{display:none;margin:0 0 6px;padding:6px 8px;border:1px dashed var(--grid2);border-radius:6px;font-size:12.5px;color:var(--muted)}
.iqscan.noimg .noimgnote{display:block}
.iqscan.noimg #iqimg{display:none}
.iqscan.noimg .scanwrap{background:rgba(120,100,70,.07)}
.iqscan.big{position:fixed;inset:0;z-index:50;background:var(--page);max-height:none;padding:8px 12px}
.iqsvg rect{fill:transparent;stroke-width:3;cursor:pointer}
.iqsvg rect.sel{stroke:var(--accent2);fill:rgba(42,120,214,.08)}
.iqsvg rect.oth{stroke:var(--muted);stroke-dasharray:10 8;stroke-opacity:.8}
.iqsvg rect.non{stroke:var(--grid2);stroke-dasharray:4 8}
.iqsvg rect.hot{stroke:var(--warn);stroke-width:6;fill:rgba(235,104,52,.14)}
.iqon{font-size:12.5px;margin:6px 0 0}
.iqon .r{border-top:1px solid var(--grid);padding:3px 0}
.iqbox{border:1px solid var(--grid);background:var(--surface);border-radius:10px;padding:8px 12px;margin:0 0 10px;font-size:13px}
.iqbox h3{font-size:13px;margin:0 0 6px;letter-spacing:.02em}
.iqt{width:100%;border-collapse:collapse;font-size:12.5px}
.iqt th{text-align:left;font-weight:700;border-bottom:1px solid var(--grid2);padding:3px 5px;position:sticky;top:0;background:var(--surface)}
.iqt td{padding:3px 5px;border-bottom:1px solid var(--grid);vertical-align:top}
.iqt tr.cur td{background:var(--accbg)}
.iqt tr.foc td:first-child{border-left:3px solid var(--warn)}
.iqscroll{max-height:300px;overflow:auto}
.iqtext{font-family:Georgia,'Times New Roman',serif;font-size:14.5px;line-height:1.55}
.iqtext h4{font:700 11.5px/1.4 system-ui,sans-serif;letter-spacing:.05em;color:var(--muted);margin:14px 0 4px;border-top:1px solid var(--grid);padding-top:6px}
.iqtext h4 a{font-weight:400;letter-spacing:0}
.iqtext p{margin:0 0 7px;white-space:pre-wrap;cursor:pointer;border-left:3px solid transparent;padding-left:6px}
.iqtext p:hover{border-left-color:var(--grid2)}
.iqtext p.hot{border-left-color:var(--warn);background:var(--warnbg)}
.iqtext p.sell{background:var(--warnbg)}
.iqtext .k{font:700 10.5px/1 system-ui,sans-serif;color:var(--muted);margin-right:6px}
.iqf label{display:block;margin:2px 0;font-size:12.5px;cursor:pointer}
.iqf .q{font-weight:700;font-size:12px;margin:9px 0 2px}
.iqf textarea{width:100%;height:64px;font-family:inherit;font-size:13px}
.iqf input[type=text],.iqf input[type=number],.iqf select{font-family:inherit;font-size:12.5px;max-width:100%}
.iqf .row{display:flex;gap:6px;flex-wrap:wrap;margin-top:8px}
.iqf button{font-size:13px;padding:6px 11px;border:1px solid var(--grid2);background:var(--surface2);border-radius:8px;cursor:pointer;font-family:inherit}
.iqf button{color:var(--ink);font-weight:400}
.iqf button.go{background:var(--okbg);color:var(--ink);border-color:var(--green2);font-weight:700}
.iqsaved{background:var(--okbg);border:1px solid var(--green2);border-radius:8px;padding:5px 10px;font-size:13px;margin:0 0 8px}
.iqwarn{background:var(--warnbg);border:1px solid var(--warn);border-radius:8px;padding:5px 10px;font-size:13px;margin:0 0 8px}
.iqchip{font-size:10.5px;font-weight:800;letter-spacing:.05em;border-radius:99px;padding:1px 8px;border:1.5px solid var(--grid2);white-space:nowrap;display:inline-block}
.iqchip.done{color:var(--green2);border-color:var(--green2);background:var(--okbg)}
.iqchip.draft{color:var(--warn);border-color:var(--warn)}
.iqchip.mark{color:var(--accent);border-color:var(--accent)}
.iqfacts{font-size:12.5px;line-height:1.5}
.iqfacts b{font-weight:700}
.iqstat{font-size:12.5px;line-height:1.5;margin:0 0 3px}
.iqlive{font-size:12px;line-height:1.4;min-height:17px;margin:0 0 6px;color:var(--muted)}
.iqlive.ok{color:var(--green2)}
.iqlive.warn{color:var(--warn);font-weight:700}
.iqrec{background:var(--warnbg);border:1px solid var(--warn);border-radius:8px;padding:5px 9px;font-size:12.5px;margin:0 0 6px}
.iqrec a{margin-left:6px}
.iqf .grp{margin:0 0 2px}
.iqf .iqclear{display:inline-block;margin:0 0 0 20px;font-size:11px}
.iqf button.quiet{background:transparent;font-size:12px;color:var(--muted)}
.iqf button.padd,.iqprop button{font-size:11.5px;padding:2px 8px;border-radius:6px}
.iqprop{border:1px solid var(--grid2);border-radius:8px;padding:6px 8px;margin:6px 0;background:var(--surface2)}
.iqprop .ph{display:flex;justify-content:space-between;align-items:center;font-size:12px;margin:0 0 3px}
.iqprop select[data-f=kind]{width:100%;margin:0 0 3px}
.iqprop label input[type=text]{width:100%;box-sizing:border-box}
.iqprop textarea{height:44px}
.iqprop .rg{display:grid;grid-template-columns:34px minmax(0,1fr) minmax(0,1fr) auto auto;gap:3px 4px;align-items:center;font-size:12px;border-top:1px dashed var(--grid2);padding:4px 0;margin:2px 0}
.iqprop .rg input{width:100%;min-width:0;box-sizing:border-box}
.iqprop .rg .rrm{grid-column:1 / -1;justify-self:end}
.iqprop button.armed{background:var(--warnbg);border-color:var(--warn);font-weight:700}
.iqover{border:1px solid var(--warn);background:var(--warnbg);border-radius:8px;padding:6px 10px;margin:8px 0 0;font-size:12.5px}
.iqover ul{margin:4px 0 4px 18px;padding:0}
.iqhist{margin:8px 0 0;font-size:12.5px}
.iqhist .hv{border-top:1px solid var(--grid);padding:5px 0}
.iqhist .hn{white-space:pre-wrap;color:var(--muted);max-height:180px;overflow:auto}
.iqpl{margin:2px 0 2px 18px;padding:0}
</style>"""

def _sentence(s):
    """A line of the queue file shown as a sentence: first letter upper case, one full stop at the end."""
    s = (s or "").strip()
    if not s:
        return ""
    s = s[:1].upper() + s[1:]
    return s if s[-1:] in ".!?" else s + "."


HOWTO_QUEUE = (
    "The inspection queue is a fixed list of issues and records to be read on the site, in order: the issues without "
    "a story record, selected cases of each kind of fault, the early magazines without a contents reading. RESUME "
    "takes you to the issue, record and "
    "scan where you last were; NEXT UNREAD opens the first item you have not marked as read. What you enter is saved "
    "as a draft while you work, under your account, and can be continued from any computer. MARK AS READ completes a "
    "reading; a later change to it is a new version beside the earlier ones. Nothing saved here changes the corpus: "
    "every correction is a proposal until the project lead approves it and it is applied in a separate step.")
HOWTO_ITEM = (
    "Left: the scan. Step through the pages with the arrows (or the left and right arrow keys), type a scan number, or "
    "jump to the record's first page or to the contents page. The regions of the record you are reading are drawn in "
    "blue, those of other records in grey dashes; click a region to see which record holds it. Under the scan: the "
    "records that have text on that page. Middle: the records of the issue (the ones named for this item are marked), "
    "the contents page as the assembly read it, what is already known of the record, and its text — region by region, "
    "each paragraph named by scan and letter; click a paragraph to see it on the scan. Right: your reading. Say what the "
    "record is, whether its start and end are right and what is wrong with it, and add a PROPOSED CORRECTION for each "
    "thing you would change: a work with its title, author, class and pages (a page range for each run of pages when "
    "it continues elsewhere), a split, a join, a missing work, advertising to take out, a serial connection. Leave "
    "open whatever the page does not show. The page saves a draft by itself a moment after you stop typing and says "
    "so above the form. MARK AS READ completes the reading; MARK AS READ, GO ON moves to the next record named for the "
    "item, then to the reading of the issue, then to the next unread item. A draft never replaces a completed reading: "
    "the completed one stands until you mark the form as read again, and every version is kept. An item that is a "
    "whole issue has two readings — of the record shown and of the issue itself — each saved by itself. Nothing you "
    "save changes the corpus: a proposed correction is a proposal until the project lead approves it.")


def _name(u):
    try:
        return _G["display_name"](u)
    except Exception:
        return u


def _label(options, k):
    return dict(options).get(k, k or "")


def _when(ts):
    return str(ts or "")[:19].replace("T", " ")


def item_title(it):
    t = f"{it.get('magazine') or it['issue']} — {it.get('cover_date') or 'undated'}"
    if it["unit"] == "record":
        t += " · " + ((it.get("facts") or {}).get("title") or "(untitled)")
    return t


def _state_chip(comp, draft=None):
    """read (a completed reading stands), + draft (changes saved, not yet marked as read), draft, or not read."""
    if comp:
        return "<span class='iqchip done'>read</span>" + (" <span class='iqchip draft' title='changes saved as a draft, not yet marked as read'>+ draft</span>" if draft else "")
    if draft:
        return "<span class='iqchip draft'>draft</span>"
    return "<span class='iqchip'>not read</span>"


def progress(user, its=None):
    """What a reader has done, at both levels: the items (whole issues and single records), and the records named for
    reading (those named inside the issue items, and the single records). Only completed readings count; a draft
    counts as a draft."""
    its = visible_items(user) if its is None else its
    cur, od = current(), open_drafts()
    out = {"items": len(its), "items_read": 0, "issues": 0, "issues_read": 0, "records": 0, "records_read": 0, "drafts": 0, "first_unread": None}
    named = {}
    for it in its:
        read = (user, "reading", target_of(it)) in cur
        out["items_read"] += read
        if it["unit"] == "issue":
            out["issues"] += 1
            out["issues_read"] += read
            for f in it.get("focus", []):
                named[f["record"]] = (user, "reading", "record:" + f["record"]) in cur
        else:
            named[it["record"]] = read
        if not read and out["first_unread"] is None:
            out["first_unread"] = it["n"]
    out["records"], out["records_read"] = len(named), sum(named.values())
    ids = {it["id"] for it in its}
    out["drafts"] = sum(1 for (u, role, t), r in od.items() if u == user and role == "reading" and r.get("item_id") in ids)
    return out


def _progress_line(pr):
    return (f"<b>{pr['items_read']}</b> of {pr['items']} items read (whole issues {pr['issues_read']} of {pr['issues']}) · records named for reading: "
            f"<b>{pr['records_read']}</b> of {pr['records']} read" + (f" · {pr['drafts']} open draft(s)" if pr["drafts"] else ""))


def _blind_notice():
    return ("<div class='iqwarn'>Your account is set for independent verification, in which the earlier judgments are hidden. This version of the site "
            "does not serve that mode yet, so the items are not shown to you. Nothing is wrong with your account.</div>")


def queue_page(qs, user, render=None):
    q = queue()
    head = [CSS, _G["howto"](HOWTO_QUEUE), "<h1>Inspection queue</h1>"]
    if not q:
        return _render(render, "Inspection queue", head + ["<div class='empty'>No queue has been written on this server yet "
                       "(data/review/inspection/queue.json; scripts/build_inspection_queue.py writes it from a release candidate).</div>"])
    can = bool(user) and user != "guest"
    if can and reader_mode(user) == "blind":
        return _render(render, "Inspection queue", head + [_blind_notice()])
    its = visible_items(user)
    cur, od = current(), open_drafts()
    pr = progress(user, its)
    c = q.get("counts", {})
    blocks = {b["key"]: b["title"] for b in q.get("blocks", [])}
    cats = {b["key"]: b["title"] for b in q.get("categories", [])}
    head.append(f"<p class='muted'>Queue <b>{_esc(q.get('name'))}</b>, written {_esc(str(q.get('written'))[:16].replace('T', ' '))} from the release candidate "
                f"<b>{_esc(q.get('release'))}</b>: {c.get('items', len(q.get('items', [])))} items ({c.get('issue_items', 0)} whole issues, {c.get('record_items', 0)} single records; "
                f"{c.get('focus_records', 0)} records named inside the issue items).</p>")
    if (q.get("purpose") or "").strip():
        head.append(f"<p class='muted' id='iqpurpose'>{_esc(_sentence(q.get('purpose')))}</p>")
    if (qs.get("end") or [""])[0]:
        head.append("<div class='iqsaved'>Saved. Every item of your queue is marked as read.</div>")
    if can:
        head.append(_G["stats_html"]([(pr["items"], "items in your queue"), (pr["items_read"], "items read"), (f"{pr['issues_read']} / {pr['issues']}", "whole issues read"),
                                      (f"{pr['records_read']} / {pr['records']}", "named records read"), (pr["drafts"], "open drafts")]))
        pos = position(user)
        btns = []
        if pos:
            where = f"item {pos['item']}" + (f", scan {pos['p']}" if pos.get("p") else "")
            btns.append(f"<a class='b go' id='iqresume' href='/review/inspect/resume' title='the issue, record and scan where you last were ({_esc(_when(pos.get('ts')))})'>RESUME where you stopped: {where}</a>")
        if pr["first_unread"]:
            btns.append(f"<a class='b{'' if pos else ' go'}' id='iqnextunread' href='/review/inspect/next'>NEXT UNREAD: item {pr['first_unread']}</a>")
        else:
            btns.append("<span class='iqchip done'>every item read</span>")
        head.append("<div class='iqtop'>" + " ".join(btns) + " <a class='b' href='/review/inspect/summary'>What the readings say</a></div>")
    else:
        head.append("<p class='muted'>Reading needs a named account, so that every reading carries its reader; guests can look.</p>")
    lead = is_lead(user)
    readers = Counter()
    by_target = {}
    if lead:
        for (u, role, t), r in cur.items():
            if role == "reading":
                by_target.setdefault(t, set()).add(u)
                readers[u] += t in q["by_id"]
        if readers:
            head.append("<p class='fine'>Readers (items read): " + " · ".join(f"{_esc(_name(u))} {n}" for u, n in sorted(readers.items())) + "</p>")
    rows = []
    last = None
    for it in its:
        key = (it["block"], it.get("category"))
        if key != last:
            last = key
            lab = f"{it['block']} · {_esc(blocks.get(it['block'], ''))}" + (f" · {_esc(it.get('category'))}: {_esc(cats.get(it.get('category'), ''))}" if it.get("category") and it["block"] == "B" else "")
            rows.append(f"<tr><th colspan='{7 if lead else 6}'>{lab}</th></tr>")
        t = target_of(it)
        nfoc = len(it.get("focus", []))
        fdone = sum(1 for f in it.get("focus", []) if (user, "reading", "record:" + f["record"]) in cur)
        rows.append(f"<tr><td class='num'>{it['n']}</td><td><a href='/review/inspect/{it['n']}'>{_esc(item_title(it))}</a></td>"
                    f"<td>{'issue' if it['unit'] == 'issue' else 'record'}</td><td class='fine'>{_esc('; '.join(it.get('reasons', [])))}</td>"
                    f"<td class='num'>{(str(fdone) + ' / ' + str(nfoc)) if nfoc and can else (nfoc or '')}</td>"
                    f"<td>{_state_chip(cur.get((user, 'reading', t)), od.get((user, 'reading', t))) if can else ''}</td>"
                    + (f"<td class='fine'>{_esc(', '.join(_name(u) for u in sorted(by_target.get(t, []))))}</td>" if lead else "") + "</tr>")
    table = ("<table class='iqt'><tr><th>#</th><th>item</th><th>unit</th><th>why it is here</th><th title='records named for reading in the item: read by you / named'>named records</th>"
             "<th>your reading</th>" + ("<th>read by</th>" if lead else "") + "</tr>" + "".join(rows) + "</table>")
    return _render(render, "Inspection queue", head + [table])


def resume_url(user):
    """Where RESUME goes: the remembered item, record and scan; without one, the first unread item; else the queue."""
    pos = position(user) if user and user != "guest" else None
    if pos:
        args = {k: v for k, v in (("rec", pos.get("record")), ("p", pos.get("p"))) if v}
        return f"/review/inspect/{pos['item']}" + ("?" + urllib.parse.urlencode(args) if args else "")
    return next_unread_url(user)


def next_unread_url(user):
    first = progress(user)["first_unread"] if user and user != "guest" and queue() else None
    return f"/review/inspect/{first}" if first else "/review/inspect"


# ---- the item page ---------------------------------------------------------------------------------------------

def _radios(name, options, cur, can):
    dis = "" if can else " disabled"
    return ("<div class='grp'>" + "".join(f"<label><input type='radio' name='{name}' value='{k}'{' checked' if cur == k else ''}{dis}> {_esc(t)}</label>" for k, t in options)
            + (f"<a href='#' class='fine iqclear' data-clear='{name}' title='leave this question open'>leave open</a>" if can else "") + "</div>")


def _checks(group, options, cur, can):
    dis = "" if can else " disabled"
    cur = set(cur or [])
    return "".join(f"<label><input type='checkbox' data-g='{group}' value='{k}'{' checked' if k in cur else ''}{dis}> {_esc(t)}</label>" for k, t in options)


def _select(name, options, cur, can):
    dis = "" if can else " disabled"
    return (f"<select name='{name}'{dis}><option value=''></option>"
            + "".join(f"<option value='{k}'{' selected' if cur == k else ''}>{_esc(t)}</option>" for k, t in options) + "</select>")


def _form_state(comp, draft, can):
    """Where the reading stands, in words. The page's script keeps the line under it current while the reader works."""
    if not can:
        return "<div class='iqstat'>Reading needs a named account; guests can look.</div>"
    if comp and draft:
        t = (f"{_state_chip(comp, draft)} Marked as read {_esc(_when(comp['ts']))} (version {comp.get('version') or '?'}). <b>The form shows changes that are not marked "
             f"as read yet</b> (draft saved {_esc(_when(draft['ts']))}). The version marked as read stands until you mark the form as read again.")
    elif comp:
        t = f"{_state_chip(comp)} Marked as read {_esc(_when(comp['ts']))} (version {comp.get('version') or '?'})."
    elif draft:
        t = f"{_state_chip(None, draft)} Draft saved {_esc(_when(draft['ts']))}. Not marked as read yet."
    else:
        t = f"{_state_chip(None)} Nothing saved yet. What you enter is saved as a draft by itself."
    return f"<div class='iqstat' data-role='state'>{t}</div><div class='iqlive' data-role='live' aria-live='polite'></div>"


def _form_data(user, it, unit, target, sid, comp, draft, can, lead):
    d = {"item": it["n"], "unit": unit, "record": sid, "target": target, "user": user or "", "can": can, "lead": lead,
         "j": (draft or comp or {}).get("j") or {}, "completed": _brief(comp), "draft": {"id": draft["id"], "ts": draft["ts"]} if draft else None}
    return "<script type='application/json' class='iqdata'>" + json.dumps(d, ensure_ascii=False).replace("</", "<\\/") + "</script>"


def _range_text(g):
    def end(scan, region):
        return ("?" if scan in (None, "") else str(scan)) + (f" [{region}]" if region else "")
    a = end(g.get("from"), g.get("from_region"))
    return a if g.get("to") in (None, "") and not g.get("to_region") else a + "–" + end(g.get("to"), g.get("to_region"))


def _proposal_text(p):
    bits = [PROPOSAL_SHORT.get(p.get("kind"), "proposal")]
    if p.get("title"):
        bits.append(f"“{p['title']}”")
    if p.get("author"):
        bits.append("by " + p["author"])
    if p.get("type"):
        bits.append("as " + p["type"])
    if p.get("ranges"):
        bits.append("scans " + ", ".join(_range_text(g) for g in p["ranges"]))
    if p.get("related"):
        bits.append("with " + p["related"])
    if p.get("part") or p.get("of"):
        bits.append(f"part {p.get('part') or '?'}" + (f" of {p['of']}" if p.get("of") else ""))
    if p.get("certainty"):
        bits.append(f"({p['certainty']})")
    if p.get("note"):
        bits.append("— " + p["note"])
    return " ".join(bits)


def _proposals_html(j):
    ps = (j or {}).get("proposals") or []
    if not ps:
        return "<div class='fine'>nothing to correct</div>" if (j or {}).get("nothing_to_correct") else ""
    return "<ol class='iqpl'>" + "".join(f"<li>{_esc(_proposal_text(p))}</li>" for p in ps) + "</ol>"


def _proposals_area(j, can):
    dis = "" if can else " disabled"
    return ("<div class='q'>Proposed corrections <span class='fine'>— proposals only: nothing is applied until the project lead approves it</span></div>"
            f"<label><input type='checkbox' name='nothing_to_correct' value='1'{' checked' if j.get('nothing_to_correct') else ''}{dis}> nothing to correct here</label>"
            "<div class='iqprops' data-role='proposals'></div><noscript>" + _proposals_html(j) + "</noscript>"
            + ("<button type='button' class='padd' data-act='add-proposal'>+ add a proposed correction</button>" if can else ""))


def _buttons(can, lead, comp):
    if not can:
        return ""
    b = ("<div class='row'><button type='button' data-act='draft' title='the page also saves a draft by itself, a moment after you stop typing'>Save draft now</button>"
         f"<button type='button' data-act='submit' class='go'>{'Mark as read (new version)' if comp else 'Mark as read'}</button>"
         "<button type='button' data-act='submit-go' class='go'>Mark as read, go on</button></div>"
         "<div class='row'><button type='button' data-act='discard' class='quiet' hidden>Discard the draft</button></div>")
    if lead:
        b += ("<div class='row'><button type='button' data-act='adjudicate' title='kept beside the readers&#39; readings, as the adjudicated reading; your own reading and its draft stay as they are'>"
              "Save as adjudication</button></div>")
    return b + "<div class='iqover' data-role='override' hidden></div>"


def _history_box(user, target, can):
    """Every version the reader marked as read, oldest first, whole; and how many draft savings the log keeps."""
    if not can:
        return ""
    rows = history(user, "reading", target)
    nd = draft_savings(user, target)
    if not rows and not nd:
        return ""
    body = "".join(f"<div class='hv'><b>version {r.get('version') or k}</b> · {_esc(_when(r.get('ts')))}{' · stands' if k == len(rows) else ''}"
                   f"<div>{_esc(_summary_of(r)) or '<span class=fine>(no judgment entered)</span>'}</div>{_proposals_html(r.get('j'))}"
                   + (f"<div class='hn'>{_esc((r.get('j') or {}).get('note'))}</div>" if (r.get("j") or {}).get("note") else "") + "</div>" for k, r in enumerate(rows, 1))
    return (f"<details class='iqhist'><summary>History: {len(rows)} version(s) marked as read, {nd} draft saving(s) — all kept in the log</summary>"
            + (body or "<div class='fine'>No version has been marked as read yet.</div>") + "</details>")


def record_form(it, rec, comp, draft, user, can, lead):
    j = (draft or comp or {}).get("j") or {}
    t = "record:" + rec["id"]
    return ("<div class='iqbox iqf' id='iqf-record'><h3>Your reading of this record</h3>" + _form_state(comp, draft, can)
            + "<form class='iqform1' data-unit='record' onsubmit='return false'>" + _form_data(user, it, "record", t, rec["id"], comp, draft, can, lead)
            + f"<div class='q'>What is it? <span class='fine'>(the machine says: {_esc(rec.get('type'))})</span></div>" + _radios("is", RECORD_IS, j.get("is"), can)
            + "<div class='q'>Its start</div>" + _radios("start", START, j.get("start"), can)
            + "<div class='q'>Its end</div>" + _radios("end", END, j.get("end"), can)
            + "<div class='q'>What is wrong with it (tick all that apply)</div>" + _checks("problems", RECORD_PROBLEMS, j.get("problems"), can)
            + "<div class='q'>How the text reads</div>" + _radios("ocr", OCR_READ, j.get("ocr"), can)
            + _proposals_area(j, can)
            + "<div class='q'>How sure you are of this reading</div>" + _select("confidence", CERTAINTY, j.get("confidence"), can)
            + f"<div class='q'>Note</div><textarea name='note'{'' if can else ' disabled'}>{_esc(j.get('note') or '')}</textarea>"
            + _buttons(can, lead, comp) + "</form>" + _history_box(user, t, can) + "</div>")


def issue_form(it, comp, draft, user, can, lead):
    j = (draft or comp or {}).get("j") or {}
    dis = "" if can else " disabled"
    t = "issue:" + it["issue"]
    num = lambda name, v: f"<input type='text' inputmode='numeric' name='{name}' value='{'' if v is None else _esc(v)}' style='width:70px'{dis}>"
    return ("<div class='iqbox iqf' id='iqf-issue'><h3>Your reading of the issue</h3>" + _form_state(comp, draft, can)
            + "<form class='iqform1' data-unit='issue' onsubmit='return false'>" + _form_data(user, it, "issue", t, None, comp, draft, can, lead)
            + "<div class='q'>The item is</div>" + _radios("is", ISSUE_IS, j.get("is"), can)
            + "<div class='q'>Its contents page</div>" + _radios("contents", CONTENTS, j.get("contents"), can)
            + f"<label>the contents page is at scan {num('contents_scan', j.get('contents_scan'))}</label>"
            + f"<div class='q'>Stories</div><label>stories you find in the issue {num('stories_seen', j.get('stories_seen'))}</label>"
            + f"<label>of them without a record of their own {num('stories_without_record', j.get('stories_without_record'))} "
              "<span class='fine'>(name each as a proposed correction below: a work that has no record of its own)</span></label>"
            + "<div class='q'>What is wrong in the issue (tick all that apply)</div>" + _checks("problems", ISSUE_PROBLEMS, j.get("problems"), can)
            + "<div class='q'>As a whole</div>" + _radios("overall", OVERALL, j.get("overall"), can)
            + _proposals_area(j, can)
            + "<div class='q'>How sure you are of this reading</div>" + _select("confidence", CERTAINTY, j.get("confidence"), can)
            + f"<div class='q'>Note</div><textarea name='note'{dis}>{_esc(j.get('note') or '')}</textarea>"
            + _buttons(can, lead, comp) + "</form>" + _history_box(user, t, can) + "</div>")


def _summary_of(row):
    """One line on a reading, for the history, the lead's view and the summary page."""
    j = row.get("j") or {}
    if row.get("unit") == "record":
        bits = [_label(RECORD_IS, j.get("is")), "start " + _label(START, j.get("start")) if j.get("start") else "", "end " + _label(END, j.get("end")) if j.get("end") else "",
                ", ".join(_label(RECORD_PROBLEMS, p) for p in j.get("problems") or []), ("reads: " + _label(OCR_READ, j.get("ocr"))) if j.get("ocr") else ""]
    else:
        bits = [_label(ISSUE_IS, j.get("is")), _label(CONTENTS, j.get("contents")),
                (f"contents at scan {j.get('contents_scan')}" if j.get("contents_scan") not in (None, "") else ""),
                (f"{j.get('stories_seen')} stories seen" if j.get("stories_seen") is not None else ""),
                (f"{j.get('stories_without_record')} without a record" if j.get("stories_without_record") is not None else ""),
                ", ".join(_label(ISSUE_PROBLEMS, p) for p in j.get("problems") or []), _label(OVERALL, j.get("overall"))]
    if j.get("confidence"):
        bits.append("reader " + j["confidence"])
    if row.get("override_unread"):
        bits.append(f"marked as read with {len(row['override_unread'])} named record(s) unread")
    return " · ".join(b for b in bits if b)


def _proposal_of(row):
    j = row.get("j") or {}
    ps = [_proposal_text(p) for p in j.get("proposals") or []]
    return "; ".join(ps) if ps else ("nothing to correct" if j.get("nothing_to_correct") else "")


def _others_box(user, target, cur):
    """For a lead: the other readers' completed readings of a target and the adjudication, folded."""
    rows = [r for (u, role, t), r in cur.items() if t == target and not (u == user and role == "reading")]
    if not rows:
        return ""
    rows.sort(key=lambda r: (r.get("role") != "adjudication", r.get("ts") or ""))
    lines = "".join(f"<tr><td>{_esc(_name(r['user']))}{' (adjudication)' if r.get('role') == 'adjudication' else ''}</td><td class='fine'>{_esc(_when(r.get('ts')))}</td>"
                    f"<td>{_esc(_summary_of(r))}</td><td>{_esc(_proposal_of(r))}</td><td class='fine'>{_esc((r.get('j') or {}).get('note') or '')}</td></tr>" for r in rows)
    return ("<details class='iqbox'><summary>Other readings of this (lead only; open after your own)</summary>"
            "<table class='iqt'><tr><th>reader</th><th>marked as read</th><th>judgment</th><th>proposed</th><th>note</th></tr>" + lines + "</table></details>")


def _facts_issue(it, sc):
    f = it.get("facts") or {}
    iid = it["issue"]
    info = (_G["issue_by_id"](iid) or {}) if _G.get("issue_by_id") else {}
    bits = [f"<b>{_esc(it.get('magazine'))}</b> — {_esc(it.get('cover_date') or 'undated')}"]
    ia = f.get("ia_identifier") or info.get("ia_identifier")
    if ia:
        bits.append(f"Internet Archive item <a href='https://archive.org/details/{_esc(ia)}' target='_blank' rel='noopener'>{_esc(ia)}</a>")
    recs = (sc or {}).get("records", [])
    if recs:
        t = Counter(r.get("type") for r in recs)
        bits.append(f"{len(recs)} records in the candidate: " + ", ".join(f"{n} {k}" for k, n in t.most_common()))
    return " · ".join(bits)


def _facts_issue_csv(it):
    f = it.get("facts") or {}
    if it["unit"] != "issue":
        return ""
    lab = (("kind", "kind"), ("rules_version", "assembled by rules"), ("paratext_postprocess", "paratext post-process"), ("contents_reading", "contents reading"),
           ("corrected_by_people", "corrected by people"), ("pages", "scans"), ("empty_pages", "scans without OCR output"), ("ocr_status", "OCR status"),
           ("pages_lost_at_source", "pages lost at the source"), ("records", "records"), ("words", "words"), ("story_records", "story records"),
           ("story_likely_records", "features marked story_likely"), ("merge_suspect_records", "records marked merge_suspect"), ("read_records", "features read earlier"),
           ("needs_look", "records with an open flag"), ("verified", "records verified by a person"), ("presented_as_true", "title presented as true"),
           ("cover_date_source", "cover date read from"))
    return " · ".join(f"{t}: <b>{_esc(f.get(k))}</b>" for k, t in lab if f.get(k) not in (None, ""))


def _known_issue(iid):
    """What earlier work on the site says of the issue (never fatal)."""
    out = []
    try:
        for u, c in ((_G["VP"].latest_checks().get(iid)) or {}).items():
            out.append(f"contents check by {_esc(_name(u))} on {_esc(str(c.get('ts'))[:10])}: {c.get('n_right', 0)} right, {c.get('n_fixed', 0)} fixed, "
                       f"{c.get('n_missing', 0)} missing, {c.get('n_na', 0)} not a piece" + (f" — “{_esc(c.get('note'))}”" if c.get("note") else ""))
    except Exception:
        pass
    try:
        fl = (_G["CRV"].flags() or {}).get(iid)
        if fl and fl.get("on"):
            out.append("assembly mark: stories read as features" + (f" — “{_esc(fl.get('note'))}”" if fl.get("note") else ""))
    except Exception:
        pass
    try:
        kd = _G["kind_decision"](iid)
        if kd:
            out.append(f"kind decision on the site: {_esc(kd)}")
    except Exception:
        pass
    return out


def _marks(r):
    m = []
    if r.get("story_likely"):
        m.append("<span class='iqchip mark' title='a long feature that reads as narrative'>story-like</span>")
    if r.get("merge_suspect"):
        m.append("<span class='iqchip mark' title='the contents page places another story inside it'>merge?</span>")
    if r.get("type") == "story" and (r.get("n_words") or 0) < 50:
        m.append("<span class='iqchip mark'>under 50 words</span>")
    q = r.get("ocr_quality")
    if isinstance(q, (int, float)) and q < 0.90 and (r.get("n_words") or 0) >= 50:
        m.append(f"<span class='iqchip mark' title='share of dictionary words'>OCR {q:.2f}</span>")
    if r.get("reader_type"):
        m.append(f"<span class='iqchip' title='read on the corpus review'>read: {_esc(r['reader_type'])}</span>")
    if r.get("status") and r.get("status") != "auto":
        m.append(f"<span class='iqchip'>{_esc(r['status'])}</span>")
    return " ".join(m)


def _records_box(it, sc, sel, user, cur, can):
    recs = (sc or {}).get("records", [])
    if not recs:
        return "<div class='iqbox'><div class='empty'>The records of this issue are not listed on this server (issues/&lt;issue&gt;.json is missing).</div></div>"
    focus = {f["record"]: f["why"] for f in it.get("focus", [])}
    if it["unit"] == "record":
        focus[it["record"]] = "; ".join(it.get("reasons", []))
    rows = []
    od = open_drafts() if can else {}
    for r in recs:
        mine = cur.get((user, "reading", "record:" + r["id"])) if can else None
        mind = od.get((user, "reading", "record:" + r["id"]))
        cls = " ".join(c for c in ("cur" if r["id"] == sel else "", "foc" if r["id"] in focus else "") if c)
        pg = f"{r.get('first')}" + (f"–{r.get('last')}" if r.get("last") not in (None, r.get("first")) else "") if r.get("first") is not None else ""
        why = f"<div class='fine'>{_esc(focus[r['id']])}</div>" if r["id"] in focus else ""
        rows.append(f"<tr class='{cls}'><td class='num'>{pg}</td><td>{_esc(r.get('type'))}</td>"
                    f"<td><a href='/review/inspect/{it['n']}?rec={urllib.parse.quote(r['id'])}'>{_esc(r.get('title') or '(untitled)')}</a>"
                    + (f" <span class='fine'>{_esc(r.get('author'))}</span>" if r.get("author") else "") + why + "</td>"
                    f"<td class='num'>{r.get('n_words') or 0:,}</td><td>{_marks(r)}</td><td>{_state_chip(mine, mind) if (mine or mind) else ''}</td></tr>")
    n_foc = sum(1 for r in recs if r["id"] in focus)
    return (f"<details class='iqbox'{' open' if it['unit'] == 'issue' else ''}><summary><b>The records of the issue</b> ({len(recs)}; {n_foc} named for this item, marked at the left)</summary>"
            "<div class='iqscroll' id='iqrecs'><table class='iqt'><tr><th>scans</th><th>type</th><th>title · author</th><th>words</th><th>marks</th><th>yours</th></tr>"
            + "".join(rows) + "</table></div></details>")


def _contents_box(it, sc):
    iid = it["issue"]
    try:
        reading = _G["VP"].contents_reading(iid)
    except Exception:
        reading = None
    recs = (sc or {}).get("records", [])
    if not reading or not reading.get("toc"):
        n = len(_G["pages_of"](iid)) if _G.get("pages_of") else 0
        firsts = " ".join(f"<a href='#' class='iqgo' data-p='{k}'>{k}</a>" for k in range(1, min(n, 12) + 1))
        return ("<details class='iqbox'><summary><b>Contents page</b>: the assembly read none in this issue</summary>"
                "<p class='fine'>Look through the first scans for one" + (": " + firsts if firsts else "") + ". Say what you find in the reading of the issue.</p></details>")
    scans = reading.get("toc_scans") or []
    rows = []
    for k, e in enumerate(reading["toc"]):
        if not isinstance(e, dict):
            continue
        sc_no = e.get("scan")
        rec = next((r for r in recs if isinstance(sc_no, int) and r.get("first") is not None and abs(r["first"] - sc_no) <= 1 and _same_title(e.get("title"), r.get("title"))), None)
        rtxt = (f"<a href='/review/inspect/{it['n']}?rec={urllib.parse.quote(rec['id'])}'>{_esc(rec.get('type'))}: {_esc((rec.get('title') or '(untitled)')[:60])}</a>" if rec
                else "<span class='fine'>no record begins at its place under its title</span>")
        rows.append(f"<tr><td class='num'>{k + 1}</td><td class='num'>{'' if e.get('page') is None else _esc(e.get('page'))}</td>"
                    f"<td>{_esc(e.get('title') or '')}" + (f" <span class='fine'>{_esc(e.get('author'))}</span>" if e.get("author") else "") + "</td>"
                    f"<td>{_esc(e.get('type') or '')}</td>"
                    + (f"<td class='num'><a href='#' class='iqgo' data-p='{sc_no}'>{sc_no}</a></td>" if isinstance(sc_no, int) else "<td></td>") + f"<td>{rtxt}</td></tr>")
    jump = " ".join(f"<a href='#' class='iqgo' data-p='{n}'>scan {n}</a>" for n in scans)
    return (f"<details class='iqbox'><summary><b>Contents page</b> as the assembly read it: {len(rows)} entries" + (f" (at {', '.join('scan ' + str(n) for n in scans)})" if scans else "")
            + "</summary>" + (f"<p class='fine'>Show it on the left: {jump}</p>" if jump else "")
            + "<div class='iqscroll'><table class='iqt'><tr><th>#</th><th>p.</th><th>entry</th><th>type</th><th>scan</th><th>the record at its place</th></tr>"
            + "".join(rows) + "</table></div></details>")


def _toks(t):
    return set(re.findall(r"[a-z0-9]+", (t or "").lower())) - {"the", "a", "an", "of", "and", "short", "novelet", "novel"}


def _same_title(a, b):
    x, y = _toks(a), _toks(b)
    if not x or not y:
        return False
    return x <= y or y <= x or len(x & y) / len(x | y) >= 0.5


def _record_nav(it, recs, rec):
    """The record before and after in the issue's reading order, and the next record named for the item."""
    ids = [r["id"] for r in recs]
    k = ids.index(rec["id"]) if rec["id"] in ids else -1
    url = lambda rid: f"/review/inspect/{it['n']}?rec={urllib.parse.quote(rid)}"
    bits = []
    if k > 0:
        bits.append(f"<a class='b' href='{url(ids[k - 1])}'>&larr; the record before</a>")
    if 0 <= k < len(ids) - 1:
        bits.append(f"<a class='b' href='{url(ids[k + 1])}'>the record after &rarr;</a>")
    named = [f["record"] for f in it.get("focus", []) if f["record"] in ids]
    if named:
        later = [r for r in named if r != rec["id"]]
        if rec["id"] in named:
            j = named.index(rec["id"])
            later = named[j + 1:] + named[:j]
        if later:
            bits.append(f"<a class='b' href='{url(later[0])}'>the next record named for this item</a>")
    own = it.get("record") if it["unit"] == "record" else None
    note = ""
    if own and own != rec["id"]:
        note = (f"<div class='iqwarn'>You are looking at another record of the issue. The record this item is about: "
                f"<a href='{url(own)}'>{_esc(own)}</a>.</div>")
    return note + (f"<div class='iqtop' style='margin:0 0 8px'>{''.join(bits)}<span class='fine'>record {k + 1} of {len(ids)} in the issue</span></div>" if bits else "")


def _record_box(it, rec):
    """What the candidate says of the record: its fields, its marks, its flags."""
    f = [f"<b>{_esc(rec.get('title') or '(untitled)')}</b>" + (f" · {_esc(rec.get('author'))}" if rec.get("author") else " · no author"),
         f"type <b>{_esc(rec.get('type'))}</b> · {rec.get('n_words') or 0:,} words · scans {rec.get('first')}–{rec.get('last')} ({rec.get('n_pages')})"
         + (f" · {_esc(rec.get('corpus'))}" if rec.get("corpus") else "")]
    src = [f"title from {_esc(rec['title_source'])}" if rec.get("title_source") else "", f"as printed “{_esc(rec['title_as_printed'])}”" if rec.get("title_as_printed") else "",
           f"author from {_esc(rec['author_source'])}" if rec.get("author_source") else "", f"as printed “{_esc(rec['author_as_printed'])}”" if rec.get("author_as_printed") else ""]
    if any(src):
        f.append(" · ".join(s for s in src if s))
    st = f"status {_esc(rec.get('status') or 'auto')}"
    if rec.get("verified_by"):
        st += f", verified by {_esc(_name(rec['verified_by']))}"
    if rec.get("modified_by"):
        st += ", changed by " + _esc(", ".join(_name(u) for u in rec["modified_by"]))
    f.append(st + (f" · {_esc(rec.get('assembly'))}" if rec.get("assembly") else "") + (f" · confidence {rec.get('confidence')}" if rec.get("confidence") is not None else "")
             + (f" · rules {_esc(rec.get('rules_version'))}" if rec.get("rules_version") else "")
             + (f" · paratext post-process {_esc(rec.get('paratext_postprocess'))}" if rec.get("paratext_postprocess") else ""))
    marks = []
    if rec.get("story_likely"):
        marks.append(f"marked story_likely (narrative reading {rec.get('narrative_per100')} per hundred words)")
    if rec.get("reader_type"):
        marks.append(f"read earlier on the corpus review as “{_esc(rec['reader_type'])}”")
    if rec.get("merge_suspect") or rec.get("contents_inside"):
        ins = "; ".join(f"“{_esc(e.get('title'))}” ({_esc(e.get('type'))}, scan {e.get('scan')})" for e in rec.get("contents_inside") or [])
        marks.append(("marked merge_suspect: " if rec.get("merge_suspect") else "") + "the contents page places inside it: " + ins)
    q = rec.get("ocr_quality")
    if isinstance(q, (int, float)):
        marks.append(f"share of dictionary words {q:.3f}")
    s = rec.get("serial")
    if isinstance(s, dict):
        part = (f"part {s.get('part_n')}" if s.get("part_n") is not None else (s.get("part_label") or "a serial part")) + (f" of {s.get('part_total')}" if s.get("part_total") else "")
        links = []
        for k, lab in (("prev", "the part before"), ("next", "the part after")):
            v = s.get(k)
            vid = v.get("story_id") if isinstance(v, dict) else v
            links.append(f"{lab}: <a href='/story/{_esc(vid)}' target='_blank'>{_esc(vid)}</a>" if vid else f"{lab}: none linked")
        marks.append(f"serial: {_esc(part)}" + (f" of “{_esc(rec.get('work_title'))}”" if rec.get("work_title") else "") + " · " + " · ".join(links)
                     + (f" · read from {_esc(s.get('source'))}" if s.get("source") else ""))
    if rec.get("department"):
        marks.append(f"department: {_esc(rec['department'])}")
    if rec.get("presented_as_true"):
        marks.append("the title presents its stories as true")
    if marks:
        f.append("<br>".join(marks))
    flags = rec.get("flags") or []
    fl = ""
    if flags or rec.get("needs_look"):
        fl = ("<details><summary class='fine'>" + ("an open flag of the automation · " if rec.get("needs_look") else "") + f"{len(flags)} note(s) of the assembly</summary><ul class='fine'>"
              + "".join(f"<li>{_esc(x)}</li>" for x in flags[:40]) + "</ul></details>")
    return ("<div class='iqbox iqfacts'><h3>The record in the candidate</h3>" + "<br>".join(f) + fl
            + f"<p class='fine'>{_esc(rec['id'])} · <a href='/story/{_esc(rec['id'])}' target='_blank'>its page in the explorer</a></p></div>")


def _text_box(it, rec):
    iid = it["issue"]
    parts = []
    n_box = 0
    for pno, boxes in boxes_by_page(iid, rec):
        parts.append(f"<h4 data-p='{pno}'>SCAN {pno} <a href='#' class='iqgo' data-p='{pno}'>show</a></h4>")
        for reg, text in boxes:
            n_box += 1
            parts.append(f"<p id='b-{pno}-{reg}' data-p='{pno}' data-r='{reg}'><span class='k'>{box_name(pno, reg)}</span>{_esc(text)}</p>")
    text, src, warn = record_text(iid, rec)
    sell = set(((it.get("facts") or {}).get("sell_paragraphs") or [])) if it["unit"] == "record" and it.get("record") == rec["id"] else set()
    paras = text.split("\n\n") if text else []
    released = "".join(f"<p class='{'sell' if k in sell else ''}' style='cursor:default'>{_esc(p)}</p>" for k, p in enumerate(paras))
    head = {"release": "the text as released in the candidate", "live": "the live record's text (the release file is not on this server)", "none": "no text"}[src]
    out = ["<div class='iqbox'><h3>The text, region by region</h3>"
           + ("<p class='fine'>Each paragraph is one region of the scan, named by scan and letter, in the record's reading order: the reading as it was made, before "
              "the joining and cleaning of the released text. Click a paragraph to see it on the scan. "
              "<label style='display:inline;white-space:nowrap'><input type='checkbox' id='iqfollow' checked> the text follows the scan as you turn the pages</label></p>" if n_box else
              "<div class='empty'>The record has no regions on this server (the layout files are missing, or it was made by hand).</div>")
           + f"<div class='iqtext' id='iqtext'>{''.join(parts)}</div></div>"]
    out.append(f"<details class='iqbox'{' open' if sell else ''}><summary><b>{_esc(head)}</b> ({len(paras)} paragraphs)</summary>" + (f"<div class='iqwarn'>{_esc(warn)}</div>" if warn else "")
               + ("<p class='fine'>The shaded paragraphs are the ones that pass the assembly rules' selling test.</p>" if sell else "")
               + f"<div class='iqtext'>{released}</div></details>")
    return "".join(out)


JS = """
<script>
(function(){
  var v=document.getElementById('iqv'); if(!v) return;
  var issue=v.dataset.issue,total=parseInt(v.dataset.pages||'0',10),rec=v.dataset.rec||'',item=v.dataset.item,cache={},cur=0,hot=null;
  var img=document.getElementById('iqimg'),svg=document.getElementById('iqsvg'),inp=document.getElementById('iqp'),on=document.getElementById('iqon'),full=document.getElementById('iqfull');
  var wrap=img.parentNode;
  function ratio(){ var d=cache[cur]; wrap.style.aspectRatio=(v.classList.contains('noimg')&&d)? (d.width+' / '+d.height):''; }
  img.addEventListener('error',function(){v.classList.add('noimg');ratio();});
  img.addEventListener('load',function(){v.classList.remove('noimg');ratio();});
  function pad(n){return ('000'+n).slice(-4);}
  function esc(s){return String(s==null?'':s).replace(/[&<>"']/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c];});}
  function load(n,cb){
    if(cache[n]) return cb(cache[n]);
    fetch('/review/inspect/page/'+encodeURIComponent(issue)+'/'+n+'.json',{credentials:'same-origin'})
      .then(function(r){ if(!r.ok) throw new Error(r.status); return r.json(); })
      .then(function(d){cache[n]=d; cb(d);})
      .catch(function(){ if(cur===n) on.innerHTML="<span class='fine'>The regions of this page could not be loaded; the scan is shown without them.</span>"; });
  }
  function draw(d){
    svg.setAttribute('viewBox','0 0 '+d.width+' '+d.height);
    var h='';
    d.boxes.forEach(function(b){
      var c=b.o? (b.o===rec?'sel':'oth'):'non';
      if(hot && hot===d.page+':'+b.i) c+=' hot';
      h+="<rect class='"+c+"' data-i='"+b.i+"' x='"+b.b[0]+"' y='"+b.b[1]+"' width='"+(b.b[2]-b.b[0])+"' height='"+(b.b[3]-b.b[1])+"'><title>"+esc(b.n+' · '+b.l)+"</title></rect>";
    });
    svg.innerHTML=h; ratio();
    var rows=d.records.map(function(r){
      var me=r.id===rec;
      return "<div class='r'>"+(me?'<b>':'')+esc(r.type)+': '+esc(r.title||'(untitled)')+(me?'</b>':'')+" <span class='fine'>"+(r.n_words||0).toLocaleString('en-US')+" words · scans "+r.first+"–"+r.last+"</span> "
        +(me?"<span class='fine'>(the record you are reading)</span>":"<a href='/review/inspect/"+item+"?rec="+encodeURIComponent(r.id)+"&p="+d.page+"'>read this record</a>")+"</div>";
    }).join('');
    var free=d.boxes.filter(function(b){return !b.o;}).length;
    on.innerHTML="<div class='fine'>On scan "+d.page+": "+d.boxes.length+" regions"+(free?", "+free+" in no record (page furniture or unsorted)":"")+"</div>"+(rows||"<div class='fine'>No record has text on this page.</div>");
  }
  function follow(n){
    var f=document.getElementById('iqfollow'), h=document.querySelector('#iqtext h4[data-p="'+n+'"]'), m=document.querySelector('.iqmid');
    if(!f||!f.checked||!h||!m) return;
    if(m.scrollHeight>m.clientHeight+4){ m.scrollTop+=h.getBoundingClientRect().top-m.getBoundingClientRect().top-6; }
    else { var t=h.getBoundingClientRect().top; if(t<0||t>window.innerHeight*0.7) window.scrollBy(0,t-70); }
  }
  function show(n,key,first){
    n=parseInt(n,10); if(!n||n<1) n=1; if(total&&n>total) n=total;
    cur=n; hot=key||null; inp.value=n; img.src='/img/'+issue+'/page_'+pad(n)+'.png'; full.href='/issue/'+issue+'/p/'+n; svg.innerHTML='';
    on.innerHTML="<span class='fine'>…</span>";
    document.querySelectorAll('#iqtext p.hot').forEach(function(p){p.classList.remove('hot');});
    if(key){var p=document.getElementById('b-'+key.replace(':','-')); if(p) p.classList.add('hot');}
    else if(!first){follow(n);}
    load(n,function(d){ if(cur===n) draw(d); });
    if(window.IQpos) window.IQpos(n);
  }
  window.IQ={cur:function(){return cur;},show:show};
  document.getElementById('iqprev').addEventListener('click',function(){show(cur-1);});
  document.getElementById('iqnext').addEventListener('click',function(){show(cur+1);});
  inp.addEventListener('focus',function(){inp.select();});
  inp.addEventListener('change',function(){show(inp.value);});
  inp.addEventListener('keydown',function(e){ if(e.key==='Enter'){e.preventDefault();show(inp.value);} });
  document.getElementById('iqzoom').addEventListener('click',function(){v.classList.toggle('big');});
  document.addEventListener('click',function(e){
    var a=e.target.closest? e.target.closest('.iqgo'):null;
    if(a){e.preventDefault();show(a.dataset.p);return;}
    var p=e.target.closest? e.target.closest('#iqtext p'):null;
    if(p&&p.dataset.p){show(p.dataset.p,p.dataset.p+':'+p.dataset.r);return;}
    if(e.target.tagName==='rect'&&e.target.dataset.i!==undefined){
      var d=cache[cur]; if(!d) return;
      var b=d.boxes.filter(function(x){return String(x.i)===e.target.dataset.i;})[0]; if(!b) return;
      hot=cur+':'+b.i; draw(d);
      if(window.IQpick && window.IQpick(cur,b)) return;          // a page range of a proposed correction took the region
      var para=document.getElementById('b-'+cur+'-'+b.i);
      document.querySelectorAll('#iqtext p.hot').forEach(function(x){x.classList.remove('hot');});
      if(para){para.classList.add('hot');para.scrollIntoView({block:'center'});}
      var own=b.o? d.records.filter(function(r){return r.id===b.o;})[0]:null;
      on.insertAdjacentHTML('afterbegin',"<div class='r'><b>"+esc(b.n)+"</b> · "+esc(b.l)+" · "+(own? esc(own.type)+': '+esc(own.title||'(untitled)'):'in no record')+"<div class='fine'>"+esc(b.t)+(b.t.length>=240?'…':'')+"</div></div>");
    }
  });
  document.addEventListener('keydown',function(e){
    var t=(e.target.tagName||'').toLowerCase();
    if(t==='input'||t==='textarea'||t==='select'||e.metaKey||e.ctrlKey||e.altKey) return;
    if(e.key==='ArrowLeft'){show(cur-1);} else if(e.key==='ArrowRight'){show(cur+1);} else if(e.key==='Escape'){v.classList.remove('big');}
  });
  var row=document.querySelector('#iqrecs tr.cur'), box=document.getElementById('iqrecs');
  if(row&&box){ box.scrollTop=Math.max(0,row.offsetTop-box.clientHeight/2); }
  show(v.dataset.start||1, v.dataset.hot||null, true);
})();

/* The reader's forms. Each form is saved by itself: a draft a moment after the reader stops typing (one line of the
   draft log), a completed reading when the reader marks it as read (one line of the readings log). A copy of what is
   typed is kept in this browser until the server has it, and is put back if the page is opened again before that. */
(function(){
  var L=document.getElementById('iqlists'); if(!L) return;
  var lists=JSON.parse(L.textContent||'{}'), API='/review/inspect/api', forms=[], armed=null, leaving=false;
  function esc(s){return String(s==null?'':s).replace(/[&<>"']/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c];});}
  function two(n){return ('0'+n).slice(-2);}
  function clock(t){var d=t?new Date(t):new Date();return two(d.getHours())+':'+two(d.getMinutes())+':'+two(d.getSeconds());}
  function day(t){var d=new Date(t);return d.getFullYear()+'-'+two(d.getMonth()+1)+'-'+two(d.getDate())+' '+clock(t);}
  function scanNow(){return (window.IQ&&window.IQ.cur())||null;}
  function post(body,keepalive){
    var text=JSON.stringify(body), size=(window.Blob? new Blob([text]).size : text.length);
    if(lists.max&&size>lists.max){
      return Promise.resolve({status:413,body:{ok:false,too_long:true,error:'This reading is '+size.toLocaleString('en-US')+' bytes long; the server takes up to '+lists.max.toLocaleString('en-US')+' in one saving. Nothing was saved and nothing was cut.'}});
    }
    return fetch(API,{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json'},body:text,keepalive:!!keepalive&&size<60000})
      .then(function(r){return r.text().then(function(t){var b=null;try{b=JSON.parse(t);}catch(e){} return {status:r.status,body:b};});});
  }
  function opt(v,t,sel){return "<option value='"+esc(v)+"'"+(sel===v?' selected':'')+">"+esc(t)+"</option>";}
  function rangeRow(g){
    g=g||{};
    function end(k,word){
      return "<span>"+word+"</span><input type='text' inputmode='numeric' data-f='"+k+"' value='"+esc(g[k]==null?'':g[k])+"' placeholder='scan' title='the scan; leave open what you cannot tell'>"
        +"<input type='text' data-f='"+k+"_region' value='"+esc(g[k+'_region']||'')+"' placeholder='region' title='the region on that scan where it begins or ends, as named in the text (e.g. 63C); optional'>"
        +"<button type='button' class='rcur' data-end='"+k+"' title='take the scan shown at the left'>shown</button>"
        +"<button type='button' class='rpick' data-end='"+k+"' title='click this, then click a region on the scan'>pick</button>";
    }
    return "<div class='rg'>"+end('from','from')+end('to','to')+"<button type='button' class='rrm' title='take this page range out'>remove range</button></div>";
  }
  function card(p){
    p=p||{};
    var el=document.createElement('div'); el.className='iqprop';
    el.innerHTML="<div class='ph'><b class='pn'></b><button type='button' class='prm' title='take this entry out of the form'>remove</button></div>"
      +"<select data-f='kind' title='what is proposed'><option value=''>— what is proposed —</option>"+lists.kinds.map(function(x){return opt(x[0],x[1],p.kind||'');}).join('')+"</select>"
      +"<label>title as printed <input type='text' data-f='title' value='"+esc(p.title||'')+"'></label>"
      +"<label>author as printed <input type='text' data-f='author' value='"+esc(p.author||'')+"'></label>"
      +"<label>classification <select data-f='type'><option value=''></option>"+lists.types.map(function(x){return opt(x,x,p.type||'');}).join('')+"</select></label>"
      +"<div class='fine'>pages: a range for each run of pages (a work that continues elsewhere has several); leave open what you cannot tell</div>"
      +"<div class='ranges'>"+(p.ranges||[]).map(rangeRow).join('')+"</div>"
      +"<button type='button' class='radd'>+ a page range</button>"
      +"<label>other record or issue concerned <input type='text' data-f='related' value='"+esc(p.related||'')+"' placeholder='for a join or a serial connection'></label>"
      +"<label>serial part <input type='text' data-f='part' value='"+esc(p.part||'')+"' style='width:52px'> of <input type='text' data-f='of' value='"+esc(p.of||'')+"' style='width:52px'></label>"
      +"<label>how sure <select data-f='certainty'><option value=''></option>"+lists.certainty.map(function(x){return opt(x,x,p.certainty||'');}).join('')+"</select></label>"
      +"<label>note <textarea data-f='note'>"+esc(p.note||'')+"</textarea></label>";
    return el;
  }
  function renumber(box){Array.prototype.forEach.call(box.querySelectorAll('.iqprop'),function(c,i){c.querySelector('.pn').textContent='Proposed correction '+(i+1);});}
  function collect(F){
    var f=F.el,j={};
    function radio(n){var x=f.querySelector('input[type=radio][name="'+n+'"]:checked');return x?x.value:'';}
    function checks(g){return Array.prototype.map.call(f.querySelectorAll('input[type=checkbox][data-g="'+g+'"]:checked'),function(x){return x.value;});}
    function val(n){var x=f.querySelector('[name="'+n+'"]');return x?x.value:'';}
    if(F.unit==='record'){j.is=radio('is');j.start=radio('start');j.end=radio('end');j.problems=checks('problems');j.ocr=radio('ocr');}
    else{j.is=radio('is');j.contents=radio('contents');j.contents_scan=val('contents_scan');j.stories_seen=val('stories_seen');j.stories_without_record=val('stories_without_record');j.problems=checks('problems');j.overall=radio('overall');}
    var ntc=f.querySelector('input[name=nothing_to_correct]'); j.nothing_to_correct=!!(ntc&&ntc.checked);
    j.confidence=val('confidence'); j.note=val('note');
    j.proposals=Array.prototype.map.call(f.querySelectorAll('.iqprop'),function(c){
      var p={}; ['kind','title','author','type','related','part','of','certainty','note'].forEach(function(k){var x=c.querySelector('[data-f="'+k+'"]');p[k]=x?x.value:'';});
      p.ranges=Array.prototype.map.call(c.querySelectorAll('.rg'),function(r){var g={};['from','from_region','to','to_region'].forEach(function(k){g[k]=r.querySelector('[data-f="'+k+'"]').value;});return g;});
      return p;
    });
    return j;
  }
  function fill(F,j){
    var f=F.el; j=j||{};
    function str(v){return v==null?'':String(v);}
    function setRadio(n,x){Array.prototype.forEach.call(f.querySelectorAll('input[type=radio][name="'+n+'"]'),function(r){r.checked=(r.value===str(x)&&str(x)!=='');});}
    function setChecks(g,vs){vs=vs||[];Array.prototype.forEach.call(f.querySelectorAll('input[type=checkbox][data-g="'+g+'"]'),function(c){c.checked=vs.indexOf(c.value)>=0;});}
    function setVal(n,x){var e=f.querySelector('[name="'+n+'"]'); if(e) e.value=str(x);}
    if(F.unit==='record'){setRadio('is',j.is);setRadio('start',j.start);setRadio('end',j.end);setChecks('problems',j.problems);setRadio('ocr',j.ocr);}
    else{setRadio('is',j.is);setRadio('contents',j.contents);setVal('contents_scan',j.contents_scan);setVal('stories_seen',j.stories_seen);setVal('stories_without_record',j.stories_without_record);setChecks('problems',j.problems);setRadio('overall',j.overall);}
    var ntc=f.querySelector('input[name=nothing_to_correct]'); if(ntc) ntc.checked=!!j.nothing_to_correct;
    setVal('confidence',j.confidence); setVal('note',j.note);
    var box=f.querySelector('[data-role=proposals]'); box.innerHTML=''; (j.proposals||[]).forEach(function(p){box.appendChild(card(p));}); renumber(box);
  }
  function snap(F){return JSON.stringify(collect(F));}
  function key(F){return 'iq1|'+F.data.user+'|'+F.data.target;}
  function seen(F){return [(F.completed||{}).id||null,(F.draft||{}).id||null];}
  function lsGet(F){try{var t=window.localStorage.getItem(key(F));return t?JSON.parse(t):null;}catch(e){return null;}}
  function lsSet(F){try{window.localStorage.setItem(key(F),JSON.stringify({j:collect(F),t:Date.now(),seen:F.basis}));}catch(e){}}
  function lsDel(F){try{window.localStorage.removeItem(key(F));}catch(e){}}
  function live(F,cls,html){var e=F.box.querySelector('[data-role=live]'); if(e){e.className='iqlive'+(cls?' '+cls:''); e.innerHTML=html||'';}}
  function mark(){var d=forms.some(function(F){return F.dirty;}); document.title=(d?'● ':'')+document.title.replace(/^● /,'');}
  function buttons(F){
    var b=F.el.querySelector('[data-act=discard]'); if(!b) return;
    b.hidden=!(F.draft||F.dirty); b.dataset.sure='';
    b.textContent=F.completed?'Discard the changes (back to the version marked as read)':'Discard the draft (empty the form)';
  }
  function rest(F){
    return F.draft? ('Draft saved '+clock()+(F.completed?'. Not marked as read yet: the version marked as read stands.':'. Not marked as read yet.')) : (F.completed?'No changes since the version marked as read.':'');
  }
  function touch(F){
    var s=snap(F);
    if(s===F.saved){F.dirty=false;lsDel(F);clearTimeout(F.timer);live(F,F.fail?'warn':'',F.fail?F.lastFail:(F.lastOk||''));buttons(F);mark();return;}
    F.dirty=true; F.size=s.length; lsSet(F); buttons(F); mark();
    if(!F.fail) live(F,'','Unsaved changes: a draft is saved in a moment…');
    clearTimeout(F.timer); F.timer=setTimeout(function(){saveDraft(F,true);},2000);
    if(!F.maxTimer) F.maxTimer=setTimeout(function(){F.maxTimer=null; if(F.dirty&&!F.busy) saveDraft(F,true);},15000);
  }
  function failed(F,r,note){
    F.fail=(F.fail||0)+1; lsSet(F);
    var b=r&&r.body, why=b&&b.error? b.error : (r? 'The server answered '+r.status+'.' : 'The server could not be reached.');
    var hard=!!(b&&(b.too_long||b.login||r.status===400)), wait=Math.min(60,5*Math.pow(2,F.fail-1));
    F.lastFail='NOT SAVED on the server. '+esc(why)+' What you typed is kept in this browser'+(hard?'.':'; trying again in '+wait+' s.')
      +(b&&b.login?" <a href='/login' target='_blank'>Log in in a new tab</a>, come back here and press Save draft now.":'')+(note?' '+note:'');
    live(F,'warn',F.lastFail); mark();
    clearTimeout(F.timer);
    if(!hard) F.timer=setTimeout(function(){saveDraft(F,true);},wait*1000);
    return false;
  }
  function saveDraft(F,auto,keepalive){
    clearTimeout(F.timer);
    if(F.busy){F.again=true;return F.pending;}
    var sent=snap(F);
    F.busy=true; if(!F.fail) live(F,'','Saving the draft…');
    F.pending=post({action:'draft',auto:!!auto,item:F.data.item,unit:F.unit,record:F.data.record,p:scanNow(),j:JSON.parse(sent)},keepalive).then(function(r){
      F.busy=false;
      if(!(r.body&&r.body.ok)) return failed(F,r);
      F.fail=0; F.saved=sent;
      if(r.body.saved==='draft'){F.draft={id:r.body.id,ts:r.body.ts};} else if(!r.body.id){F.draft=null;}
      F.basis=seen(F);
      if(snap(F)===sent){F.dirty=false;lsDel(F);}
      F.lastOk=rest(F); live(F,'ok',F.lastOk); buttons(F); mark();
      if(F.again||snap(F)!==sent){F.again=false;touch(F);}
      return true;
    },function(){F.busy=false;return failed(F,null);});
    return F.pending;
  }
  function flushOthers(F){
    var o=forms.filter(function(G){return G!==F&&G.data.can&&snap(G)!==G.saved;});
    return Promise.all(o.map(function(G){return saveDraft(G,true);})).then(function(rs){return rs.every(function(x){return x!==false;});});
  }
  function here(F,id){
    var a=[]; if(id) a.push('saved='+encodeURIComponent(id)); if(lists.record) a.push('rec='+encodeURIComponent(lists.record)); if(scanNow()) a.push('p='+scanNow());
    return location.pathname+(a.length?'?'+a.join('&'):'')+'#iqf-'+F.unit;
  }
  function askOverride(F,unread,go){
    var box=F.el.querySelector('[data-role=override]'); box.hidden=false;
    box.innerHTML="<b>"+unread.length+" record"+(unread.length===1?'':'s')+" named for this item "+(unread.length===1?'is':'are')+" not marked as read yet:</b><ul>"
      +unread.map(function(u){return "<li><a href='"+location.pathname+"?rec="+encodeURIComponent(u.record)+"'>"+esc(u.type||'')+": "+esc(u.title)+"</a></li>";}).join('')
      +"</ul><div class='row'><button type='button' data-ov='yes'>Mark the issue as read all the same</button><button type='button' data-ov='no' class='go'>Not yet</button></div>";
    box.querySelector('[data-ov=yes]').onclick=function(){box.hidden=true;submit(F,go,'reading',true);};
    box.querySelector('[data-ov=no]').onclick=function(){box.hidden=true;live(F,'','The issue is not marked as read. '+(F.lastOk||''));};
    live(F,'warn','The issue is not marked as read yet: see the note under the buttons.');
    if(box.scrollIntoView) box.scrollIntoView({block:'nearest'});
  }
  function submit(F,go,role,override){
    clearTimeout(F.timer);
    var sent=snap(F), others=flushOthers(F);
    live(F,'','Saving…');
    (F.pending||Promise.resolve()).then(function(){
      return post({action:'submit',item:F.data.item,unit:F.unit,record:F.data.record,p:scanNow(),j:JSON.parse(sent),role:role,go:go?'next':'',override:!!override,seen:(F.completed||{}).id||null});
    }).then(function(r){
      if(r.status===409&&r.body&&r.body.need_override){askOverride(F,r.body.unread,go);return;}
      if(!(r.body&&r.body.ok)){failed(F,r,'It is not marked as read.');return;}
      F.fail=0;
      if(role==='adjudication'){live(F,'ok','Saved as the adjudication at '+clock()+'. Your own reading and its draft are as they were. Nothing in the corpus was changed.');return;}
      F.saved=sent; F.completed={id:r.body.id,ts:r.body.ts,version:r.body.version}; F.draft=null; F.basis=seen(F);
      if(snap(F)===sent){F.dirty=false;lsDel(F);}
      F.lastOk='Marked as read at '+clock()+' (version '+r.body.version+'). Nothing in the corpus was changed.'; live(F,'ok',F.lastOk); buttons(F); mark();
      others.then(function(ok){
        if(!ok){live(F,'ok',F.lastOk+' The page stays as it is: the other reading on it is not saved on the server yet.');return;}
        leaving=true; location.assign(r.body.next||here(F,r.body.id));
      });
    },function(){failed(F,null,'It is not marked as read.');});
  }
  function discard(F,btn){
    if(btn.dataset.sure!=='1'){
      btn.dataset.sure='1'; btn.textContent=F.completed?'Click again to go back to the version marked as read':'Click again to empty the form';
      setTimeout(function(){if(btn.dataset.sure==='1') buttons(F);},5000); return;
    }
    clearTimeout(F.timer);
    var others=flushOthers(F);
    (F.pending||Promise.resolve()).then(function(){return post({action:'discard',item:F.data.item,unit:F.unit,record:F.data.record});}).then(function(r){
      if(!(r.body&&r.body.ok)){failed(F,r);return;}
      lsDel(F); F.dirty=false; F.draft=null; F.saved=snap(F); mark();
      others.then(function(){leaving=true; location.assign(here(F,''));});
    },function(){failed(F,null);});
  }
  function notice(F,html){
    var old=F.box.querySelector('.iqrec'); if(old) old.remove();
    if(!html) return null;
    var n=document.createElement('div'); n.className='iqrec'; n.innerHTML=html; F.el.parentNode.insertBefore(n,F.el); return n;
  }
  function recover(F,loc){
    var server=F.saved, same=JSON.stringify(loc.seen||[])===JSON.stringify(F.basis);
    function useLocal(){fill(F,loc.j);touch(F);}
    function useServer(){fill(F,JSON.parse(server));lsDel(F);F.dirty=false;clearTimeout(F.timer);notice(F,null);live(F,'',F.lastOk||'');buttons(F);mark();}
    fill(F,loc.j);
    if(snap(F)===server){lsDel(F);return;}                    // the server has it already
    if(same){
      var n=notice(F,"Recovered: what you typed in this browser at "+esc(day(loc.t))+" had not reached the server. It is in the form again and is being saved as a draft. <a href='#' data-r='server'>Show what the server has instead</a>");
      n.querySelector('[data-r=server]').onclick=function(e){e.preventDefault();useServer();};
      touch(F);
    } else {
      fill(F,JSON.parse(server));
      var m=notice(F,"What you typed in this browser at "+esc(day(loc.t))+" was never saved on the server, and this reading has been saved from elsewhere since. The form shows what the server has. <a href='#' data-r='local'>Put what was typed here into the form</a> <a href='#' data-r='drop'>Discard it</a>");
      m.querySelector('[data-r=local]').onclick=function(e){e.preventDefault();notice(F,null);useLocal();};
      m.querySelector('[data-r=drop]').onclick=function(e){e.preventDefault();useServer();};
    }
  }
  function init(el){
    var F={el:el,unit:el.dataset.unit,data:JSON.parse(el.querySelector('script.iqdata').textContent),fail:0};
    F.box=el.closest('.iqf'); F.completed=F.data.completed; F.draft=F.data.draft; F.basis=seen(F); forms.push(F);
    fill(F,F.data.j); F.saved=snap(F);
    if(!F.data.can) return;
    buttons(F);
    var loc=lsGet(F); if(loc&&loc.j) recover(F,loc);
    el.addEventListener('input',function(){touch(F);});
    el.addEventListener('change',function(){touch(F);});
    el.addEventListener('click',function(e){
      var t=e.target, act=t.dataset?t.dataset.act:null, box;
      if(t.classList.contains('iqclear')){e.preventDefault();Array.prototype.forEach.call(el.querySelectorAll('input[type=radio][name="'+t.dataset.clear+'"]'),function(r){r.checked=false;});touch(F);return;}
      if(act==='add-proposal'){box=el.querySelector('[data-role=proposals]');var c=card({});box.appendChild(c);renumber(box);c.querySelector('[data-f=kind]').focus();touch(F);return;}
      if(t.classList.contains('prm')){
        var cd=t.closest('.iqprop'), full=Array.prototype.some.call(cd.querySelectorAll('input,select,textarea'),function(x){return x.value;});
        if(full&&t.dataset.sure!=='1'){t.dataset.sure='1';t.textContent='click again to remove';setTimeout(function(){t.dataset.sure='';t.textContent='remove';},4000);return;}
        box=cd.parentNode; if(armed&&cd.contains(armed.btn)) disarm(); cd.remove(); renumber(box); touch(F); return;
      }
      if(t.classList.contains('radd')){t.previousElementSibling.insertAdjacentHTML('beforeend',rangeRow({}));touch(F);return;}
      if(t.classList.contains('rrm')){if(armed&&t.closest('.rg').contains(armed.btn)) disarm(); t.closest('.rg').remove();touch(F);return;}
      if(t.classList.contains('rcur')){t.closest('.rg').querySelector('[data-f="'+t.dataset.end+'"]').value=scanNow()||'';touch(F);return;}
      if(t.classList.contains('rpick')){if(armed&&armed.btn===t){disarm();}else{disarm();armed={F:F,btn:t};t.classList.add('armed');t.textContent='click a region';}return;}
      if(act==='draft'){saveDraft(F,false);return;}
      if(act==='submit'){submit(F,false,'reading');return;}
      if(act==='submit-go'){submit(F,true,'reading');return;}
      if(act==='adjudicate'){submit(F,false,'adjudication');return;}
      if(act==='discard'){discard(F,t);return;}
    });
  }
  function disarm(){if(armed){armed.btn.classList.remove('armed');armed.btn.textContent='pick';armed=null;}}
  window.IQpick=function(scan,b){
    if(!armed) return false;
    var rg=armed.btn.closest('.rg'), end=armed.btn.dataset.end, F=armed.F;
    rg.querySelector('[data-f="'+end+'"]').value=scan; rg.querySelector('[data-f="'+end+'_region"]').value=b.n;
    disarm(); touch(F); return true;
  };
  document.addEventListener('keydown',function(e){if(e.key==='Escape') disarm();});
  var posTimer=null,lastPos=null;
  window.IQpos=function(n){
    if(!lists.can||!n) return;
    clearTimeout(posTimer);
    posTimer=setTimeout(function(){var k=lists.item+'|'+lists.record+'|'+n; if(k===lastPos) return; lastPos=k; post({action:'position',item:lists.item,record:lists.record,p:n},true).catch(function(){});},900);
  };
  Array.prototype.forEach.call(document.querySelectorAll('form.iqform1'),init);
  window.IQforms=forms;
  if(scanNow()) window.IQpos(scanNow());
  function flush(){forms.forEach(function(F){if(F.data.can&&F.dirty){lsSet(F); if(!F.busy) saveDraft(F,true,true);}});
    if(lists.can&&scanNow()){var k=lists.item+'|'+lists.record+'|'+scanNow(); if(k!==lastPos){lastPos=k; post({action:'position',item:lists.item,record:lists.record,p:scanNow()},true).catch(function(){});}}}
  window.addEventListener('pagehide',flush);
  window.addEventListener('beforeunload',function(e){
    if(leaving) return;
    flush();
    if(forms.some(function(F){return F.dirty&&(F.fail||F.size>50000);})){e.preventDefault();e.returnValue='';}   // not saved, or too long to send while the page closes
  });
})();
</script>"""


def last_scan(iid, it, recs):
    """The issue's last scan: the highest page image on this server, the issue table's count of pages, or the last
    scan of a record — whichever is highest, so that no page of the issue is out of the viewer's reach."""
    nums = [0]
    try:
        for name in _G["pages_of"](iid):
            m = re.search(r"(\d+)", name)
            if m:
                nums.append(int(m.group(1)))
    except Exception:
        pass
    try:
        nums.append(int(float((it.get("facts") or {}).get("pages") or 0)))
    except (TypeError, ValueError):
        pass
    nums += [r.get("last") or 0 for r in recs]
    return max(nums)


def item_page(n, qs, user, render=None):
    q = queue()
    title = f"Inspection · item {n}"
    if not q:
        return queue_page(qs, user, render)
    it = q["by_n"].get(n)
    vis = [x["n"] for x in visible_items(user)]
    if not it or (n not in vis and not is_lead(user)):
        return _render(render, title, [CSS, "<h1>No such item in your queue</h1><p><a href='/review/inspect'>&larr; the queue</a></p>"])
    can = bool(user) and user != "guest"
    if can and reader_mode(user) == "blind":
        return _render(render, title, [CSS, "<h1>Inspection</h1>", _blind_notice(), "<p><a href='/review/inspect'>&larr; the queue</a></p>"])
    lead = is_lead(user)
    iid = it["issue"]
    sc = sidecar(iid)
    recs = (sc or {}).get("records", [])
    byid = (sc or {}).get("by_id", {})
    cur = current()
    sel = (qs.get("rec") or [""])[0]
    p_asked = (qs.get("p") or [""])[0]
    pos = position(user) if can and not sel and not p_asked else None
    if pos and pos.get("item") != n:
        pos = None
    if sel not in byid:
        sel = (pos or {}).get("record")                      # where the reader last was in this item
    if sel not in byid:
        sel = it.get("record") if it["unit"] == "record" else None
        if sel not in byid:
            todo = [r for r in unread_named(user, it, cur) if r in byid]
            sel = (todo or [f["record"] for f in it.get("focus", []) if f["record"] in byid] or [r["id"] for r in recs] or [None])[0]
    rec = byid.get(sel)
    n_pages = last_scan(iid, it, recs)
    try:
        pno = int(p_asked)
    except ValueError:
        pno = 0
    if not pno:
        pno = (pos or {}).get("p") or (rec or {}).get("first") or 1
    blocks = {b["key"]: b["title"] for b in q.get("blocks", [])}
    k = vis.index(n) if n in vis else -1
    prev_n = vis[k - 1] if k > 0 else None
    next_n = vis[k + 1] if 0 <= k < len(vis) - 1 else None
    pr = progress(user, [q["by_n"][x] for x in vis]) if can else None
    named = [f["record"] for f in it.get("focus", []) if f["record"] in byid]
    waiting = [r for r in unread_named(user, it, cur) if r in byid] if can else []
    first = pr["first_unread"] if pr else None
    nav = ("<div class='iqtop'>"
           + (f"<a class='b' href='/review/inspect/{prev_n}'>&larr; item {prev_n}</a>" if prev_n else "<a class='b off'>&larr;</a>")
           + f"<b>Item {n}</b> <span class='fine'>({k + 1 if k >= 0 else '–'} of {len(vis)} in your queue)</span>"
           + (f"<a class='b' href='/review/inspect/{next_n}'>item {next_n} &rarr;</a>" if next_n else "<a class='b off'>&rarr;</a>")
           + (f"<a class='b go' href='/review/inspect/{first}'>next unread: item {first}</a>" if can and first and first != n else "")
           + "<a class='b' href='/review/inspect'>the queue</a>"
           + (f"<span class='fine' id='iqprog'>{_progress_line(pr)}" + (f" · this item: {len(named) - len(waiting)} of {len(named)} named records read" if named else "") + "</span>" if can else "")
           + "</div>")
    head = [CSS, _G["howto"](HOWTO_ITEM), nav,
            f"<h1 style='margin:4px 0'>{_esc(item_title(it))}</h1>",
            f"<p class='muted' style='margin:2px 0 8px'>Block {it['block']} · {_esc(blocks.get(it['block'], ''))}" + (f" · {_esc(it.get('category'))}" if it.get("category") else "")
            + f" · here because: <b>{_esc('; '.join(it.get('reasons', [])))}</b></p>"]
    saved = (qs.get("saved") or [""])[0]
    if saved:
        row = next((r for r in reversed(readings()) if r.get("id") == saved and r.get("user") == user), None)
        if row:
            what = "The adjudication" if row.get("role") == "adjudication" else "Your reading"
            head.append(f"<div class='iqsaved'>{what} of {'the issue' if row.get('unit') == 'issue' else 'the record ' + _esc(row.get('record'))} was marked as read at "
                        f"{_esc(row['ts'][11:19])} (version {row.get('version') or '?'}). Nothing in the corpus was changed."
                        + (" Every record named for this item is read; the reading of the issue is on the right." if (qs.get("listed") or [""])[0] else "") + "</div>")
    if it.get("missing_entries"):
        head.append("<div class='iqbox'><b>Listed stories without a record at their place</b> (from the contents reading): "
                    + "; ".join(f"“{_esc(e.get('title'))}” <a href='#' class='iqgo' data-p='{e.get('scan')}'>scan {e.get('scan')}</a>" for e in it["missing_entries"]) + "</div>")
    # left: the scan
    jumps = []
    if rec and rec.get("first") is not None:
        jumps.append(f"<a href='#' class='j iqgo' data-p='{rec['first']}'>record start</a>")
        if rec.get("last") not in (None, rec.get("first")):
            jumps.append(f"<a href='#' class='j iqgo' data-p='{rec['last']}'>record end</a>")
    try:
        toc_scans = (_G["VP"].contents_reading(iid) or {}).get("toc_scans") or []
    except Exception:
        toc_scans = []
    jumps += [f"<a href='#' class='j iqgo' data-p='{s}'>contents ({s})</a>" for s in toc_scans[:3]]
    left = (f"<div class='iqscan' id='iqv' data-issue='{_esc(iid)}' data-pages='{n_pages}' data-rec='{_esc(sel or '')}' data-item='{n}' data-start='{pno}'>"
            "<div class='iqbar'><button type='button' id='iqprev' title='the page before (left arrow key)'>&larr;</button>"
            f"<span>scan <input id='iqp' value='{pno}' inputmode='numeric'> of {n_pages or '?'}</span>"
            "<button type='button' id='iqnext' title='the page after (right arrow key)'>&rarr;</button>" + "".join(jumps)
            + "<button type='button' id='iqzoom' title='the scan over the whole window, and back (Esc)'>large</button>"
            f"<a class='j' id='iqfull' target='_blank' href='/issue/{_esc(iid)}/p/{pno}'>page viewer</a></div>"
            "<div class='noimgnote'>The image of this scan is not on the server. The regions below are drawn from the layout file alone.</div>"
            f"<div class='scanwrap'><img id='iqimg' src='/img/{_esc(iid)}/page_{pno:04d}.png' alt='the scan'>"
            "<svg id='iqsvg' class='iqsvg' viewBox='0 0 1000 1400' preserveAspectRatio='none'></svg></div>"
            "<div class='iqon' id='iqon'></div></div>")
    # middle: what there is
    mid = ["<div class='iqmid'>", f"<div class='iqbox iqfacts'>{_facts_issue(it, sc)}" + (f"<br>{_facts_issue_csv(it)}" if _facts_issue_csv(it) else "")
           + "".join(f"<br><span class='fine'>{x}</span>" for x in _known_issue(iid)) + "</div>",
           _records_box(it, sc, sel, user, cur, can), _contents_box(it, sc)]
    if rec:
        mid += [_record_nav(it, recs, rec), _record_box(it, rec), _text_box(it, rec)]
    mid.append("</div>")
    # right: the reader's forms, each with its own draft and its own completed versions. On an issue item the reading of
    # the issue comes first once no record named for the item waits to be read and the reader did not ask for a record
    f_rec, f_iss = [], []
    if rec:
        t = "record:" + rec["id"]
        comp, draft = working(user, t) if can else (None, None)
        f_rec.append(record_form(it, rec, comp, draft, user, can, lead))
        if lead:
            f_rec.append(_others_box(user, t, cur))
    if it["unit"] == "issue":
        t = "issue:" + iid
        comp, draft = working(user, t) if can else (None, None)
        f_iss.append(issue_form(it, comp, draft, user, can, lead))
        if lead:
            f_iss.append(_others_box(user, t, cur))
    asked = (qs.get("rec") or [""])[0] in byid and not (qs.get("listed") or [""])[0]
    issue_first = bool(f_iss) and not asked and not (can and waiting)
    right = ["<div class='iqform'>"]
    if f_iss and f_rec:
        a, b = "<a href='#iqf-issue'>of the issue</a>", "<a href='#iqf-record'>of the record shown</a>"
        right.append(f"<p class='fine' style='margin:0 0 6px'>Two readings on this item, each saved by itself: {a if issue_first else b} · {b if issue_first else a}. "
                     + (f"{len(waiting)} of the records named for the item wait to be read." if can and waiting else "The item counts as read when the reading of the issue is marked as read.") + "</p>")
    right += (f_iss + f_rec) if issue_first else (f_rec + f_iss)
    right.append("</div>")
    lists = {"kinds": [list(x) for x in PROPOSAL_KINDS], "types": list(TYPES), "certainty": [k for k, _ in CERTAINTY], "item": n, "record": sel, "can": can,
             "max": MAX_BODY}
    data = "<script type='application/json' id='iqlists'>" + json.dumps(lists, ensure_ascii=False).replace("</", "<\\/") + "</script>"
    return _render(render, title, head + ["<div class='iq'>", left, *mid, *right, "</div>", data, JS], path=f"/review/inspect/{n}")


# ---- what the readings say --------------------------------------------------------------------------------------

def standing(user=None):
    """The completed readings that stand, one per reader, role and target, for the items of the queue; a reader's own
    when user is given and is not a lead. Drafts are not readings and are not in it."""
    q = queue() or {}
    rows = [r for r in current().values() if r.get("queue") == q.get("name")]
    if user is not None and not is_lead(user):
        rows = [r for r in rows if r.get("user") == user]
    return sorted(rows, key=lambda r: (r.get("item") or 0, r.get("target") or "", r.get("role") != "adjudication", r.get("user") or ""))


def proposals_list(rows):
    """Every proposed correction of the given readings, one entry each, with the reading it comes from. Each is a
    proposal: "proposed" is the only state this module ever gives it."""
    out = []
    for r in rows:
        for k, p in enumerate((r.get("j") or {}).get("proposals") or [], 1):
            out.append({"item": r.get("item"), "issue": r.get("issue"), "record": r.get("record"), "target": r.get("target"), "reader": r.get("user"),
                        "role": r.get("role"), "reading": r.get("id"), "version": r.get("version"), "marked_as_read": r.get("ts"), "n": k, **p, "state": "proposed"})
    return out


def summary_page(qs, user, render=None):
    q = queue()
    head = [CSS, _G["howto"](
        "What the readings say so far: every completed reading that stands (the last version each reader marked as read, for each issue or record), and the "
        "corrections they propose, one line each. This is a list for the person who decides: every line is a proposal, nothing on it has been applied to the "
        "corpus, and nothing is applied from this page. Drafts are not readings and are not listed. A reader sees their own readings; a lead sees every "
        "reader's, and where two readers differ on what a record is."),
        "<h1>What the readings say</h1><p><a href='/review/inspect'>&larr; the queue</a></p>"]
    if not q:
        return _render(render, "Inspection · readings", head + ["<div class='empty'>No queue on this server yet.</div>"], path="/review/inspect/summary")
    rows = standing(user)
    lead = is_lead(user)
    props = proposals_list(rows)
    mine_open = sum(1 for (u, role, t) in open_drafts() if u == user)
    head.append(_G["stats_html"]([(len(rows), "completed readings that stand"), (sum(1 for r in rows if (r.get("j") or {}).get("proposals")), "of them with corrections proposed"),
                                  (len(props), "proposed corrections"), (len({r.get("user") for r in rows}), "readers"), (mine_open, "your open drafts (not listed)")]))
    if lead:
        head.append("<p><a href='/review/inspect/export.json'>Every completed reading that stands and every proposed correction, as a file (JSON)</a></p>")
        by_t = {}
        for r in rows:
            if r.get("role") == "reading" and r.get("unit") == "record":
                by_t.setdefault(r["target"], []).append(r)
        diff = [(t, rs) for t, rs in by_t.items() if len({(x.get("j") or {}).get("is") for x in rs}) > 1]
        if diff:
            head.append("<h2>Records the readers read differently</h2><table class='iqt'><tr><th>item</th><th>record</th><th>readings</th></tr>"
                        + "".join(f"<tr><td class='num'><a href='/review/inspect/{rs[0].get('item')}?rec={urllib.parse.quote(rs[0].get('record') or '')}'>{rs[0].get('item')}</a></td>"
                                  f"<td>{_esc(rs[0].get('record'))}</td><td>" + "; ".join(f"{_esc(_name(x['user']))}: {_esc(_label(RECORD_IS, (x.get('j') or {}).get('is')))}" for x in rs)
                                  + "</td></tr>" for t, rs in sorted(diff)) + "</table>")
    tally = Counter((r.get("unit"), (r.get("j") or {}).get("is")) for r in rows if r.get("role") == "reading")
    if tally:
        head.append("<h2>Judgments</h2><p class='fine'>Counts of readings in this queue, not of the corpus.</p><table class='iqt'><tr><th>of</th><th>judgment</th><th>readings</th></tr>"
                    + "".join(f"<tr><td>{u}</td><td>{_esc(_label(RECORD_IS if u == 'record' else ISSUE_IS, k) or '(not said)')}</td><td class='num'>{n}</td></tr>"
                              for (u, k), n in sorted(tally.items(), key=lambda kv: (kv[0][0], -kv[1]))) + "</table>")
    if props:
        link = lambda x: f"/review/inspect/{x.get('item')}" + (f"?rec={urllib.parse.quote(x['record'])}" if x.get("record") else "")
        head.append("<h2>Proposed corrections</h2><p class='fine'>Each line is a proposal of a reader. None is applied until the project lead approves it, and then in a separate step.</p>"
                    "<table class='iqt'><tr><th>item</th><th>issue or record</th><th>reader</th><th>proposed</th><th>title</th><th>author</th><th>class</th><th>scans</th>"
                    "<th>with · part</th><th>sure?</th><th>note</th></tr>"
                    + "".join(f"<tr><td class='num'><a href='{link(x)}'>{x.get('item')}</a></td><td>{_esc(x.get('record') or x.get('issue'))}</td>"
                              f"<td>{_esc(_name(x.get('reader')))}{' (adjudication)' if x.get('role') == 'adjudication' else ''}</td><td>{_esc(PROPOSAL_SHORT.get(x.get('kind'), ''))}</td>"
                              f"<td>{_esc(x.get('title'))}</td><td>{_esc(x.get('author'))}</td><td>{_esc(x.get('type') or '')}</td>"
                              f"<td>{_esc(', '.join(_range_text(g) for g in x.get('ranges') or []))}</td>"
                              f"<td>{_esc(' · '.join(b for b in (x.get('related'), ('part ' + (x.get('part') or '?') + (' of ' + x['of'] if x.get('of') else '')) if (x.get('part') or x.get('of')) else '') if b))}</td>"
                              f"<td>{_esc(x.get('certainty') or '')}</td><td class='fine' style='white-space:pre-wrap'>{_esc(x.get('note'))}</td></tr>" for x in props) + "</table>")
    body = []
    for r in rows:
        body.append(f"<tr><td class='num'><a href='/review/inspect/{r.get('item')}" + (f"?rec={urllib.parse.quote(r['record'])}" if r.get("record") else "") + f"'>{r.get('item')}</a></td>"
                    f"<td>{_esc(r.get('record') or r.get('issue'))}</td><td>{_esc(_name(r.get('user')))}{' (adjudication)' if r.get('role') == 'adjudication' else ''}</td>"
                    f"<td>{_esc(_summary_of(r))}</td><td>{_esc(_proposal_of(r))}</td><td class='fine' style='white-space:pre-wrap'>{_esc((r.get('j') or {}).get('note') or '')}</td>"
                    f"<td class='fine'>{_esc(_when(r.get('ts')))} · v{r.get('version') or '?'}</td></tr>")
    table = ("<h2>The readings</h2><table class='iqt'><tr><th>item</th><th>issue or record</th><th>reader</th><th>judgment</th><th>corrections proposed</th><th>note</th><th>marked as read</th></tr>"
             + "".join(body) + "</table>") if body else "<div class='empty'>No reading has been marked as read yet.</div>"
    return _render(render, "Inspection · readings", head + [table], path="/review/inspect/summary")


def export_json(user):
    """Every completed reading that stands and every proposed correction, with the queue's name and release, for a
    lead; None for anyone else."""
    if not is_lead(user):
        return None
    q = queue() or {}
    rows = standing(user)
    return json.dumps({"queue": q.get("name"), "release": q.get("release"), "exported": _now(), "by": user,
                       "note": "the completed readings that stand (each reader's last version per issue or record) and their proposed corrections; "
                               "proposals, not changes to the corpus: none is applied until the project lead approves it",
                       "readings": rows, "proposals": proposals_list(rows), "versions_in_the_log": len(readings()),
                       "open_drafts_not_included": len(open_drafts())}, ensure_ascii=False, indent=1)


def _render(render, title, body, path="/review/inspect"):
    html_ = "".join(body)
    return render(title, html_, path=path) if render else html_
