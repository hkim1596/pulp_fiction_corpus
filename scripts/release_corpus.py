#!/usr/bin/env python3
"""The release export: corpus 1.0 and the candidates before it (design, section 8; 14 December 2026).

One run writes one labelled folder, data/release/<label>/, from what the site shows at that moment — the live records
with people's corrections replayed, as pipeline/r00_export_stories.py exports them issue by issue
(data/export/corpus/<id>.jsonl; scripts/site_refresh.py keeps those files current). A candidate (`1.0rc-<date>`) and
the frozen corpus (`1.0`) are the same export under two labels. Nothing else is written; no record, no type and no
text is changed, and no reuse stage is run (this script reads the export files, it does not make matches).

    stories.jsonl      the story-level corpus of the protocol: story records of fifty words or more, magazine issues
    parallel.jsonl     every other record of the magazine issues (features, departments, letters, poems, advertising,
                       house matter, contents pages, story fragments under fifty words)
    books.jsonl        the records of the items that are books or bound volumes (config/corpus_kinds.json), all types
    issues.csv         one line per item of the approved list: in the corpus or set aside (with its class), its
                       dates, genre, kind, the rules that assembled it, its counts and its marks
    authors.csv        every author_norm with its printed forms and counts; author_variants.csv lists pairs of
                       author_norm one letter apart (candidates for the author table, section 6; nothing is merged)
    tables/            the counts by decade and genre, by decade, by genre and by magazine
    manifest.json      label, time, code commit, every file with its lines, bytes and sha256, the counts, the
                       settings of the marks, the readings behind them, the evidence files
    DATASHEET.md       the same in prose: what the corpus is, what it lacks, with the numbers

Every record keeps the fields of the export and gets these, none of which changes what the record is:

    year, decade          from the cover date (None, "undated")
    author_norm           author_norm() below: the by-line without "Author of …", titles, degrees and punctuation, lower
                          case; None when it names no person (initials, "The Editor"). Mechanical: no judgement.
    authors_norm          the same for each name of a joint by-line ("A and B"): a list, one name for most records
    author_id             author_norm, or the form the reviewed author table (config/author_table.json) maps it to.
                          The table holds only what a person has confirmed: the release *proposes* merges of misread
                          forms (author_merges_proposed.csv: a form seen once or twice, one letter inside a word from a
                          form seen ten times or more) and applies none of them itself. Pseudonyms and house names are
                          resolved in the author table from the reference works (design, section 6), not here.
    issue_ocr_status      the OCR status scripts/ocr_coverage.py gives the issue (complete, recognition_failed,
                          recognition_incomplete, low_text_yield), when measured
    ocr_quality           the share of the record's alphabetic tokens that are dictionary words (main.tex, section 2:
                          "Each story receives an OCR-quality score, the share of its tokens that are dictionary
                          words"; pipeline/s06_metrics.dict_rate over config/words.txt)
    rules_version         the rules that assembled the issue ("2.15"; an issue the continuity guard held keeps its
                          earlier rules), and paratext_postprocess (the rules of the post-process, or None)
    narrative_per100      for a feature of 800 words or more: the narrative reading of its text
    story_likely          True for a feature of 5,000 words or more whose text reads as narrative and that is not a
                          department by flag or title (scripts/kind_review_table.retype_candidate). **A mark, not a
                          type.** Read on two unread samples on 14 December 2026: 89 of 100 (listed issues) and 78 of
                          100 (the rest of the corpus) are stories — under the bar of nine in ten set before the
                          reading, so nothing was retyped. The registered analysis runs on type "story"; the marked
                          records are for a sensitivity analysis, stated before the run.
    contents_inside       the contents-page entries that begin inside this record and have no record of their own
                          (title, type, scan page, the confidence of the placing); None when the issue has no
                          contents reading. merge_suspect is True when one of them is a story: positive evidence that
                          the record holds more than one piece. Its precision is not yet measured by a reading; an
                          issue without a contents page cannot be marked at all.
    reader_type           Sujin Kang's reading of the record on /review/corpus (story, true_story, article, department,
                          unclear), when the live record is still the record that was read

    python3 scripts/release_corpus.py --label 1.0rc-2026-12-14 [--workers 12]
    python3 scripts/release_corpus.py --selftest
"""
import argparse
import csv
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from collections import Counter, defaultdict
from multiprocessing import Pool

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from r01_normalize import author_key  # noqa: E402  (a function of the by-line; no reuse stage is run)
import kind_review_table as K  # noqa: E402

VERSION = "2"
MIN_STORY_WORDS = 50          # r00_export_stories.MIN_STORY_WORDS: the export's line between story and fragment
LONG_FEATURE = K.LONG_FEATURE
OCR_LOW = 0.90                # reported, not applied: the share of story records under this dictionary-word share
_WORDS = None
# figures measured elsewhere and quoted in the datasheet, each with its date and its source
MEASURED = [
    ("contents check, level 1 (150 development issues)", "2,025 of 2,072 listed pieces assembled right (97.7%)",
     "25 October 2026, Sujin Kang; the held-out sample V1 is drawn after the freeze"),
    ("paratext taken out of a piece, after rules 2.15", "2 of 300 sampled records are story prose (0.7%)",
     "14 November 2026, pilot_export/p52_takeover/paratext-audit-after-2.15-2026-11-14/"),
    ("reading accuracy on the hand-transcribed control set (V2, 70 pages)", "not yet measured",
     "the transcription has not begun"),
]
EVIDENCE = ["config/corpus_set_aside.json", "config/corpus_kinds.json", "config/corpus_approval.json", "config/words.txt",
            "data/corpus/p52-2026-10-16/duplicates_plan.json", "data/reuse/corpus_dryrun/story_text_diagnosis.json",
            "data/corpus/p52-2026-10-16/box_recurrence.json", "data/corpus/p52-2026-10-16/kind_review.json",
            "data/review/feature_reading.jsonl", "data/review/assembly_flags.jsonl", "data/review/nonmagazine_review.jsonl",
            "config/presented_as_true.json", "config/cover_dates_read.json", "config/author_table.json", "docs/release-terms.md",
            "data/corpus/p52-2026-10-16/issue_duplicates/plan.json"]

# 23 December 2026: what a reader of the files needs to know of their fields (the datasheet prints it)
FIELDS = [
    ("stories.jsonl, parallel.jsonl, books.jsonl — one record a line", [
        ("story_id, issue", "the record's id, <issue>_a<number>, and the id of its issue (issues.csv)"),
        ("magazine, cover_date, genre, format", "of the issue, from the approved list; cover_date_source is set when the date was read from the issue itself"),
        ("year, decade", "from cover_date; empty for an undated issue"),
        ("type", "story · poem · feature · letters · house · ad · toc · other, typed by the assembly and correctable by people; stories.jsonl holds the records of type story of the magazine issues"),
        ("title, author", "as printed, with people's corrections; title_as_printed and author_as_printed keep the page's own forms when the contents page gave the title or author (title_source, author_source)"),
        ("author_norm, authors_norm, author_id", "the by-line normalised mechanically; the names of a joint by-line; the name after the merges a person confirmed (a name, not yet a writer)"),
        ("text, n_words, text_sha1", "the reading text of the record, its word count and checksum"),
        ("pages, fragments", "the scans the record spans and its regions on them (page:region), in reading order"),
        ("date, date_source", "the story's date; 'issue' means the issue's cover date"),
        ("teaser, subtitle, author_credit, illustrator, synopsis, chapters", "matter printed with a story and kept apart from its text"),
        ("department, serial", "the standing department a record belongs to; a serial instalment's part and its neighbours"),
        ("ad_class, advertiser, announces, contains_excerpt, excerpt_of", "advertisements and house announcements only"),
        ("status, modified_by, flags, needs_look", "auto · modified · verified; who corrected it; the assembly's notes; an open flag of the automation (not a judgment that the record is wrong)"),
        ("rules_version, paratext_postprocess", "the rules that assembled the issue as it stands; set when the paratext post-process of rules 2.15 changed an issue held at earlier rules"),
        ("ocr_quality, issue_ocr_status", "the share of the record's alphabetic tokens that are dictionary words; the issue's OCR status (complete, recognition_incomplete, low_text_yield)"),
        ("story_likely, narrative_per100, reader_type", "a long feature that reads as narrative (a mark, not a retyping); the measure behind it; what a reader judged it to be, where one read it"),
        ("merge_suspect, contents_inside", "the contents page lists a story that begins inside this record and no record accounts for it"),
        ("presented_as_true", "the issue belongs to a title that presents its stories as true")]),
    ("issues.csv — one row for every item of the approved list", [
        ("id, ia_identifier, magazine, genre, format", "the item, with its identifier at the Internet Archive"),
        ("cover_date, cover_date_source, cover_date_archive, year, decade", "the date; when it was read from the issue, how, and what the archive's record said"),
        ("status, set_aside_class, kind", "in the corpus or set aside, with the class of the reason; magazine, book or volume"),
        ("presented_as_true", "yes for the issues of titles that present their stories as true"),
        ("rules_version, paratext_postprocess, contents_reading, corrected_by_people", "how the issue was assembled; whether a contents page was read; whether people corrected it"),
        ("pages, empty_pages, ocr_status, pages_lost_at_source", "scans, scans without OCR output, the OCR status, pages lost because the archive's master is damaged"),
        ("records, words, story_records, story_words, story_share", "counts over the issue's records"),
        ("story_likely_records, story_likely_words, merge_suspect_records, read_records, needs_look, verified", "the marks and the reading, counted")]),
    ("authors.csv, author_variants.csv, author_merges.csv, author_merges_proposed.csv", [
        ("authors.csv", "every author_id among the stories with its records and printed forms"),
        ("author_variants.csv, author_merges_proposed.csv", "pairs of names one letter apart; merges the release proposes and does not apply"),
        ("author_merges.csv", "the merges applied, from config/author_table.json")]),
    ("tables/", [("by_decade.csv, by_genre.csv, by_decade_genre.csv, by_magazine.csv", "issues, story records and words, the marks and the reading quality, over the magazine issues")]),
]


def overlay(m, date_read, as_true):
    """The issue's entry with two corrections that are kept apart from the approved list (whose text is not changed):
    a cover date read from the issue (config/cover_dates_read.json) and the mark of the titles that present their
    stories as true (config/presented_as_true.json)."""
    d = date_read.get(m["id"])
    if not d and m["id"] not in as_true:
        return m
    m = dict(m)
    if d:
        m["cover_date_archive"], m["cover_date"], m["cover_date_source"] = m.get("cover_date"), d["cover_date"], d.get("source") or "read from the issue"
    if m["id"] in as_true:
        m["presented_as_true"] = True
    return m


def wordlist(root=ROOT):
    global _WORDS
    if _WORDS is None:
        with open(os.path.join(root, "config", "words.txt"), errors="ignore") as f:
            _WORDS = {w.strip().lower() for w in f if w.strip()}
    return _WORDS


def ocr_quality(text, wl):
    """pipeline/s06_metrics.dict_rate: the share of alphabetic tokens found in the word list; None without tokens."""
    toks = re.findall(r"[A-Za-z]+", (text or "").lower())
    if not toks:
        return None
    return round(sum(1 for t in toks if t in wl) / len(toks), 4)


DEGREES = [("u", "s", "m", "c"), ("u", "s", "a"), ("u", "s", "n"), ("m", "d"), ("ph", "d"), ("d", "sc"), ("ll", "d"), ("d", "d"), ("a", "m"), ("m", "a"), ("b", "a"),
           ("b", "sc"), ("m", "sc"), ("r", "n"), ("phd",), ("md",)]
_CUT_RE = re.compile(r"\b(author of|illustrated by|illustrations by|drawings by|decorations by)\b", re.I)


def author_norm(name):
    """The by-line as a comparison key: what follows "Author of" or "Illustrated by" is cut, then author_key (lower
    case, letters only, titles dropped; None for initials, "The Editor" and names of one word)."""
    if not name:
        return None
    m = _CUT_RE.search(name)
    if m:
        name = name[:m.start()]
    name = re.sub(r"^\s*by\s+", "", name, flags=re.I)
    k = author_key(name)
    if not k:
        return None
    parts = k.split()
    cut = True
    while cut:                                    # "david h keller m d" -> "david h keller"; "s p meek u s a" -> "s p meek"
        cut = False
        for d in DEGREES:
            if len(parts) > len(d) + 1 and tuple(parts[-len(d):]) == d:
                parts, cut = parts[:-len(d)], True
                break
    if len(parts) < 2 or sum(len(x) for x in parts) < 5:
        return None
    return " ".join(parts)


def authors_norm(name):
    """Each name of a by-line: "J. U. Giesy and Junius B. Smith" -> two names. A by-line is split at "and" or "&" only
    when every part is a name by author_norm; otherwise it is one name (or none)."""
    if not name:
        return []
    m = _CUT_RE.search(name)
    head = name[:m.start()] if m else name
    parts = [author_norm(x) for x in re.split(r"\s+(?:and|&)\s+", head, flags=re.I)]
    if len(parts) > 1 and all(parts):
        return parts
    k = author_norm(name)
    return [k] if k else []


def author_table(root):
    """config/author_table.json: {"merges": {form: canonical}, "rejected": [[form, canonical], …]} — what a person has
    confirmed or refused. -> (merges with chains resolved, the refused pairs)"""
    d = read_json(os.path.join(root, "config", "author_table.json")) or {}
    m = {a: b for a, b in (d.get("merges") or {}).items() if a and b and a != b}
    out = {}
    for a in m:
        b, seen = m[a], {a}
        while b in m and b not in seen:
            seen.add(b)
            b = m[b]
        out[a] = b
    return out, {tuple(x) for x in d.get("rejected") or []}


def mergeable(a, b):
    """Two author_norm one letter apart that are one name misread: the letter differs inside a word of four letters or
    more (never in an initial: "john a thompson" and "john h thompson" are two by-lines), or only a space differs."""
    x, y = a.split(), b.split()
    if len(x) != len(y):
        return a.replace(" ", "") == b.replace(" ", "")
    diff = [(u, v) for u, v in zip(x, y) if u != v]
    return len(diff) == 1 and min(len(diff[0][0]), len(diff[0][1])) >= 4 and one_edit(*diff[0])


def one_edit(u, v):
    """One letter changed, added or dropped — not two ("casey" and "carse" share a deletion and are two edits apart)."""
    if len(u) == len(v):
        return sum(c != d for c, d in zip(u, v)) == 1
    if abs(len(u) - len(v)) != 1:
        return False
    s, l = (u, v) if len(u) < len(v) else (v, u)
    return any(l[:i] + l[i + 1:] == s for i in range(len(l)))


def merges(counts, frequent=10, rare=2):
    """rare form -> frequent form: the misreadings of a by-line the release proposes for the author table (design,
    section 6: "normalisation and OCR-variant merging first"); none is applied before a person confirms it. A form seen
    once or twice, one letter from a form seen ten times or
    more, the letter inside a word; a form with two such neighbours goes to the more frequent, and to none on a tie."""
    cand = defaultdict(list)
    for a, na, b, nb in variants(counts):
        if na >= frequent and nb <= rare and mergeable(a, b):
            cand[b].append((na, a))
    out = {}
    for b, c in cand.items():
        c.sort(reverse=True)
        if len(c) == 1 or c[0][0] > c[1][0]:
            out[b] = c[0][1]
    return {b: a for b, a in out.items() if a not in out}


_AUTHOR_RE = re.compile(r'"author": (null|"(?:[^"\\]|\\.)*")')


def count_authors(args):
    """The raw author_norm of every record of a chunk of issues, counted (the first pass: the merges need the counts)."""
    chunk, root = args
    c = Counter()
    for meta, _kind in chunk:
        try:
            with open(os.path.join(root, "data", "export", "corpus", f"{meta['id']}.jsonl"), encoding="utf-8") as f:
                for l in f:
                    m = _AUTHOR_RE.search(l)
                    if m and m.group(1) != "null":
                        k = author_norm(json.loads(m.group(1)))
                        if k:
                            c[k] += 1
        except OSError:
            pass
    return c


def year_of(cover_date):
    m = re.match(r"(\d{4})", cover_date or "")
    return int(m.group(1)) if m else None


def decade_of(year):
    return f"{year // 10 * 10}s" if year else "undated"


def rules_version(backend):
    m = re.search(r"rules_v([0-9.]+[0-9])", backend or "")
    return m.group(1) if m else ("book" if "book" in (backend or "") else None)


def _toks(t):
    return set(re.findall(r"[a-z0-9]+", (t or "").lower())) - {"the", "a", "an", "of", "and", "short", "novelet", "novel"}


def same_title(a, b):
    """Two printed titles name one piece: one's words within the other's, or half of the words shared."""
    x, y = _toks(a), _toks(b)
    if not x or not y:
        return False
    return x <= y or y <= x or len(x & y) / len(x | y) >= 0.5


def contents_inside(rec, others, toc):
    """The contents entries that begin inside this record and that no other record accounts for. An entry is this
    record's own when it is placed on the record's first page or carries its title; it is accounted for when another
    record begins within a page of its place under its title."""
    pages = rec.get("pages") or []
    if len(pages) < 2:
        return []
    first, inside = pages[0], set(pages[1:])
    out = []
    for e in toc:
        sc = e.get("scan")
        if not isinstance(sc, int) or sc not in inside or sc == first or same_title(e.get("title"), rec.get("title")):
            continue
        if any(o.get("pages") and abs(o["pages"][0] - sc) <= 1 and same_title(e.get("title"), o.get("title")) for o in others):
            continue
        out.append({"title": (e.get("title") or "")[:90], "type": e.get("type"), "scan": sc, "confidence": e.get("confidence")})
    return out


def augment(recs, meta, live, toc, readings, read_words, line, wl, table=None, ocr_status=None):
    """The export records of one issue with the release fields added (in place); returns them."""
    year = year_of(meta.get("cover_date"))
    rv = rules_version(live.get("backend"))
    pp = (live.get("paratext_postprocess") or {}).get("rules")
    long = [r for r in recs if (r.get("n_words") or 0) >= MIN_STORY_WORDS]
    for r in recs:
        text = r.get("text") or ""
        n = r.get("n_words") or 0
        r["year"], r["decade"] = year, decade_of(year)
        k = author_norm(r.get("author"))
        r["author_norm"] = k
        r["authors_norm"] = authors_norm(r.get("author"))
        r["author_id"] = (table or {}).get(k, k)
        r["issue_ocr_status"] = ocr_status
        r["ocr_quality"] = ocr_quality(text, wl)
        r["rules_version"], r["paratext_postprocess"] = rv, pp
        r["presented_as_true"] = bool(meta.get("presented_as_true"))
        if meta.get("cover_date_source"):
            r["cover_date"], r["cover_date_source"] = meta.get("cover_date"), meta["cover_date_source"]
            if (r.get("date_source") or "issue") == "issue":
                r["date"] = meta.get("cover_date")
        r["narrative_per100"] = None
        r["story_likely"] = False
        if r.get("type") == "feature" and n >= LONG_FEATURE:
            r["narrative_per100"] = K.narrative_per100(text)
            r["story_likely"] = bool(K.retype_candidate({"words": n, "narrative": r["narrative_per100"], "department": bool(r.get("department")),
                                                         "title": r.get("title")}, line))
        if toc is None:
            r["contents_inside"], r["merge_suspect"] = None, None
        else:
            inside = contents_inside(r, [o for o in long if o is not r], toc) if n >= LONG_FEATURE and r.get("type") in ("story", "feature") else []
            r["contents_inside"] = inside
            r["merge_suspect"] = any(e["type"] in ("story", "serial_part") for e in inside)
        rd = readings.get(r.get("story_id"))
        w = read_words.get(r.get("story_id"))
        r["reader_type"] = rd if rd and r.get("type") == "feature" and (not w or abs(n - w) <= 0.1 * w) else None
    return recs


def read_json(p):
    try:
        return json.load(open(p, encoding="utf-8"))
    except (OSError, ValueError):
        return None


def mtime(p):
    try:
        return os.path.getmtime(p)
    except OSError:
        return 0.0


def work(args):
    """One contiguous chunk of issues: its part files are written in order, its light rows returned."""
    k, chunk, root, tmp, line, readings, read_words, merge, gaps = args
    wl = wordlist(root)
    parts = {name: open(os.path.join(tmp, f"{name}.{k:04d}"), "w", encoding="utf-8") for name in ("stories", "parallel", "books")}
    issues, light = [], []
    for meta, kind in chunk:
        iid = meta["id"]
        row = {"id": iid, "kind": kind, "state": "ok"}
        live_p = os.path.join(root, "data", "articles", iid, "articles.json")
        exp_p = os.path.join(root, "data", "export", "corpus", f"{iid}.jsonl")
        if not os.path.exists(live_p):
            row["state"] = "no records"
            issues.append(row)
            continue
        if not os.path.exists(exp_p) or mtime(exp_p) < max(mtime(live_p), mtime(os.path.join(root, "data", "annotations", f"{iid}.jsonl"))):
            row["state"] = "stale export"
            issues.append(row)
            continue
        live = read_json(live_p) or {}
        live_head = {"backend": live.get("backend"), "paratext_postprocess": live.get("paratext_postprocess")}
        del live
        an = read_json(os.path.join(root, "data", "assembly_v2", "rules", iid, "analysis.json")) or {}
        toc = an.get("toc") if an.get("toc") and an.get("toc_kind") != "chapters" else None
        with open(exp_p, encoding="utf-8") as f:
            recs = [json.loads(l) for l in f if l.strip()]
        augment(recs, meta, live_head, toc, readings, read_words, line, wl, merge, (gaps.get(iid) or {}).get("status"))
        row.update(rules_version=recs[0]["rules_version"] if recs else rules_version(live_head["backend"]),
                   paratext_postprocess=(live_head["paratext_postprocess"] or {}).get("rules"),
                   contents=toc is not None, corrected=os.path.exists(os.path.join(root, "data", "annotations", f"{iid}.jsonl")))
        for r in recs:
            r["kind"] = kind
            dest = "books" if kind != "magazine" else "stories" if r.get("corpus") == "story-level" else "parallel"
            parts[dest].write(json.dumps(r, ensure_ascii=False) + "\n")
            light.append((iid, dest, r.get("type"), r.get("n_words") or 0, r["ocr_quality"], r["story_likely"], bool(r["merge_suspect"]),
                          r.get("author"), r["author_id"], r["reader_type"], bool(r.get("needs_look")), r.get("status") == "verified", len(r["authors_norm"])))
        issues.append(row)
    for f in parts.values():
        f.close()
    return k, issues, light


def join_parts(tmp, name, n, dst):
    """The part files in order into one file; -> (lines, bytes, sha256)."""
    h, lines, size = hashlib.sha256(), 0, 0
    with open(dst, "wb") as out:
        for k in range(n):
            p = os.path.join(tmp, f"{name}.{k:04d}")
            with open(p, "rb") as f:
                for block in iter(lambda: f.read(1 << 20), b""):
                    out.write(block)
                    h.update(block)
                    lines += block.count(b"\n")
                    size += len(block)
            os.remove(p)
    return lines, size, h.hexdigest()


def sha256_of(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def git_state(root):
    def run(*a):
        try:
            return subprocess.run(["git", "--no-optional-locks", "-C", root] + list(a), capture_output=True, text=True, timeout=30).stdout.strip()
        except Exception:
            return ""
    return {"commit": run("rev-parse", "HEAD") or None, "uncommitted": [l for l in run("status", "--porcelain", "--untracked-files=no").splitlines() if l][:20]}


def reading_figures(root, live_reader):
    """What the readings of long features say (design, section 3.6): sample A and the two validation samples."""
    T = read_json(os.path.join(root, "data", "corpus", "p52-2026-10-16", "kind_review.json")) or {}
    last = {}
    try:
        for l in open(os.path.join(root, "data", "review", "feature_reading.jsonl"), encoding="utf-8"):
            if l.strip():
                r = json.loads(l)
                last[(r.get("id"), r.get("record"))] = r.get("reading")
    except OSError:
        pass
    out = {"readings": len(last), "attached_to_live_records": live_reader, "samples": {}}
    sets = {"A (development; listed issues)": [(r["id"], f) for t in T.get("titles", []) for r in t.get("rows", []) for f in r.get("features", [])
                                               if f.get("sample") == "A"]}
    for key, name in (("listed", "validation, listed issues"), ("elsewhere", "validation, the rest of the corpus")):
        sets[name] = [(it["id"], it["feature"]) for it in (T.get("validation") or {}).get(key, []) if isinstance(it, dict)]
    for name, items in sets.items():
        c, w = Counter(), Counter()
        for iid, f in items:
            rd = last.get((iid, f.get("aid")))
            if rd:
                c[rd] += 1
                w[rd] += f.get("words") or 0
        n = sum(c.values())
        out["samples"][name] = {"drawn": len(items), "read": n, "by_reading": dict(c), "words_by_reading": dict(w),
                                "story_share": round(c["story"] / n, 3) if n else None,
                                "story_share_of_words": round(w["story"] / sum(w.values()), 3) if sum(w.values()) else None}
    return out


def load_readings(root):
    """story_id -> Sujin Kang's latest reading, and story_id -> the words the record had when it was drawn."""
    last, words = {}, {}
    try:
        for l in open(os.path.join(root, "data", "review", "feature_reading.jsonl"), encoding="utf-8"):
            if l.strip():
                r = json.loads(l)
                if r.get("record") and r.get("reading"):
                    last[r["record"]] = r["reading"]
    except OSError:
        pass
    T = read_json(os.path.join(root, "data", "corpus", "p52-2026-10-16", "kind_review.json")) or {}
    for t in T.get("titles", []):
        for r in t.get("rows", []):
            for f in r.get("features", []):
                if f.get("aid"):
                    words[f["aid"]] = f.get("words")
    for key in ("listed", "elsewhere"):
        for it in (T.get("validation") or {}).get(key, []):
            if isinstance(it, dict):
                words[it["feature"]["aid"]] = it["feature"].get("words")
    return last, words, T.get("narrative_threshold")


def variants(counts, least=1):
    """Pairs of author_norm one letter apart (a deletion, an insertion or a substitution): candidates, nothing merged."""
    by = defaultdict(set)
    for k in counts:
        by[k].add(k)
        for i in range(len(k)):
            by[k[:i] + k[i + 1:]].add(k)
    pairs = set()
    for ks in by.values():
        if 1 < len(ks) <= 12:
            ks = sorted(ks)
            for i, a in enumerate(ks):
                for b in ks[i + 1:]:
                    if abs(len(a) - len(b)) <= 1 and (a.split()[-1][:1] == b.split()[-1][:1] or a.replace(" ", "") == b.replace(" ", "")):
                        pairs.add((a, b))
    return sorted(((a, counts[a], b, counts[b]) if counts[a] >= counts[b] else (b, counts[b], a, counts[a]) for a, b in pairs),
                  key=lambda x: (-x[1], x[0], x[2]))


def table(light, key_of, names):
    """Counts of the magazine records by a key of the issue."""
    T = defaultdict(lambda: Counter())
    ocr = defaultdict(list)
    seen = defaultdict(set)
    for iid, dest, typ, n, q, likely, merge, _a, _an, _rd, _nl, _v, _na in light:
        if dest == "books":
            continue
        k = key_of(iid)
        c = T[k]
        seen[k].add(iid)
        if dest == "stories":
            c["story_records"] += 1
            c["story_words"] += n
            if q is not None:
                ocr[k].append(q)
                c["stories_ocr_under_%d" % round(OCR_LOW * 100)] += q < OCR_LOW
            if merge:
                c["merge_suspect_story_records"] += 1
                c["merge_suspect_story_words"] += n
        else:
            c["parallel_words"] += n
            if typ == "feature":
                c["feature_words"] += n
            if likely:
                c["story_likely_records"] += 1
                c["story_likely_words"] += n
            if merge:
                c["merge_suspect_feature_records"] += 1
    rows = []
    for k in sorted(T, key=lambda x: tuple(str(v) for v in (x if isinstance(x, tuple) else (x,)))):
        c = T[k]
        v = sorted(ocr[k])
        row = dict(zip(names, k if isinstance(k, tuple) else (k,)))
        row.update(issues=len(seen[k]), story_records=c["story_records"], story_words=c["story_words"], parallel_words=c["parallel_words"],
                   feature_words=c["feature_words"], story_likely_records=c["story_likely_records"], story_likely_words=c["story_likely_words"],
                   story_likely_share=round(c["story_likely_words"] / (c["story_words"] + c["story_likely_words"]), 4) if c["story_words"] + c["story_likely_words"] else None,
                   merge_suspect_story_records=c["merge_suspect_story_records"], merge_suspect_story_words=c["merge_suspect_story_words"],
                   merge_suspect_feature_records=c["merge_suspect_feature_records"],
                   ocr_quality_median=v[len(v) // 2] if v else None, ocr_quality_p10=v[len(v) // 10] if v else None,
                   stories_ocr_under_90=c["stories_ocr_under_%d" % round(OCR_LOW * 100)])
        rows.append(row)
    return rows


def write_csv(path, rows, cols=None):
    cols = cols or (list(rows[0].keys()) if rows else [])
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow(r)


def build(root, label, out_root=None, workers=4, line=None, allow_stale=False, log=print):
    """Write data/release/<label>/. -> (the manifest, the folder), or (None, reason) when nothing may be written."""
    out_root = out_root or os.path.join(root, "data", "release")
    out = os.path.join(out_root, label)
    if os.path.exists(os.path.join(out, "manifest.json")):
        return None, f"{out} holds a release already; a release is never written over (choose another label)"
    if os.path.exists(os.path.join(root, "data", "corpus", "CONTINUITY_UPGRADE")):
        return None, "CONTINUITY_UPGRADE is set: an upgrade of the assembly is under way"
    if not os.path.exists(os.path.join(root, "config", "corpus_issues.json")):
        return None, "config/corpus_issues.json is not here: the corpus list and its data are on the server"
    sel = json.load(open(os.path.join(root, "config", "corpus_issues.json"), encoding="utf-8"))["issues"]
    date_read = (read_json(os.path.join(root, "config", "cover_dates_read.json")) or {}).get("issues") or {}
    as_true = set((read_json(os.path.join(root, "config", "presented_as_true.json")) or {}).get("issues") or [])
    sel = [overlay(m, date_read, as_true) for m in sel]
    aside_doc = read_json(os.path.join(root, "config", "corpus_set_aside.json")) or {}
    aside = {e["id"]: e for e in aside_doc.get("issues", []) if e.get("id")}
    kinds = {i: (e.get("kind") if isinstance(e, dict) else e) for i, e in ((read_json(os.path.join(root, "config", "corpus_kinds.json")) or {}).get("kinds") or {}).items()}
    readings, read_words, table_line = load_readings(root)
    line = line if line is not None else (table_line if table_line is not None else K.NARRATIVE)
    active = sorted((m for m in sel if m["id"] not in aside), key=lambda m: m["id"])
    meta = {m["id"]: m for m in sel}
    workers = max(1, min(workers, len(active) or 1))
    size = -(-len(active) // workers) if active else 1
    chunks = [active[i:i + size] for i in range(0, len(active), size)]
    os.makedirs(out_root, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix=".parts-", dir=out_root)
    gaps_doc = read_json(os.path.join(root, "data", "corpus", "p52-2026-10-16", "ocr_coverage.json")) or {}
    gaps = gaps_doc.get("items") or {}
    lost = {i: len(d.get("lost") or []) for i, d in ((read_json(os.path.join(root, "config", "damaged_masters.json")) or {}).get("masters") or {}).items()}
    kchunks = [[(m, kinds.get(m["id"], "magazine")) for m in ch] for ch in chunks]
    t0 = time.time()
    pool = Pool(workers) if workers > 1 else None
    try:
        raw = Counter()
        for c in (pool.imap_unordered(count_authors, [(ch, root) for ch in kchunks]) if pool else map(count_authors, [(ch, root) for ch in kchunks])):
            raw.update(c)
        amerge, refused = author_table(root)
        proposed = {b: a for b, a in merges(raw).items() if b not in amerge and (b, a) not in refused}
        jobs = [(k, ch, root, tmp, line, readings, read_words, amerge, gaps) for k, ch in enumerate(kchunks)]
        res = sorted(pool.imap_unordered(work, jobs), key=lambda x: x[0]) if pool else [work(j) for j in jobs]
    finally:
        if pool:
            pool.close()
            pool.join()
    rows = [r for _, iss, _ in res for r in iss]
    light = [x for _, _, li in res for x in li]
    stale = [r["id"] for r in rows if r["state"] == "stale export"]
    if stale and not allow_stale:
        shutil.rmtree(tmp, ignore_errors=True)
        return None, f"{len(stale)} issues have an export older than their live records (the site refresh brings them up to date): " + ", ".join(stale[:8])
    os.makedirs(os.path.join(out, "tables"), exist_ok=True)
    files = {}
    for name in ("stories", "parallel", "books"):
        n, b, h = join_parts(tmp, name, len(chunks), os.path.join(out, f"{name}.jsonl"))
        files[f"{name}.jsonl"] = {"lines": n, "bytes": b, "sha256": h}
    shutil.rmtree(tmp, ignore_errors=True)
    log(f"[release] {len(light):,} records of {len(rows):,} items read in {time.time() - t0:.0f}s")

    # the items: one line each, set aside or not
    per = defaultdict(Counter)
    for iid, dest, typ, n, q, likely, merge, _a, _an, rd, nl, ver, _na in light:
        c = per[iid]
        c["records"] += 1
        c["words"] += n
        c["needs_look"] += nl
        c["verified"] += ver
        if dest == "stories" or (dest == "books" and typ == "story" and n >= MIN_STORY_WORDS):
            c["story_records"] += 1
            c["story_words"] += n
        c["story_likely_records"] += likely
        c["story_likely_words"] += n if likely else 0
        c["merge_suspect_records"] += merge
        c["read_records"] += bool(rd)
    state = {r["id"]: r for r in rows}
    issue_rows = []
    for m in sorted(sel, key=lambda m: m["id"]):
        iid = m["id"]
        y = year_of(m.get("cover_date"))
        row = {"id": iid, "ia_identifier": m.get("ia_identifier"), "magazine": m.get("magazine"), "cover_date": m.get("cover_date"), "year": y,
               "decade": decade_of(y), "genre": m.get("genre"), "format": m.get("format"), "cover_date_source": m.get("cover_date_source"),
               "cover_date_archive": m.get("cover_date_archive") if m.get("cover_date_source") else None, "presented_as_true": "yes" if m.get("presented_as_true") else None}
        if iid in aside:
            row.update(status="set aside", set_aside_class=aside[iid].get("class"), kind=aside[iid].get("kind") or "")
        else:
            s, c = state.get(iid, {}), per[iid]
            row.update(status="in the corpus" if s.get("state") == "ok" else f"in the corpus, {s.get('state')}", kind=s.get("kind"),
                       rules_version=s.get("rules_version"), paratext_postprocess=s.get("paratext_postprocess"), contents_reading=s.get("contents"),
                       corrected_by_people=s.get("corrected"), pages=(gaps.get(iid) or {}).get("pages"), empty_pages=(gaps.get(iid) or {}).get("empty"),
                       ocr_status=(gaps.get(iid) or {}).get("status"), pages_lost_at_source=lost.get(iid), records=c["records"], words=c["words"], story_records=c["story_records"],
                       story_words=c["story_words"], story_share=round(c["story_words"] / c["words"], 3) if c["words"] else None,
                       story_likely_records=c["story_likely_records"], story_likely_words=c["story_likely_words"],
                       merge_suspect_records=c["merge_suspect_records"], read_records=c["read_records"], needs_look=c["needs_look"], verified=c["verified"])
        issue_rows.append(row)
    cols = ["id", "ia_identifier", "magazine", "cover_date", "cover_date_source", "cover_date_archive", "year", "decade", "genre", "format", "status", "set_aside_class", "kind",
            "presented_as_true", "rules_version",
            "paratext_postprocess", "contents_reading", "corrected_by_people", "pages", "empty_pages", "ocr_status", "pages_lost_at_source", "records", "words", "story_records", "story_words", "story_share",
            "story_likely_records", "story_likely_words", "merge_suspect_records", "read_records", "needs_look", "verified"]
    write_csv(os.path.join(out, "issues.csv"), issue_rows, cols)

    # the tables: magazine issues only
    dec = {iid: decade_of(year_of(m.get("cover_date"))) for iid, m in meta.items()}
    gen = {iid: (m.get("genre") or "unknown") for iid, m in meta.items()}
    mag = {iid: (m.get("magazine") or "") for iid, m in meta.items()}
    tabs = {"by_decade_genre": table(light, lambda i: (dec[i], gen[i]), ("decade", "genre")), "by_decade": table(light, lambda i: dec[i], ("decade",)),
            "by_genre": table(light, lambda i: gen[i], ("genre",)), "by_magazine": table(light, lambda i: mag[i], ("magazine",))}
    in_mag = [r for r in issue_rows if r["status"].startswith("in the corpus") and r["kind"] == "magazine"]
    extra = defaultdict(Counter)
    for r in in_mag:
        for key in (("by_decade", r["decade"]), ("by_genre", r["genre"] or "unknown"), ("by_magazine", r["magazine"] or ""), ("by_decade_genre", (r["decade"], r["genre"] or "unknown"))):
            extra[key]["issues_earlier_rules"] += r.get("rules_version") not in (None, "2.15")
            extra[key]["issues_without_contents_reading"] += not r.get("contents_reading")
    for name, trows in tabs.items():
        for row in trows:
            key = (row["decade"], row["genre"]) if name == "by_decade_genre" else row[name[3:]]
            row["issues_earlier_rules"] = extra[(name, key)]["issues_earlier_rules"]
            row["issues_without_contents_reading"] = extra[(name, key)]["issues_without_contents_reading"]
        write_csv(os.path.join(out, "tables", f"{name}.csv"), trows)

    # the authors
    forms, acount, scount = defaultdict(Counter), Counter(), Counter()
    for iid, dest, typ, n, q, likely, merge, a, an, _rd, _nl, _v, _na in light:
        if an:
            forms[an][a] += 1
            acount[an] += 1
            scount[an] += dest == "stories"
    write_csv(os.path.join(out, "authors.csv"), [{"author_id": k, "records": acount[k], "story_records": scount[k], "printed_forms": len(forms[k]),
                                                 "most_frequent_form": forms[k].most_common(1)[0][0]} for k in sorted(acount, key=lambda k: (-acount[k], k))])
    var = variants(acount)
    for fname, mm in (("author_merges.csv", amerge), ("author_merges_proposed.csv", proposed)):
        write_csv(os.path.join(out, fname), [{"form": b, "records": raw[b], "canonical_form": a, "its_records": raw[a]} for b, a in sorted(mm.items(), key=lambda x: (-raw[x[1]], x[1], x[0]))],
                  ["form", "records", "canonical_form", "its_records"])
    write_csv(os.path.join(out, "author_variants.csv"), [{"author_norm": a, "records": na, "one_letter_apart": b, "its_records": nb} for a, na, b, nb in var],
              ["author_norm", "records", "one_letter_apart", "its_records"])

    # the manifest
    mags = [x for x in light if x[1] != "books"]
    st = [x for x in mags if x[1] == "stories"]
    q = sorted(x[4] for x in st if x[4] is not None)
    known = sum(1 for x in st if x[8])
    words_by_type = Counter()
    for x in mags:
        if x[1] != "stories":
            words_by_type[x[2]] += x[3]
    counts = {
        "approved_list": len(sel), "set_aside": len(aside), "set_aside_by_class": dict(Counter(e.get("class") for e in aside.values()).most_common()),
        "in_the_corpus": len(active), "magazine_issues": sum(1 for m in active if kinds.get(m["id"], "magazine") == "magazine"),
        "books_and_volumes": dict(Counter(kinds[m["id"]] for m in active if kinds.get(m["id"], "magazine") != "magazine")),
        "items_without_records": [r["id"] for r in rows if r["state"] == "no records"], "items_with_stale_export": stale,
        "magazine_issues_by_rules": dict(Counter(str(r.get("rules_version")) for r in in_mag if r["status"] == "in the corpus").most_common()),
        "magazine_issues_postprocessed": sum(1 for r in in_mag if r.get("paratext_postprocess")),
        "magazine_issues_without_contents_reading": sum(1 for r in in_mag if r["status"] == "in the corpus" and not r.get("contents_reading")),
        "magazine_issues_without_a_story_record": sum(1 for r in in_mag if r["status"] == "in the corpus" and not r.get("story_records")),
        "story_level": {"records": len(st), "words": sum(x[3] for x in st), "with_author_norm": known, "authors": len({x[8] for x in st if x[8]}), "joint_bylines": sum(1 for x in st if x[12] > 1),
                        "verified_by_people": sum(1 for x in st if x[11]), "needs_look": sum(1 for x in st if x[10])},
        "parallel": {"records": len(mags) - len(st), "words": sum(x[3] for x in mags if x[1] != "stories"), "by_type": dict(Counter(x[2] for x in mags if x[1] != "stories").most_common()),
                     "words_by_type": dict(words_by_type.most_common())},
        "books": {"records": sum(1 for x in light if x[1] == "books"), "words": sum(x[3] for x in light if x[1] == "books")},
        "ocr_quality_of_stories": {"deciles": [q[min(len(q) - 1, len(q) * d // 10)] for d in range(1, 10)] if q else [],
                                   "under_%.2f" % OCR_LOW: sum(1 for v in q if v < OCR_LOW), "without_tokens": len(st) - len(q)},
        "story_likely": {"records": sum(1 for x in mags if x[5]), "words": sum(x[3] for x in mags if x[5]), "issues": len({x[0] for x in mags if x[5]}),
                         "share_of_story_words_if_all_were_stories": None},
        "merge_suspect": {"story_records": sum(1 for x in st if x[6]), "story_words": sum(x[3] for x in st if x[6]),
                          "feature_records": sum(1 for x in mags if x[6] and x[1] != "stories"), "issues": len({x[0] for x in mags if x[6]})},
        "authors": {"author_norm": len(raw), "author_id": len(acount), "merges_applied_from_the_reviewed_table": sum(1 for b in amerge if raw[b]),
                    "records_merged": sum(raw[b] for b in amerge), "merges_proposed": len(proposed), "records_in_proposed_merges": sum(raw[b] for b in proposed),
                    "pairs_one_letter_apart": len(var)},
        "ocr_coverage": {"measured": gaps_doc.get("written"), "rules": gaps_doc.get("rules"),
                         "magazine_issues": dict(Counter(r.get("ocr_status") for r in in_mag if r.get("ocr_status")).most_common()),
                         "pages": sum(r.get("pages") or 0 for r in in_mag), "pages_without_output": sum(r.get("empty_pages") or 0 for r in in_mag),
                         "pages_lost_at_source": {r["id"]: r["pages_lost_at_source"] for r in issue_rows if r.get("pages_lost_at_source")},
                         "pages_without_output_in_failed_and_incomplete": sum(r.get("empty_pages") or 0 for r in in_mag
                                                                              if r.get("ocr_status") in ("recognition_failed", "recognition_incomplete"))},
        "magazine_issues_earlier_rules": {"all": sum(1 for r in in_mag if r["status"] == "in the corpus" and r.get("rules_version") != "2.15"),
                                          "with_the_2.15_postprocess": sum(1 for r in in_mag if r.get("rules_version") != "2.15" and r.get("paratext_postprocess")),
                                          "corrected_by_people": sum(1 for r in in_mag if r["status"] == "in the corpus" and r.get("rules_version") != "2.15" and r.get("corrected_by_people"))},
    }
    true_rows = [r for r in issue_rows if r.get("presented_as_true") and str(r.get("status", "")).startswith("in the corpus") and r.get("kind") == "magazine"]
    counts["presented_as_true"] = {"listed": len(as_true), "issues": len(true_rows), "story_records": sum(r.get("story_records") or 0 for r in true_rows),
                                   "story_words": sum(r.get("story_words") or 0 for r in true_rows)}
    counts["cover_dates_read"] = {"listed": len(date_read), "issues": sum(1 for r in issue_rows if r.get("cover_date_source")),
                                  "by_source": dict(Counter(r["cover_date_source"] for r in issue_rows if r.get("cover_date_source")).most_common())}
    counts["magazine_issues_undated"] = sum(1 for r in in_mag if r["status"] == "in the corpus" and not r.get("year"))
    sl = counts["story_likely"]
    if counts["story_level"]["words"] + sl["words"]:
        sl["share_of_story_words_if_all_were_stories"] = round(sl["words"] / (counts["story_level"]["words"] + sl["words"]), 4)
    for name in ("issues.csv", "authors.csv", "author_variants.csv", "author_merges.csv", "author_merges_proposed.csv") + tuple(f"tables/{t}.csv" for t in tabs):
        p = os.path.join(out, name)
        files[name] = {"lines": sum(1 for _ in open(p, encoding="utf-8")), "bytes": os.path.getsize(p), "sha256": sha256_of(p)}
    evidence = {}
    for e in EVIDENCE:
        p = os.path.join(root, e)
        if os.path.exists(p):
            evidence[e] = {"bytes": os.path.getsize(p), "sha256": sha256_of(p)}
    man = {"label": label, "written": time.strftime("%Y-%m-%dT%H:%M:%S"), "script": f"scripts/release_corpus.py v{VERSION}", "code": git_state(root),
           "source": "data/export/corpus/<id>.jsonl (pipeline/r00_export_stories.py: the live records, people's corrections replayed)",
           "settings": {"min_story_words": MIN_STORY_WORDS, "story_likely": {"words": K.RETYPE_WORDS, "narrative_line": line, "department_titles": K.DEPARTMENT_TITLE_RE.pattern},
                        "long_feature": LONG_FEATURE, "ocr_quality": "share of alphabetic tokens in config/words.txt", "ocr_low": OCR_LOW},
           "counts": counts, "readings_of_long_features": reading_figures(root, sum(1 for x in light if x[9])),
           "measured_elsewhere": [{"what": a, "figure": b, "source": c} for a, b, c in MEASURED],
           "files": files, "evidence": evidence, "tables": {k: v for k, v in tabs.items() if k != "by_magazine"}}
    try:
        man["terms"] = open(os.path.join(root, "docs", "release-terms.md"), encoding="utf-8").read().strip()
    except OSError:
        man["terms"] = None
    with open(os.path.join(out, "DATASHEET.md"), "w", encoding="utf-8") as f:
        f.write(datasheet(man))
    files["DATASHEET.md"] = {"lines": sum(1 for _ in open(os.path.join(out, "DATASHEET.md"), encoding="utf-8")), "bytes": os.path.getsize(os.path.join(out, "DATASHEET.md")),
                             "sha256": sha256_of(os.path.join(out, "DATASHEET.md"))}
    tmpm = os.path.join(out, "manifest.json.tmp")
    json.dump(man, open(tmpm, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.replace(tmpm, os.path.join(out, "manifest.json"))
    return man, out


def pct(a, b):
    return f"{100.0 * a / b:.1f}%" if b else "–"


def datasheet(man):
    c = man["counts"]
    s, p, sl, ms, rd = c["story_level"], c["parallel"], c["story_likely"], c["merge_suspect"], man["readings_of_long_features"]
    t, dr = c.get("presented_as_true") or {}, c.get("cover_dates_read") or {}
    L = [f"# Pulp-magazine text-reuse corpus — release {man['label']}", "",
         f"Written {man['written']} by {man['script']} at commit {(man['code'].get('commit') or 'unknown')[:10]}"
         + (" (with uncommitted changes)" if man["code"].get("uncommitted") else "") + ". Source: " + man["source"] + ".",
         "This sheet is generated from manifest.json; every number in it is in the manifest or the tables.", "",
         "## What it holds", "",
         f"- The approved list has {c['approved_list']:,} items of the Internet Archive's Pulp Magazine Collection; {c['set_aside']:,} are set aside and stay listed "
         f"(issues.csv), {c['in_the_corpus']:,} are in the corpus: **{c['magazine_issues']:,} magazine issues** and "
         + (", ".join(f"{v:,} of kind {k}" for k, v in c["books_and_volumes"].items()) or "no books or bound volumes") + ".",
         f"- **stories.jsonl — the story-level corpus: {s['records']:,} story records, {s['words']:,} words**, of the magazine issues "
         f"(stories of {man['settings']['min_story_words']} words or more). {s['with_author_norm']:,} carry an author_norm ({pct(s['with_author_norm'], s['records'])}); "
         f"{s['authors']:,} different ones. {s['verified_by_people']:,} records are verified by a person; {s['needs_look']:,} carry an open flag of the automation.",
         f"- parallel.jsonl — {p['records']:,} other records of the magazine issues, {p['words']:,} words: "
         + ", ".join(f"{k} {v:,}" for k, v in p["by_type"].items()) + ".",
         f"- books.jsonl — {c['books']['records']:,} records, {c['books']['words']:,} words, of the books and bound volumes: not part of the protocol's corpus, kept as "
         "the other side of a match.", "",
         "## Set aside", ""] + [f"- {k}: {v:,}" for k, v in c["set_aside_by_class"].items()] + ["",
         "Nothing set aside is deleted: every item stays in issues.csv with its class, and a duplicate scan, an edition or an excerpt names the issue it stands "
         "for (config/corpus_set_aside.json, `duplicate_of`). Issues the collection holds twice were searched for twice: from pairs of story records "
         "(4 November 2026) and from the issues' whole texts (23 December 2026, scripts/issue_duplicates.py).", "",
         "**Magazines of true stories are in the corpus** (decision of 23 December 2026; docs/true-story-magazines.md): narrative prose of the pulp market belongs "
         "to it whether or not the magazine presents it as true; news and reportage do not. "
         + (f"{t['issues']:,} magazine issues of the titles presented as true ({t['story_records']:,} story records, {t['story_words']:,} words) are marked "
            "`presented_as_true` in issues.csv and on their records, so that an analysis can be run without them." if t.get("listed") else
            "The titles presented as true are named in docs/true-story-magazines.md."), "",
         "## How it was assembled", "",
         "- Magazine issues by the rules that assembled them: " + ", ".join(f"{k}: {v:,}" for k, v in c["magazine_issues_by_rules"].items())
         + f". {c['magazine_issues_earlier_rules']['all']:,} issues are live at earlier rules (held by the continuity guard, or corrected by people before a later install: "
         f"{c['magazine_issues_earlier_rules']['corrected_by_people']:,}); {c['magazine_issues_earlier_rules']['with_the_2.15_postprocess']:,} of them were changed by the paratext "
         "post-process of rules 2.15, the others had nothing for it to change or were not reached by it.",
         f"- {c['magazine_issues_without_contents_reading']:,} magazine issues have no contents reading; {c['magazine_issues_without_a_story_record']:,} have no story record; "
         f"{len(c['items_without_records'])} items have no records at all" + (": " + ", ".join(c["items_without_records"][:8]) if c["items_without_records"] else "") + ".", "",
         "## Known limits, with their numbers", "",
         f"1. **Stories typed as features.** {sl['records']:,} feature records ({sl['words']:,} words, in {sl['issues']:,} issues) are marked `story_likely`: 5,000 words or "
         f"more, a narrative reading of {man['settings']['story_likely']['narrative_line']} or more, not a department. If all were stories they would be "
         f"{pct(sl['words'], sl['words'] + s['words'])} of the story words. They are **not retyped**: on two unread samples the mark was right for"]
    for name, v in rd["samples"].items():
        if name.startswith("validation") and v["read"]:
            L.append(f"   - {name}: {v['by_reading'].get('story', 0)} of {v['read']} stories ({pct(v['by_reading'].get('story', 0), v['read'])}; by words "
                     f"{pct(v['words_by_reading'].get('story', 0), sum(v['words_by_reading'].values()))})")
    L += ["   — under the bar of nine in ten set before the reading. The registered analysis runs on the records of type story; the marked records serve a "
          "sensitivity analysis. tables/by_decade_genre.csv gives the mark by decade and genre.",
          f"2. **Records that hold more than one piece.** {ms['story_records']:,} story records ({ms['story_words']:,} words) and {ms['feature_records']:,} feature records, "
          f"in {ms['issues']:,} issues, contain the start page of a story the contents page lists and no record accounts for (`merge_suspect`, `contents_inside`). "
          "This is positive evidence only: its precision is not yet measured by a reading, and an issue without a contents reading cannot be marked.",
          "3. **Issues at earlier rules.** See the counts above and `rules_version` in issues.csv and on every record.",
          f"4. **Reading quality.** `ocr_quality` is the share of a record's alphabetic tokens that are dictionary words; over the story records its deciles are "
          + ", ".join(f"{v:.3f}" for v in c["ocr_quality_of_stories"]["deciles"]) + f"; {c['ocr_quality_of_stories'].get('under_%.2f' % man['settings']['ocr_low'], 0):,} "
          f"story records are under {man['settings']['ocr_low']:.2f}. The accuracy against hand-transcribed pages is not yet measured.",
          f"5. **Authors.** Three layers: the by-line as printed (`author`); `author_norm`, the by-line normalised mechanically (credits, titles and degrees cut; "
          f"{c['authors']['author_norm']:,} forms); `author_id`, after the merges a person has confirmed in config/author_table.json ({c['authors']['merges_applied_from_the_reviewed_table']:,} "
          f"applied, {c['authors']['records_merged']:,} records; {c['authors']['author_id']:,} ids). The release proposes {c['authors']['merges_proposed']:,} further merges of misread forms "
          f"({c['authors']['records_in_proposed_merges']:,} records; author_merges_proposed.csv) and applies none of them. Pseudonyms and house names are not resolved: `author_id` is a "
          f"name, not yet a writer. {s['joint_bylines']:,} story records have a joint by-line (`authors_norm`).",
          "6. **OCR coverage.** " + (f"Measured {c['ocr_coverage']['measured']} (scripts/ocr_coverage.py): magazine issues by OCR status — "
          + ", ".join(f"{k} {v:,}" for k, v in c["ocr_coverage"]["magazine_issues"].items()) + f". {c['ocr_coverage']['pages_without_output']:,} of {c['ocr_coverage']['pages']:,} "
          f"pages are without OCR output, {c['ocr_coverage']['pages_without_output_in_failed_and_incomplete']:,} of them in the issues with status recognition_failed or "
          "recognition_incomplete (`ocr_status` in issues.csv, `issue_ocr_status` on the records). A page without output is a blank leaf, a plate, or a page that was not "
          "read; the text of an issue with one of those two statuses is incomplete. (On 14 and 15 December 2026 the issues whose page images had been written black by the "
          "imaging stage — a palettised bitonal scan the decoder could not read — were imaged and read again; docs/corpus-build-log.md.)"
          + (" Pages that cannot be had because the master is damaged at the archive itself are blank pages in their place (`pages_lost_at_source` in issues.csv; "
             "config/damaged_masters.json): " + ", ".join(f"{i} {n}" for i, n in sorted(c["ocr_coverage"].get("pages_lost_at_source", {}).items())) + "."
             if c["ocr_coverage"].get("pages_lost_at_source") else "") if c["ocr_coverage"]["measured"] else "Not measured for this release."), "",
          f"7. **Dates and identity.** `cover_date` is the archive's record of the item. {c.get('magazine_issues_undated', 0):,} magazine issues in the corpus are undated. "
          + (f"For {dr['issues']:,} issues the date was corrected ("
             + ", ".join(f"{k}: {v:,}" for k, v in dr["by_source"].items()) + "; `cover_date_source`, `cover_date_archive`; config/cover_dates_read.json). " if dr.get("issues") else "")
          + "An archive item can carry the name and date of another issue than the one it holds: this was seen among the duplicate scans of 23 December 2026, where two "
          "items named for different issues held the same text; it has not been checked for the other issues.",
          "8. **Reprints.** A story printed again in another issue or another magazine is in the corpus each time; reprints are not consolidated in this release.", "",
          "## Measured elsewhere", ""] + [f"- {m['what']}: {m['figure']} ({m['source']})." for m in man["measured_elsewhere"]] + ["",
          f"The readings of long features: {rd['readings']:,} records read by Sujin Kang; {rd['attached_to_live_records']:,} are attached to the live record as `reader_type`.", "",
          "## The fields", ""]
    for name, fields in FIELDS:
        L += [f"**{name}**", ""] + [f"- `{'`, `'.join(k.split(', '))}` — {v}" for k, v in fields] + [""]
    L += ["## Terms of use and citation", "", man.get("terms") or "Not written for this release (docs/release-terms.md).", "",
          "## Files", "", "| file | lines | bytes | sha256 |", "|---|---|---|---|"]
    L += [f"| {k} | {v['lines']:,} | {v['bytes']:,} | {v['sha256'][:16]}… |" for k, v in man["files"].items()]
    L += ["", "## Evidence the assembly and the review read (deposited with the corpus)", ""] + [f"- {k} ({v['bytes']:,} bytes, sha256 {v['sha256'][:16]}…)" for k, v in man["evidence"].items()]
    return "\n".join(L) + "\n"


def summary(man, out):
    c = man["counts"]
    s, sl, ms = c["story_level"], c["story_likely"], c["merge_suspect"]
    lines = [f"release {man['label']} -> {out}",
             f"items: approved {c['approved_list']:,} | set aside {c['set_aside']:,} | magazine issues {c['magazine_issues']:,} | books and volumes {sum(c['books_and_volumes'].values()):,}",
             f"story-level: {s['records']:,} records, {s['words']:,} words | parallel: {c['parallel']['records']:,} records, {c['parallel']['words']:,} words",
             f"rules: {c['magazine_issues_by_rules']} | post-processed {c['magazine_issues_postprocessed']:,} | no contents reading {c['magazine_issues_without_contents_reading']:,} "
             f"| no story record {c['magazine_issues_without_a_story_record']:,} | no records {len(c['items_without_records'])}",
             f"story_likely: {sl['records']:,} records, {sl['words']:,} words, {sl['issues']:,} issues ({pct(sl['words'], sl['words'] + s['words'])} of story words if all were stories)",
             f"merge_suspect: {ms['story_records']:,} story records ({ms['story_words']:,} words), {ms['feature_records']:,} feature records, {ms['issues']:,} issues",
             f"ocr_quality of stories, deciles: {c['ocr_quality_of_stories']['deciles']} | under {OCR_LOW}: {c['ocr_quality_of_stories'].get('under_%.2f' % OCR_LOW)}",
             f"authors: {s['authors']:,} author_id among stories ({pct(s['with_author_norm'], s['records'])} of story records named; {s['joint_bylines']:,} joint by-lines) | "
             f"merges applied from the reviewed table {c['authors']['merges_applied_from_the_reviewed_table']:,} | proposed, not applied {c['authors']['merges_proposed']:,} "
             f"({c['authors']['records_in_proposed_merges']:,} records) | pairs one letter apart {c['authors']['pairs_one_letter_apart']:,}",
             f"OCR status of the magazine issues: {c['ocr_coverage']['magazine_issues'] or 'not measured'} | pages without output "
             f"{c['ocr_coverage']['pages_without_output']:,} of {c['ocr_coverage']['pages']:,}"]
    for name, v in man["readings_of_long_features"]["samples"].items():
        lines.append(f"readings, {name}: read {v['read']} of {v['drawn']}, stories {v['by_reading'].get('story', 0)}")
    lines.append("by decade (issues | story words | story_likely share | merge-suspect story records | earlier rules | stories under 0.90):")
    for r in man["tables"]["by_decade"]:
        lines.append(f"  {r['decade']:8} {r['issues']:5,} | {r['story_words']:13,} | {r['story_likely_share'] if r['story_likely_share'] is not None else '-':>6} | "
                     f"{r['merge_suspect_story_records']:5,} | {r['issues_earlier_rules']:4,} | {r['stories_ocr_under_90']:6,}")
    return "\n".join(lines)


def selftest():
    global _WORDS
    saved = _WORDS
    root = tempfile.mkdtemp(prefix="release-selftest-")
    try:
        def put(rel, obj, raw=False):
            p = os.path.join(root, rel)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w", encoding="utf-8") as f:
                f.write(obj if raw else json.dumps(obj))
        story = "He said he would go and she said she was glad that he had come back to the old house at last . " * 8
        essay = "The alloy is composed of copper and zinc in proportions which vary with the purpose of the casting . " * 60
        tale = "He walked on and she followed him and he said it was late and they went down to the river together . " * 300
        put("config/words.txt", "\n".join(sorted(set((story + essay + tale).lower().split()) - {"."})), raw=True)
        put("config/corpus_issues.json", {"issues": [
            {"id": "aa_1930_01", "magazine": "Aa", "cover_date": "1930-01", "genre": "weird", "format": "pulp", "ia_identifier": "aa1"},
            {"id": "aa_1941_05", "magazine": "Aa", "cover_date": "1941-05", "genre": "weird", "format": "pulp"},
            {"id": "bk_1925", "magazine": "A Book", "cover_date": "1925", "genre": "western", "format": "book"},
            {"id": "cm_1950_02", "magazine": "Comic", "cover_date": "1950-02", "genre": "hero", "format": "comic"},
            {"id": "zz_undated", "magazine": "Zz", "cover_date": None, "genre": None, "format": "pulp"}]})
        put("config/corpus_set_aside.json", {"issues": [{"id": "cm_1950_02", "class": "comic", "reason": "a comic"}]})
        put("config/corpus_kinds.json", {"kinds": {"bk_1925": {"kind": "book"}}})

        def rec(iid, n, typ, text, pages, title, author=None, **kw):
            d = {"story_id": f"{iid}_a{n:03d}", "issue": iid, "type": typ, "title": title, "author": author, "text": text, "n_words": len(text.split()),
                 "pages": pages, "corpus": "story-level" if typ == "story" and len(text.split()) >= 50 else "parallel", "status": "auto", "needs_look": False,
                 "department": None, "flags": []}
            d.update(kw)
            return d

        def issue(iid, recs, backend="rules_v2.15", toc=None, pp=None):
            live = {"issue": iid, "backend": backend, "articles": []}
            if pp:
                live["paratext_postprocess"] = {"rules": pp}
            put(f"data/articles/{iid}/articles.json", live)
            if toc is not None:
                put(f"data/assembly_v2/rules/{iid}/analysis.json", {"toc": toc, "toc_kind": "pieces"})
            put(f"data/export/corpus/{iid}.jsonl", "\n".join(json.dumps(r) for r in recs) + "\n", raw=True)
        issue("aa_1930_01", [
            rec("aa_1930_01", 1, "story", story, [5, 6, 7], "The Old House", "Capt. JOHN SMITH Author of \"Gold\", etc."),
            rec("aa_1930_01", 2, "feature", tale, [8, 9, 10, 11, 12], "A Science Talk", "John Smyth"),         # narrative, long: story_likely; holds a listed story
            rec("aa_1930_01", 3, "feature", essay, [13, 14], "Brass", "THE EDITOR"),
            rec("aa_1930_01", 4, "story", "Too short .", [15], "Scrap"),
            rec("aa_1930_01", 5, "story", story, [16, 17], "The River", "John Smith")],
            toc=[{"title": "THE OLD HOUSE", "type": "story", "scan": 5, "confidence": 1.0}, {"title": "A Science Talk", "type": "feature", "scan": 8, "confidence": 1.0},
                 {"title": "THE LOST CITY", "type": "story", "scan": 10, "confidence": 0.35}, {"title": "THE RIVER", "type": "story", "scan": 16, "confidence": 1.0},
                 {"title": "Brass", "type": "feature", "scan": 13, "confidence": 1.0}])
        issue("aa_1941_05", [rec("aa_1941_05", 1, "story", story.replace("house", "hxuse"), [3, 4], "Back", "Mary Jones"),
                             rec("aa_1941_05", 2, "feature", tale, [5, 6, 7], "Editor's Corner")], backend="rules_v2.6 + the model's changes (split)", pp="2.15")
        issue("bk_1925", [rec("bk_1925", 1, "story", story, [1, 2], "Chapter I")], backend="book_v1")
        put("data/review/feature_reading.jsonl", json.dumps({"id": "aa_1930_01", "record": "aa_1930_01_a002", "reading": "story"}) + "\n"
            + json.dumps({"id": "aa_1941_05", "record": "aa_1941_05_a002", "reading": "department"}) + "\n", raw=True)
        put("data/corpus/p52-2026-10-16/kind_review.json", {"narrative_threshold": 6.0, "titles": [], "validation": {
            "listed": [{"id": "aa_1930_01", "feature": {"aid": "aa_1930_01_a002", "words": len(tale.split())}}],
            "elsewhere": [{"id": "aa_1941_05", "feature": {"aid": "aa_1941_05_a002", "words": 100}}]}})
        put("config/presented_as_true.json", {"issues": ["aa_1941_05", "not_in_the_list"]})
        put("config/cover_dates_read.json", {"issues": {"aa_1941_05": {"cover_date": "1941-06", "source": "read from the issue"}}})
        put("docs/release-terms.md", "Terms: a test.", raw=True)
        _WORDS = None
        man, out = build(root, "1.0rc-test", workers=1, log=lambda *_: None)
        assert man, out
        c = man["counts"]
        assert c["presented_as_true"]["listed"] == 2 and c["presented_as_true"]["issues"] == 1 and c["presented_as_true"]["story_records"] == 1, c["presented_as_true"]
        assert c["cover_dates_read"] == {"listed": 1, "issues": 1, "by_source": {"read from the issue": 1}}, c["cover_dates_read"]
        import csv as _csv
        _rows = {r["id"]: r for r in _csv.DictReader(open(os.path.join(out, "issues.csv"), encoding="utf-8"))}
        assert (_rows["aa_1941_05"]["cover_date"], _rows["aa_1941_05"]["cover_date_archive"], _rows["aa_1941_05"]["cover_date_source"]) == ("1941-06", "1941-05", "read from the issue")
        assert _rows["aa_1941_05"]["presented_as_true"] == "yes" and _rows["aa_1930_01"]["presented_as_true"] == "" and _rows["aa_1930_01"]["cover_date_source"] == ""
        _s41 = [json.loads(l) for l in open(os.path.join(out, "stories.jsonl"), encoding="utf-8") if '"aa_1941_05_a001"' in l][0]
        assert _s41["presented_as_true"] is True and _s41["cover_date"] == "1941-06" and _s41["cover_date_source"] == "read from the issue" and _s41["year"] == 1941, _s41
        _sheet = open(os.path.join(out, "DATASHEET.md"), encoding="utf-8").read()
        assert "## The fields" in _sheet and "Terms: a test." in _sheet and "1 magazine issues of the titles presented as true" in _sheet and "kept for separate study" not in _sheet
        assert "7. **Dates and identity.**" in _sheet and "read from the issue: 1" in _sheet
        assert c["approved_list"] == 5 and c["set_aside"] == 1 and c["magazine_issues"] == 3 and c["books_and_volumes"] == {"book": 1}, c
        assert c["items_without_records"] == ["zz_undated"]
        assert c["story_level"]["records"] == 3 and c["parallel"]["records"] == 4 and c["books"]["records"] == 1, c
        assert c["magazine_issues_by_rules"] == {"2.15": 1, "2.6": 1} and c["magazine_issues_postprocessed"] == 1
        S = [json.loads(l) for l in open(os.path.join(out, "stories.jsonl"), encoding="utf-8")]
        P = {r["story_id"]: r for r in map(json.loads, open(os.path.join(out, "parallel.jsonl"), encoding="utf-8"))}
        assert [r["story_id"] for r in S] == ["aa_1930_01_a001", "aa_1930_01_a005", "aa_1941_05_a001"]
        assert S[0]["author_norm"] == "john smith" == S[1]["author_norm"] and S[0]["decade"] == "1930s" and S[0]["ocr_quality"] == 1.0
        assert S[2]["ocr_quality"] < 1.0 and S[2]["rules_version"] == "2.6" and S[2]["paratext_postprocess"] == "2.15"
        assert S[2]["contents_inside"] is None and S[2]["merge_suspect"] is None            # no contents reading: unknown, not False
        f2 = P["aa_1930_01_a002"]
        assert f2["story_likely"] and f2["merge_suspect"] and [e["title"] for e in f2["contents_inside"]] == ["THE LOST CITY"] and f2["reader_type"] == "story"
        assert not P["aa_1930_01_a003"]["story_likely"] and P["aa_1930_01_a003"]["author_norm"] is None and P["aa_1930_01_a003"]["contents_inside"] == []
        assert not P["aa_1941_05_a002"]["story_likely"]                                      # a department by its title
        assert P["aa_1941_05_a002"]["reader_type"] is None                                   # the record is no longer the one that was read
        assert P["aa_1930_01_a004"]["type"] == "story" and P["aa_1930_01_a004"]["corpus"] == "parallel"
        assert c["story_likely"]["records"] == 1 and c["merge_suspect"]["feature_records"] == 1 and c["merge_suspect"]["story_records"] == 0
        assert ("john smith", 2, "john smyth", 1) in variants(Counter({"john smith": 2, "john smyth": 1, "mary jones": 1}))
        rows = {r["id"]: r for r in csv.DictReader(open(os.path.join(out, "issues.csv"), encoding="utf-8"))}
        assert rows["cm_1950_02"]["status"] == "set aside" and rows["cm_1950_02"]["set_aside_class"] == "comic" and rows["zz_undated"]["status"] == "in the corpus, no records"
        assert rows["aa_1930_01"]["story_records"] == "2" and rows["bk_1925"]["kind"] == "book" and rows["bk_1925"]["story_records"] == "1"
        t = {r["decade"]: r for r in csv.DictReader(open(os.path.join(out, "tables", "by_decade.csv"), encoding="utf-8"))}
        assert t["1930s"]["story_likely_records"] == "1" and t["1940s"]["issues_earlier_rules"] == "1" and t["1930s"]["issues_earlier_rules"] == "0"
        assert man["files"]["stories.jsonl"]["lines"] == 3 and man["files"]["stories.jsonl"]["sha256"] == sha256_of(os.path.join(out, "stories.jsonl"))
        rs = man["readings_of_long_features"]["samples"]
        assert rs["validation, listed issues"]["by_reading"] == {"story": 1} and rs["validation, the rest of the corpus"]["by_reading"] == {"department": 1}
        sheet = open(os.path.join(out, "DATASHEET.md"), encoding="utf-8").read()
        assert "3 story records" in sheet and "story_likely" in sheet and "1 of 1 stories" in sheet
        again, why = build(root, "1.0rc-test", workers=1, log=lambda *_: None)
        assert again is None and "never written over" in why
        os.utime(os.path.join(root, "data", "articles", "aa_1930_01", "articles.json"), (time.time() + 60, time.time() + 60))
        again, why = build(root, "1.0rc-test2", workers=1, log=lambda *_: None)
        assert again is None and "older than their live records" in why and not os.path.exists(os.path.join(root, "data", "release", "1.0rc-test2", "manifest.json"))
        two, out2 = build(root, "1.0rc-test3", workers=2, allow_stale=True, log=lambda *_: None)
        assert two["counts"]["items_with_stale_export"] == ["aa_1930_01"] and two["counts"]["story_level"]["records"] == 1
        assert author_norm("David H. Keller, M.D.") == "david h keller" and author_norm("Capt. S. P. Meek, U.S.A.") == "s p meek" and author_norm("Edward E. Smith, Ph.D.") == "edward e smith"
        cnt = Counter({"edmond hamilton": 224, "edmond hamelton": 1, "edmund hamilton": 3, "john a thompson": 110, "john h thompson": 2, "l sprague de camp": 149,
                       "l sprague decamp": 2, "poul anderson": 101, "paul anderson": 5, "lee owens": 42, "lee owen": 1})
        assert merges(cnt) == {"edmond hamelton": "edmond hamilton", "l sprague decamp": "l sprague de camp", "lee owen": "lee owens"}, merges(cnt)
        assert S[0]["author_id"] == "john smith" and S[0]["authors_norm"] == ["john smith"] and S[0]["issue_ocr_status"] is None
        assert "author_merges_proposed.csv" in man["files"] and man["counts"]["ocr_coverage"]["measured"] is None and man["counts"]["authors"]["merges_applied_from_the_reviewed_table"] == 0
        assert authors_norm("J. U. Giesy and Junius B. Smith") == ["j u giesy", "junius b smith"] and authors_norm("Edwin Balmer & Philip Wylie") == ["edwin balmer", "philip wylie"]
        assert authors_norm("Rod and Gun") == ["rod and gun"] and authors_norm("THE EDITOR") == [] and authors_norm('John Smith, Author of "Sand and Sea"') == ["john smith"]
        put("config/author_table.json", {"merges": {"john smyth": "john smith", "mary jones": "john smyth"}, "rejected": [["a b", "c d"]]})
        put("data/corpus/p52-2026-10-16/ocr_coverage.json", {"written": "2026-12-14T13:00:00", "rules": {}, "items": {
            "aa_1930_01": {"pages": 20, "empty": 1, "status": "complete"}, "aa_1941_05": {"pages": 30, "empty": 29, "status": "recognition_failed"}}})
        put("config/damaged_masters.json", {"masters": {"aa_1930_01": {"md5": "x", "lost": ["p034.jpg", "p035.jpg", "p036.jpg"]}}})
        for iid in ("aa_1930_01",):
            os.utime(os.path.join(root, "data", "export", "corpus", f"{iid}.jsonl"), (time.time() + 120, time.time() + 120))
        m4, out4 = build(root, "1.0rc-test4", workers=1, log=lambda *_: None)
        P4 = {r["story_id"]: r for f in ("stories", "parallel") for r in map(json.loads, open(os.path.join(out4, f + ".jsonl"), encoding="utf-8"))}
        assert P4["aa_1930_01_a002"]["author_norm"] == "john smyth" and P4["aa_1930_01_a002"]["author_id"] == "john smith" and P4["aa_1941_05_a001"]["author_id"] == "john smith"
        assert P4["aa_1941_05_a001"]["issue_ocr_status"] == "recognition_failed" and m4["counts"]["ocr_coverage"]["magazine_issues"] == {"complete": 1, "recognition_failed": 1}
        assert m4["counts"]["authors"]["merges_applied_from_the_reviewed_table"] == 2 and "recognition_failed 1" in open(os.path.join(out4, "DATASHEET.md"), encoding="utf-8").read()
        assert m4["counts"]["ocr_coverage"]["pages_lost_at_source"] == {"aa_1930_01": 3} and "damaged at the archive itself are blank pages in their place (`pages_lost_at_source` in issues.csv; config/damaged_masters.json): aa_1930_01 3." in open(os.path.join(out4, "DATASHEET.md"), encoding="utf-8").read()
        assert {r["id"]: r["pages_lost_at_source"] for r in csv.DictReader(open(os.path.join(out4, "issues.csv"), encoding="utf-8"))}["aa_1930_01"] == "3"
        assert author_norm("By Dr. H. Bedford-Jones") == "h bedford jones" and author_norm("Author of \"X\"") is None and author_norm("A. B.") is None
        assert rules_version("rules_v2.15") == "2.15" and rules_version("rules_v2.6 + the model's changes (join)") == "2.6"
        assert same_title("FLIGHT FROM FARISHA", "Flight from Farisha (Short Novel)") and not same_title("A Bedtime Story", "Flight from Farisha")
    finally:
        _WORDS = saved
        shutil.rmtree(root, ignore_errors=True)
    print("selftest ok")
    return True


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--label", help="the release's name: 1.0rc-<date> for a candidate, 1.0 for the frozen corpus")
    ap.add_argument("--workers", type=int, default=12)
    ap.add_argument("--out", help="the folder the release folder is made in (default data/release)")
    ap.add_argument("--allow-stale", action="store_true", help="leave out, and list, the issues whose export is older than their live records")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        sys.exit(0 if selftest() else 1)
    if not a.label or not re.fullmatch(r"[0-9]+\.[0-9]+(rc-[0-9]{4}-[0-9]{2}-[0-9]{2}[a-z]?)?", a.label):
        sys.exit("give --label 1.0rc-YYYY-MM-DD (a candidate) or 1.0 (the frozen corpus)")
    man, out = build(ROOT, a.label, a.out, a.workers, allow_stale=a.allow_stale)
    if not man:
        sys.exit("STOP: " + out)
    text = summary(man, out)
    with open(os.path.join(out, "summary.txt"), "w", encoding="utf-8") as f:
        f.write(text + "\n")
    print(text)


if __name__ == "__main__":
    main()
