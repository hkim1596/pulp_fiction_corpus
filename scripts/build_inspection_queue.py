#!/usr/bin/env python3
"""The inspection queue: the issues and records a person reads first on /review/inspect.

One sequential queue — every magazine issue without a story record first (the Argosy issues of June and September
1897 at the head), then selected cases of what can go wrong in the reconstruction, then the early magazines whose
contents page was not read. This script writes that queue from a release candidate. PURPOSE below goes into the
queue file and its report as it stands.

Read-only on the corpus. It reads a release folder (issues.csv, manifest.json, stories.jsonl, parallel.jsonl) and the
contents readings (data/assembly_v2/rules/<issue>/analysis.json), and writes only under data/review/inspection/:

    queue.json            the items in reading order, each an issue or a record, with why it is there
    issues/<issue>.json   for every issue the queue touches: its records without their text (type, title, pages,
                          regions, the release's marks) and where each record's line lies in the release files, so
                          that the site shows the text of the candidate itself
    queue-report.md       the counts, checked against the candidate's own issues.csv and manifest, and the rules

Three blocks, in this order; an issue or a record is in the queue once (a case that falls in an issue already queued
as a whole is listed inside that issue's item, not a second time):

  A  every magazine issue in the corpus without a story record (story records are stories of fifty words or more);
     the long features marked story_likely in them are the records to look at first
  B  selected cases, a fixed number per kind (--per-category, 8), the clearest first, one per magazine title:
       missing        issues whose contents page lists stories at whose place no record begins and that no record
                      is marked as holding (the release's own matching: within a page, under its title)
       merged         records marked merge_suspect (the contents page lists another story inside them)
       fragmented     issues with the most records of type story under fifty words
       misclassified  long features marked story_likely that no person has read yet, the longest first
       advertisement  story records with the most paragraphs that pass the assembly rules' own selling test
                      (pipeline/s08_assemble_rules.sells)
       serial         serial instalments with a part number and no link to the part before or after
       ocr            the issues whose reading is incomplete or that lost pages at the source, and the story
                      records with the lowest share of dictionary words (300 words or more)
  C  the magazine issues of the 1890s and 1900s without a contents reading

    python3 scripts/build_inspection_queue.py --release data/release/1.0rc-2026-12-23d --plan     # counts only
    python3 scripts/build_inspection_queue.py --release data/release/1.0rc-2026-12-23d --lead <account>
"""
import argparse
import csv
import json
import os
import re
import sys
import time
from collections import Counter, defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, "pipeline"), os.path.join(ROOT, "scripts")]

VERSION = "1"
# The project lead's wording of 27 December 2026, word for word; the queue file and its report carry it.
PURPOSE = ("The inspection queue is a purposive collection of cases for review and correction. Independent evaluation "
           "samples will be designed separately, with prior inspection and correction histories documented.")
MIN_STORY_WORDS = 50
FIRST = ("argosy_1897_06_oundvolume", "argosy_1897_09_oundvolume")
EARLY = ("1890s", "1900s")
OCR_LOW_WORDS = 300
BLOCKS = (("A", "Magazine issues without a story record"),
          ("B", "Selected cases"),
          ("C", "Early magazines without a contents reading"))
CATEGORIES = (("missing", "stories the contents page lists and no record begins"),
              ("merged", "records that may hold more than one story"),
              ("fragmented", "stories in pieces"),
              ("misclassified", "stories typed as features"),
              ("advertisement", "advertising inside a story"),
              ("serial", "serial instalments without their links"),
              ("ocr", "reading (OCR) problems"))
RULES = {
    "A": "every magazine issue in the corpus whose story_records is 0 in issues.csv; the features marked story_likely in them are listed as the records to look at first",
    "missing": "issues with a contents reading, ranked by the number of entries of type story (placing confidence 0.8 or more) at whose scan no record begins under its title, "
               "no story record begins within a page, and that no record is marked as holding",
    "merged": "records marked merge_suspect, ranked by the number of story entries the contents page places inside them, then by length",
    "fragmented": "issues ranked by their number of records of type story under fifty words",
    "misclassified": "features marked story_likely without a reader's reading, the longest first",
    "advertisement": "story records ranked by the number of paragraphs (eight words or more) that pass the assembly rules' selling test",
    "serial": "story records with a serial part number and neither a link to the part before nor to the part after, from the titles with most issues in the corpus first",
    "ocr": "the issues whose OCR status is not complete or that lost pages at the source; then story records of 300 words or more with the lowest share of dictionary words",
    "C": "magazine issues of the 1890s and 1900s whose contents_reading is not True in issues.csv, by cover date",
    "spread": "in block B at most one item per magazine title in a kind, unless too few titles have a case",
    "once": "an issue or a record is in the queue once; a case inside an issue already queued as a whole is listed in that issue's item",
}


def out_dir(root=ROOT):
    return os.path.join(root, "data", "review", "inspection")


def read_json(p):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def as_int(v, default=0):
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return default


def magazine_issues(release):
    """The magazine issues in the corpus, from the candidate's issues.csv: id -> row."""
    with open(os.path.join(release, "issues.csv"), encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    return {r["id"]: r for r in rows if str(r.get("status") or "").startswith("in the corpus") and (r.get("kind") or "magazine") == "magazine"}, len(rows)


def by_date(row):
    return (row.get("cover_date") or "9999", row["id"])


def _toks(t):
    return set(re.findall(r"[a-z0-9]+", (t or "").lower())) - {"the", "a", "an", "of", "and", "short", "novelet", "novel"}


def same_title(a, b):
    """scripts/release_corpus.same_title: one's words within the other's, or half of the words shared."""
    x, y = _toks(a), _toks(b)
    if not x or not y:
        return False
    return x <= y or y <= x or len(x & y) / len(x | y) >= 0.5


_SELL = {"fn": None, "error": None}


def sell_hits(text):
    """The paragraphs of a story's text that pass the assembly rules' selling test: their indices."""
    if _SELL["fn"] is None:
        try:
            import s08_assemble_rules as S
            _SELL["fn"] = S.sells
        except Exception as e:                       # the queue is still written; the report says the kind could not be chosen
            _SELL["fn"], _SELL["error"] = False, f"{type(e).__name__}: {e}"
    fn = _SELL["fn"]
    if not fn or not text:
        return []
    out = []
    for k, p in enumerate(text.split("\n\n")):
        if len(p) < 40 or len(p.split()) < 8:
            continue
        try:
            if fn(p):
                out.append(k)
        except Exception:
            pass
    return out


def light(rec, name, off, ln):
    """A record without its text, as the queue and the site need it."""
    pages = [p for p in (rec.get("pages") or []) if isinstance(p, int)]
    return {"id": rec.get("story_id"), "file": name, "offset": off, "length": ln, "type": rec.get("type"), "title": rec.get("title"), "author": rec.get("author"),
            "n_words": rec.get("n_words") or 0, "first": pages[0] if pages else None, "last": pages[-1] if pages else None, "n_pages": len(pages),
            "corpus": rec.get("corpus"), "status": rec.get("status"), "verified_by": rec.get("verified_by"), "modified_by": rec.get("modified_by") or [],
            "needs_look": bool(rec.get("needs_look")), "flags": rec.get("flags") or [], "assembly": rec.get("assembly"), "confidence": rec.get("confidence"),
            "ocr_quality": rec.get("ocr_quality"), "story_likely": bool(rec.get("story_likely")), "narrative_per100": rec.get("narrative_per100"),
            "reader_type": rec.get("reader_type"), "merge_suspect": bool(rec.get("merge_suspect")), "contents_inside": rec.get("contents_inside"),
            "serial": rec.get("serial"), "work_id": rec.get("work_id"), "work_title": rec.get("work_title"), "department": rec.get("department"),
            "title_source": rec.get("title_source"), "author_source": rec.get("author_source"), "title_as_printed": rec.get("title_as_printed"),
            "author_as_printed": rec.get("author_as_printed"), "rules_version": rec.get("rules_version"), "paratext_postprocess": rec.get("paratext_postprocess"),
            "presented_as_true": bool(rec.get("presented_as_true")), "text_sha1": rec.get("text_sha1"), "fragments": rec.get("fragments") or []}


def _take(rec, iid, sid, name, off, ln, index, cands):
    """One record into the index and, where it is a case of a kind, into the candidates of that kind."""
    pages = [x for x in (rec.get("pages") or []) if isinstance(x, int)]
    typ, words = rec.get("type"), rec.get("n_words") or 0
    title = str(rec.get("title") or "")[:120]
    entry = (sid, typ, words, pages[0] if pages else None, pages[-1] if pages else None, title, name, off, ln)
    base = {"id": sid, "issue": iid, "n_words": words, "title": title, "type": typ}
    found = []
    if rec.get("merge_suspect"):
        inside = [e for e in (rec.get("contents_inside") or []) if e.get("type") in ("story", "serial_part")]
        found.append(("merged", dict(base, n_inside=len(inside), inside=[str(e.get("title") or "")[:90] for e in inside][:6])))
    if typ == "story" and words < MIN_STORY_WORDS:
        found.append(("fragment", base))
    if rec.get("story_likely"):
        found.append(("likely", dict(base, read=bool(rec.get("reader_type")), narrative=rec.get("narrative_per100"))))
    if name == "stories":
        hits = sell_hits(rec.get("text") or "")
        if hits:
            found.append(("advertisement", dict(base, n_hits=len(hits), hits=hits[:40])))
        s = rec.get("serial") or {}
        if isinstance(s.get("part_n"), int) and not s.get("prev") and not s.get("next"):
            found.append(("serial", dict(base, part_n=s.get("part_n"), part_total=s.get("part_total"), work=str(rec.get("work_title") or "")[:90])))
        q = rec.get("ocr_quality")
        if isinstance(q, (int, float)) and q < 0.90 and words >= OCR_LOW_WORDS:
            found.append(("ocr", dict(base, ocr_quality=q)))
    index[iid].append(entry)                         # only when every field was read: the record is in the index and in its kinds, or in neither
    for kind, c in found:
        cands[kind].append(c)


def scan_release(release, mags, log=print):
    """One pass over stories.jsonl and parallel.jsonl. -> (index, cands, files): index[issue] = the issue's records as
    small tuples (id, type, words, first scan, last scan, title, file, offset, length); cands[kind] = the records that
    are candidates of a kind of block B; files[name] = lines and bytes read."""
    index = defaultdict(list)
    cands = defaultdict(list)
    files = {}
    for name in ("stories", "parallel"):
        p = os.path.join(release, name + ".jsonl")
        n = off = 0
        t0 = time.time()
        with open(p, "rb") as f:
            for line in f:
                ln = len(line)
                try:
                    rec = json.loads(line)
                except Exception:
                    off += ln
                    n += 1
                    continue
                iid, sid = rec.get("issue"), rec.get("story_id")
                if iid in mags and sid:
                    try:
                        _take(rec, iid, sid, name, off, ln, index, cands)
                    except Exception as e:           # a record whose fields are not as expected: named in the report, not a reason to stop
                        cands["_odd"].append({"id": sid, "why": f"{type(e).__name__}: {e}"[:160]})
                off += ln
                n += 1
        files[name + ".jsonl"] = {"lines": n, "bytes": off}
        log(f"[queue] {name}.jsonl: {n:,} records read in {time.time() - t0:.0f}s")
    return index, cands, files


def contents_of(root, iid):
    """The contents entries the assembly read for an issue, as the release takes them (None without a reading)."""
    a = read_json(os.path.join(root, "data", "assembly_v2", "rules", iid, "analysis.json")) or {}
    toc = a.get("toc")
    if not toc or a.get("toc_kind") == "chapters":
        return None
    return [e for e in toc if isinstance(e, dict)]


def missing_entries(toc, recs, held):
    """The story entries of a contents page that nothing accounts for. recs: the issue's index tuples; held: the titles
    the release marks as lying inside a record. An entry is accounted for when a record begins within a page of its
    scan under its title, or a story record begins within a page of it (the title read differently), or a record is
    marked as holding it."""
    out = []
    for e in toc:
        sc = e.get("scan")
        conf = e.get("confidence")
        if e.get("type") not in ("story", "serial_part") or not isinstance(sc, int) or (isinstance(conf, (int, float)) and conf < 0.8):
            continue
        if any(r[3] is not None and abs(r[3] - sc) <= 1 and (same_title(e.get("title"), r[5]) or (r[1] == "story" and r[2] >= MIN_STORY_WORDS)) for r in recs):
            continue
        if any(same_title(e.get("title"), h) for h in held):
            continue
        cover = [r[0] for r in recs if r[3] is not None and r[4] is not None and r[3] <= sc <= r[4] and r[2] >= MIN_STORY_WORDS]
        out.append({"title": (e.get("title") or "")[:90], "scan": sc, "page": e.get("page"), "covering": cover[:3]})
    return out


def build(release, root=ROOT, per_category=8, first=FIRST, lead=None, log=print, early=EARLY):
    """The queue as a dict (nothing written), with the sidecar plan: (queue, issues_touched, index)."""
    mags, n_rows = magazine_issues(release)
    man = read_json(os.path.join(release, "manifest.json")) or {}
    index, cands, files = scan_release(release, mags, log=log)
    titles = Counter(r.get("magazine") or "" for r in mags.values())

    items = []                       # in the order of selection; sorted into reading order at the end
    issue_item = {}                  # issue -> its item
    record_seen = {}                 # record -> the item it is in (as the item, or as a focus record)

    def add_issue(iid, block, reason, category=None):
        it = issue_item.get(iid)
        if it:
            if reason not in it["reasons"]:
                it["reasons"].append(reason)
            return it, False
        r = mags[iid]
        it = {"id": "issue:" + iid, "unit": "issue", "block": block, "category": category, "issue": iid, "magazine": r.get("magazine"), "cover_date": r.get("cover_date"),
              "decade": r.get("decade"), "reasons": [reason], "focus": [],
              "facts": {k: r.get(k) for k in ("ia_identifier", "genre", "kind", "rules_version", "paratext_postprocess", "contents_reading", "corrected_by_people", "pages",
                                               "empty_pages", "ocr_status", "pages_lost_at_source", "records", "words", "story_records", "story_words", "story_likely_records",
                                               "merge_suspect_records", "read_records", "needs_look", "verified", "presented_as_true", "cover_date_source", "cover_date_archive")}}
        issue_item[iid] = it
        items.append(it)
        return it, True

    def add_focus(it, rid, why):
        if rid in record_seen:
            return False
        it["focus"].append({"record": rid, "why": why})
        record_seen[rid] = it["id"]
        return True

    def add_record(c, category, why, extra=None):
        """A record of block B: an item of its own, or a focus record of its issue's item. -> 'item', 'focus' or None."""
        rid, iid = c["id"], c["issue"]
        if rid in record_seen:
            return None
        if iid in issue_item:
            it = issue_item[iid]
            add_focus(it, rid, why)
            tag = f"{category} (a record listed below)"
            if tag not in it["reasons"]:
                it["reasons"].append(tag)
            return "focus"
        r = mags[iid]
        it = {"id": "record:" + rid, "unit": "record", "block": "B", "category": category, "issue": iid, "record": rid, "magazine": r.get("magazine"),
              "cover_date": r.get("cover_date"), "decade": r.get("decade"), "reasons": [why], "focus": [],
              "facts": {"type": c.get("type"), "title": c.get("title"), "n_words": c.get("n_words"), **(extra or {})}}
        items.append(it)
        record_seen[rid] = it["id"]
        return "item"

    report = {"blocks": {}, "categories": {}, "checks": []}

    # ---- block A: no story record
    a_ids = sorted((i for i, r in mags.items() if as_int(r.get("story_records")) == 0), key=lambda i: by_date(mags[i]))
    head = [i for i in first if i in a_ids]
    a_ids = head + [i for i in a_ids if i not in head]
    likely_by_issue = defaultdict(list)
    for c in cands["likely"]:
        likely_by_issue[c["issue"]].append(c)
    a_focus = 0
    for iid in a_ids:
        it, _ = add_issue(iid, "A", "no story record of fifty words or more")
        for c in sorted(likely_by_issue.get(iid, []), key=lambda c: -c["n_words"]):
            a_focus += add_focus(it, c["id"], "a long feature that reads as narrative (story_likely)")
    a_likely_csv = sum(as_int(mags[i].get("story_likely_records")) for i in a_ids)
    a_with = sum(1 for i in a_ids if as_int(mags[i].get("story_likely_records")) > 0)
    report["blocks"]["A"] = {"issues": len(a_ids), "story_likely_records": a_focus, "issues_with_story_likely": sum(1 for i in a_ids if issue_item[i]["focus"]),
                             "first": head}
    man_none = ((man.get("counts") or {}).get("magazine_issues_without_a_story_record"))
    report["checks"].append({"what": "magazine issues without a story record: issues.csv against the manifest", "queue": len(a_ids), "candidate": man_none,
                             "ok": man_none is None or man_none == len(a_ids)})
    report["checks"].append({"what": "story_likely records in those issues: the records read against issues.csv", "queue": a_focus, "candidate": a_likely_csv, "ok": a_focus == a_likely_csv})
    report["checks"].append({"what": "issues among them with a story_likely record", "queue": report["blocks"]["A"]["issues_with_story_likely"], "candidate": a_with,
                             "ok": report["blocks"]["A"]["issues_with_story_likely"] == a_with})

    # ---- block C: early issues without a contents reading (an issue of block A keeps its place and gains the reason)
    c_ids = sorted((i for i, r in mags.items() if r.get("decade") in early and str(r.get("contents_reading")) != "True"), key=lambda i: by_date(mags[i]))
    c_new = 0
    for iid in c_ids:
        _, new = add_issue(iid, "C", f"no contents reading ({mags[iid].get('decade')})")
        c_new += new
    report["blocks"]["C"] = {"issues_without_contents_reading": len(c_ids), "by_decade": dict(Counter(mags[i].get("decade") for i in c_ids)), "already_in_A": len(c_ids) - c_new,
                             "items": c_new}

    # ---- block B, the cases that are whole issues: OCR status and pages lost, missing, fragmented
    n_cat = Counter()
    avail = {}
    ocr_ids = sorted(i for i, r in mags.items() if (r.get("ocr_status") or "complete") != "complete" or as_int(r.get("pages_lost_at_source")) > 0)
    avail["ocr_issues"] = len(ocr_ids)
    for iid in ocr_ids:
        r = mags[iid]
        why = (f"OCR status {r.get('ocr_status')}" if (r.get("ocr_status") or "complete") != "complete" else f"{as_int(r.get('pages_lost_at_source'))} page(s) lost at the source")
        _, new = add_issue(iid, "B", why, "ocr")
        n_cat["ocr_issues"] += new

    def spread(ranked, key_title, want, take):
        """take(c) -> 'item' | 'focus' | None; at most one item per title, then the rest if too few."""
        got, used, later = 0, set(), []
        for c in ranked:
            if got >= want:
                break
            t = key_title(c)
            if t in used:
                later.append(c)
                continue
            if take(c) == "item":
                got += 1
                used.add(t)
        for c in later:
            if got >= want:
                break
            if take(c) == "item":
                got += 1
        return got

    held_by_issue = defaultdict(list)
    for c in cands["merged"]:
        held_by_issue[c["issue"]].extend(c.get("inside") or [])
    miss = []
    toc_odd = []
    with_toc = 0
    for iid, r in mags.items():
        if str(r.get("contents_reading")) != "True":
            continue
        toc = contents_of(root, iid)
        if not toc:
            continue
        with_toc += 1
        try:
            m = missing_entries(toc, index.get(iid, []), held_by_issue.get(iid, []))
        except Exception as e:                       # a contents reading in an unexpected form: named in the report
            toc_odd.append({"issue": iid, "why": f"{type(e).__name__}: {e}"[:160]})
            continue
        if m:
            miss.append({"issue": iid, "entries": m})
    miss.sort(key=lambda x: (-len(x["entries"]), x["issue"]))
    avail["missing"] = {"issues_with_a_contents_reading_on_disk": with_toc, "issues_with_an_entry": len(miss), "entries": sum(len(x["entries"]) for x in miss)}

    def take_missing(x):
        iid = x["issue"]
        one = len(x["entries"]) == 1
        why = f"{len(x['entries'])} listed stor{'y' if one else 'ies'} with no record at {'its' if one else 'their'} place"
        it, new = add_issue(iid, "B", why, "missing")
        it.setdefault("missing_entries", x["entries"][:20])
        for e in x["entries"]:
            for rid in e.get("covering") or []:
                add_focus(it, rid, f"its pages hold the place of the listed story “{e['title']}” (scan {e['scan']})")
        return "item" if new else "focus"
    n_cat["missing"] = spread(miss, lambda x: mags[x["issue"]].get("magazine"), per_category, take_missing)

    frag_by_issue = defaultdict(list)
    for c in cands["fragment"]:
        frag_by_issue[c["issue"]].append(c)
    frag = sorted(frag_by_issue.items(), key=lambda kv: (-len(kv[1]), kv[0]))
    avail["fragmented"] = {"records": len(cands["fragment"]), "issues": len(frag)}

    def take_fragmented(kv):
        iid, cs = kv
        it, new = add_issue(iid, "B", f"{len(cs)} record{'' if len(cs) == 1 else 's'} of type story under fifty words", "fragmented")
        for c in sorted(cs, key=lambda c: c["id"])[:40]:
            add_focus(it, c["id"], "a record of type story under fifty words")
        return "item" if new else "focus"
    n_cat["fragmented"] = spread(frag, lambda kv: mags[kv[0]].get("magazine"), per_category, take_fragmented)

    # ---- block B, the cases that are records
    title_of = lambda c: mags[c["issue"]].get("magazine")
    merged = sorted(cands["merged"], key=lambda c: (-c["n_inside"], -c["n_words"], c["id"]))
    avail["merged"] = len(merged)
    n_cat["merged"] = spread(merged, title_of, per_category, lambda c: add_record(
        c, "merged", f"the contents page places {c['n_inside']} other stor{'y' if c['n_inside'] == 1 else 'ies'} inside this record", {"inside": c.get("inside")}))

    likely = sorted((c for c in cands["likely"] if not c["read"]), key=lambda c: (-c["n_words"], c["id"]))
    avail["misclassified"] = {"story_likely": len(cands["likely"]), "not_yet_read": len(likely)}
    n_cat["misclassified"] = spread(likely, title_of, per_category, lambda c: add_record(
        c, "misclassified", "a long feature that reads as narrative (story_likely), not yet read by a person", {"narrative_per100": c.get("narrative")}))

    ads = sorted(cands["advertisement"], key=lambda c: (-c["n_hits"], -c["n_words"], c["id"]))
    avail["advertisement"] = len(ads)
    n_cat["advertisement"] = spread(ads, title_of, per_category, lambda c: add_record(
        c, "advertisement", f"{c['n_hits']} paragraph(s) pass the assembly rules' selling test", {"sell_paragraphs": c.get("hits")}))

    serial = sorted(cands["serial"], key=lambda c: (-titles.get(title_of(c), 0), c["id"]))
    avail["serial"] = len(serial)
    n_cat["serial"] = spread(serial, title_of, per_category, lambda c: add_record(
        c, "serial", f"part {c['part_n']}" + (f" of {c['part_total']}" if c.get("part_total") else "") + " with no link to the part before or after",
        {"part_n": c.get("part_n"), "part_total": c.get("part_total"), "work_title": c.get("work")}))

    low = sorted(cands["ocr"], key=lambda c: (c["ocr_quality"], c["id"]))
    avail["ocr_records"] = len(low)
    n_cat["ocr"] = spread(low, title_of, per_category, lambda c: add_record(
        c, "ocr", f"share of dictionary words {c['ocr_quality']:.3f}", {"ocr_quality": c.get("ocr_quality")}))

    odd = cands.get("_odd") or []
    report["not_read"] = {"records": len(odd), "first_records": odd[:8], "contents_readings": len(toc_odd), "first_contents_readings": toc_odd[:8]}
    report["categories"] = {"chosen": dict(n_cat), "available": avail, "per_category": per_category,
                            "selling_test": "pipeline/s08_assemble_rules.sells" if _SELL["fn"] else f"not available ({_SELL['error']}): no case of advertisement chosen"}

    # ---- reading order: A as selected; B by kind; C by date
    cat_order = {k: n for n, (k, _) in enumerate(CATEGORIES)}
    def order(it):
        if it["block"] == "A":
            return (0, 0, 0)
        if it["block"] == "B":
            return (1, cat_order.get(it.get("category"), 99), 0 if it["unit"] == "issue" and it.get("category") == "ocr" else 1)
        return (2, 0, 0)
    items = [it for _, it in sorted(enumerate(items), key=lambda p: (order(p[1]), p[0]))]
    for n, it in enumerate(items, 1):
        it["n"] = n
    ids = [it["id"] for it in items]
    assert len(ids) == len(set(ids)), "an item is in the queue twice"
    focus = [f["record"] for it in items for f in it["focus"]]
    own = [it["record"] for it in items if it["unit"] == "record"]
    assert len(focus + own) == len(set(focus + own)), "a record is in the queue twice"
    assert len({it["issue"] for it in items if it["unit"] == "issue"}) == sum(1 for it in items if it["unit"] == "issue"), "an issue is queued twice"
    report["checks"].append({"what": "no issue and no record is in the queue twice", "queue": len(ids), "candidate": None, "ok": True})
    for name, f in files.items():
        want = (man.get("files") or {}).get(name) or {}
        report["checks"].append({"what": f"{name}: the lines and bytes read against the manifest", "queue": [f["lines"], f["bytes"]], "candidate": [want.get("lines"), want.get("bytes")],
                                 "ok": not want or (want.get("lines") == f["lines"] and want.get("bytes") == f["bytes"])})
    report["blocks"]["B"] = {"items": sum(1 for it in items if it["block"] == "B"), "by_category": dict(Counter(it.get("category") for it in items if it["block"] == "B")),
                             "issue_items": sum(1 for it in items if it["block"] == "B" and it["unit"] == "issue"),
                             "record_items": sum(1 for it in items if it["block"] == "B" and it["unit"] == "record")}
    counts = {"items": len(items), "issue_items": sum(1 for it in items if it["unit"] == "issue"), "record_items": sum(1 for it in items if it["unit"] == "record"),
              "focus_records": len(focus), "by_block": dict(Counter(it["block"] for it in items)), "issues_touched": len({it["issue"] for it in items}),
              "magazine_issues_in_the_candidate": len(mags), "items_of_the_approved_list": n_rows}
    queue = {"name": "inspection-" + time.strftime("%Y-%m-%d"), "version": VERSION, "written": time.strftime("%Y-%m-%dT%H:%M:%S"),
             "release": man.get("label") or os.path.basename(os.path.normpath(release)), "release_dir": os.path.relpath(os.path.abspath(release), root),
             "release_commit": (man.get("code") or {}).get("commit"), "release_files": {k: (man.get("files") or {}).get(k, {}).get("sha256") for k in ("stories.jsonl", "parallel.jsonl")},
             "purpose": PURPOSE,
             "leads": sorted(set(lead or [])), "blocks": [{"key": k, "title": t} for k, t in BLOCKS], "categories": [{"key": k, "title": t} for k, t in CATEGORIES],
             "rules": dict(RULES, C=RULES["C"].replace("the 1890s and 1900s", "the " + " and ".join(early))), "counts": counts, "report": report, "items": items}
    return queue, sorted({it["issue"] for it in items}), index


def write_sidecars(queue, issues, index, release, out, log=print):
    """issues/<issue>.json for every issue the queue touches: the records without text, with their place in the release."""
    d = os.path.join(out, "issues")
    os.makedirs(d, exist_ok=True)
    handles = {}
    n = 0
    try:
        for iid in issues:
            recs = []
            for t in index.get(iid, []):
                name, off, ln = t[6], t[7], t[8]
                if name not in handles:
                    handles[name] = open(os.path.join(release, name + ".jsonl"), "rb")
                f = handles[name]
                f.seek(off)
                rec = json.loads(f.read(ln))
                recs.append(light(rec, name, off, ln))
            recs.sort(key=lambda r: (r["first"] if r["first"] is not None else 10 ** 6, r["id"] or ""))
            tmp = os.path.join(d, iid + ".json.tmp")
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({"issue": iid, "release": queue["release"], "written": queue["written"], "records": recs}, f, ensure_ascii=False)
            os.replace(tmp, os.path.join(d, iid + ".json"))
            n += 1
    finally:
        for f in handles.values():
            f.close()
    log(f"[queue] {n} issue files written to {os.path.relpath(d)}")
    return n


def report_md(queue):
    q, rep, c = queue, queue["report"], queue["counts"]
    L = [f"# The inspection queue — {q['name']}", "",
         f"Written {q['written']} by scripts/build_inspection_queue.py (version {q['version']}) from the release candidate `{q['release']}`"
         + (f" (code commit {str(q.get('release_commit'))[:10]})" if q.get("release_commit") else "") + ".",
         "", PURPOSE, "",
         "## Counts", "",
         f"- items in the queue: **{c['items']}** ({c['issue_items']} whole issues, {c['record_items']} single records); "
         f"{c['focus_records']} records listed inside the issue items as the ones to look at first; {c['issues_touched']} issues touched in all",
         f"- block A, magazine issues without a story record: **{rep['blocks']['A']['issues']}**, with {rep['blocks']['A']['story_likely_records']} long features marked "
         f"story_likely in {rep['blocks']['A']['issues_with_story_likely']} of them; at the head: {', '.join(rep['blocks']['A']['first']) or '(none of the named issues is in the block)'}",
         f"- block B, selected cases: **{rep['blocks']['B']['items']}** ({rep['blocks']['B']['issue_items']} issues, {rep['blocks']['B']['record_items']} records): "
         + ", ".join(f"{k} {v}" for k, v in sorted(rep['blocks']['B']['by_category'].items(), key=lambda kv: [x for x, _ in CATEGORIES].index(kv[0]) if kv[0] in dict(CATEGORIES) else 99)),
         f"- block C, early magazines without a contents reading: {rep['blocks']['C']['issues_without_contents_reading']} issues "
         f"({', '.join(f'{k} {v}' for k, v in sorted(rep['blocks']['C']['by_decade'].items()))}), {rep['blocks']['C']['already_in_A']} of them in block A already: "
         f"**{rep['blocks']['C']['items']}** items",
         "", "## Checked against the candidate", ""]
    for ch in rep["checks"]:
        L.append(f"- {'ok' if ch['ok'] else '**DIFFERS**'} — {ch['what']}: {ch['queue']}" + (f" against {ch['candidate']}" if ch.get("candidate") is not None else ""))
    nr = rep.get("not_read") or {}
    if nr.get("records") or nr.get("contents_readings"):
        L += ["", "## Left out because a field could not be read", "",
              f"- records: {nr.get('records', 0)}" + ("".join(f"; `{x['id']}` ({x['why']})" for x in nr.get("first_records", []))),
              f"- contents readings not compared: {nr.get('contents_readings', 0)}" + ("".join(f"; `{x['issue']}` ({x['why']})" for x in nr.get("first_contents_readings", [])))]
    L += ["", "## What was available for block B", "", "```", json.dumps(rep["categories"], indent=1, ensure_ascii=False), "```", "", "## The rules", ""]
    L += [f"- **{k}**: {v}" for k, v in q["rules"].items()]
    L += ["", "## The items", "", "| # | block | kind | item | magazine | date | why |", "|---|---|---|---|---|---|---|"]
    for it in q["items"]:
        L.append(f"| {it['n']} | {it['block']} | {it.get('category') or ''} | `{it['id']}` | {it.get('magazine') or ''} | {it.get('cover_date') or 'undated'} | "
                 + "; ".join(it["reasons"]).replace("|", "/") + (f" — {len(it['focus'])} record(s) listed" if it["focus"] else "") + " |")
    return "\n".join(L) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--release", required=True, help="the release folder (data/release/<label>)")
    ap.add_argument("--per-category", type=int, default=8)
    ap.add_argument("--lead", action="append", help="a site account that sees every reader's readings and adjudicates (repeat for several)")
    ap.add_argument("--early", default=",".join(EARLY), help="the decades of block C, comma-separated (default 1890s,1900s)")
    ap.add_argument("--out", help="default data/review/inspection")
    ap.add_argument("--plan", action="store_true", help="print the counts; write nothing")
    ap.add_argument("--force", action="store_true", help="write over a queue that has readings (the readings are kept; their items may have moved)")
    a = ap.parse_args()
    release = a.release if os.path.isabs(a.release) else os.path.join(ROOT, a.release)
    if not os.path.exists(os.path.join(release, "issues.csv")):
        sys.exit(f"STOP: {release} holds no issues.csv")
    out = a.out or out_dir()
    queue, issues, index = build(release, ROOT, a.per_category, lead=a.lead, early=tuple(x.strip() for x in a.early.split(",") if x.strip()) or EARLY)
    text = report_md(queue)
    bad = [c for c in queue["report"]["checks"] if not c["ok"]]
    print(text.split("## The rules")[0])
    if bad:
        print("STOP: a count differs from the candidate; nothing written" if not a.plan else "a count differs from the candidate")
        sys.exit(1)
    if a.plan:
        print("plan only: nothing written")
        return
    log = os.path.join(out, "readings.jsonl")
    old = read_json(os.path.join(out, "queue.json"))
    if old and os.path.exists(log) and os.path.getsize(log) and not a.force and [i["id"] for i in old.get("items", [])] != [i["id"] for i in queue["items"]]:
        sys.exit("STOP: a queue with readings is there and this one differs from it; nothing written (--force to replace it: the readings are kept under their record identifiers)")
    os.makedirs(out, exist_ok=True)
    if old:
        os.replace(os.path.join(out, "queue.json"), os.path.join(out, "queue." + str(old.get("written", "earlier")).replace(":", "") + ".json"))
    write_sidecars(queue, issues, index, release, out)
    for name, body in (("queue.json", json.dumps(queue, ensure_ascii=False, indent=1)), ("queue-report.md", text)):
        tmp = os.path.join(out, name + ".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(body)
        os.replace(tmp, os.path.join(out, name))
    print(f"QUEUE-WRITTEN {queue['counts']['items']} items -> {os.path.relpath(os.path.join(out, 'queue.json'))}")


if __name__ == "__main__":
    main()
