#!/usr/bin/env python3
"""OCR coverage: the pages the reading stage left without output (14 December 2026). Read-only.

Found from the first release candidate: of the 83 magazine issues without a story record, 50 are full scans of 116 to
768 pages with a few dozen words in all — Argosy of 1929–30, The Popular Magazine of 1912–18, Thrilling Wonder
Stories. Their state files say the reading stage (s02, the Surya server) "read" 148 pages in 11 to 15 seconds and
their layout files hold `"regions": []` for every page but the cover: the server answered with empty pages and the
run recorded the issue as read. Nothing downstream could notice: a page without regions is a legal page.

This script measures that over every item in the corpus, so that the issues can be read again and the datasheet can
state how many were affected. Per item, from data/layout/<id>/page_NNNN.json, data/text/<id>/routeA/page_NNNN.txt and
the state file data/corpus/state/<id>.json:

    pages            layout files
    empty            pages whose layout has no region
    black            of those, the pages whose image is black all over (the cause found on 14 December: a bitonal
                     leaf saved with the values 0 and 1 — pipeline/s01c_fetch.normalise_levels)
    small            of the pages without a region, those under 300 pixels on their longer side by the layout file: not
                     a page but a thumbnail that lay in the master beside the pages (found on 15 December in one issue,
                     whose raw zip carried a viewer's .xvpics folder — pipeline/s01c_fetch.page_leaf)
    longest_run      the longest run of consecutive pages without a region
    text_bytes       the bytes of the text read (routeA)
    ia_bytes         the bytes of the Internet Archive's own OCR text of the same scan (djvu_txt), when recorded
    ratio            text_bytes / ia_bytes
    read_seconds     what the state file says the reading took, and per page

and an OCR status, by rules fixed here and reported with their numbers:

    recognition_failed       half of the pages or more are without OCR output
    recognition_incomplete   not failed; eight or more consecutive pages are without OCR output (a blank leaf or a
                             plate accounts for one or two)
    low_text_yield           neither; the text recognised is under half of the archive's OCR text of the same scan
    complete                 everything else
    not_processed            the item has no layout files at all

Written to data/corpus/p52-2026-10-16/ocr_coverage.json (every item) and ocr_coverage.csv (the items not complete).
scripts/release_corpus.py reads the file when it is there: issues.csv gets the columns (`ocr_status`), every record
`issue_ocr_status`, the datasheet the counts.

    python3 scripts/ocr_coverage.py [--workers 12]
    python3 scripts/ocr_coverage.py --selftest
"""
import argparse
import csv
import json
import os
import re
import shutil
import sys
import tempfile
import time
from collections import Counter
from multiprocessing import Pool

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join("data", "corpus", "p52-2026-10-16", "ocr_coverage.json")
EMPTY_BYTES = 200          # a layout file under this size is parsed to see whether it has a region (an empty one has 61)
FAILED_SHARE = 0.5
INCOMPLETE_RUN = 8
LOW_YIELD_RATIO = 0.5
NOT_COMPLETE = ("recognition_failed", "recognition_incomplete", "low_text_yield")
MIN_PAGES = 8              # an item of fewer pages (a cover, a card) is not judged


def classify(pages, empty, run, ratio):
    if pages < MIN_PAGES:
        return "complete"
    if empty / pages >= FAILED_SHARE:
        return "recognition_failed"
    if run >= INCOMPLETE_RUN:
        return "recognition_incomplete"
    if ratio is not None and ratio < LOW_YIELD_RATIO:
        return "low_text_yield"
    return "complete"


SMALL_PX = 300             # a page image under this on its longer side is a thumbnail (the working pages are 2200 high)
BLACK_BYTES = 80_000       # a black page of 1500 by 2200 is a JPEG of about 19 kB; a larger file is not looked at
BLACK_SHARE = 0.98         # of the pixels under BLACK_LEVEL
BLACK_LEVEL = 16


def is_black(path):
    """A page image that is black all over (a bitonal leaf saved with the values 0 and 1: s01c_fetch.normalise_levels)."""
    try:
        if os.path.getsize(path) > BLACK_BYTES:
            return False
        from PIL import Image
        with Image.open(path) as im:
            im.draft("L", (max(1, im.width // 8), max(1, im.height // 8)))
            h = im.convert("L").histogram()
        return sum(h[:BLACK_LEVEL]) >= BLACK_SHARE * sum(h)
    except Exception:
        return False


def black_pages(root, iid):
    """The page numbers of an item whose image is black."""
    d = os.path.join(root, "data", "pages", iid)
    out = []
    try:
        names = sorted(os.listdir(d))
    except OSError:
        return out
    for n in names:
        m = re.fullmatch(r"page_(\d+)\.(?:jpe?g|png)", n, re.I)
        if m and is_black(os.path.join(d, n)):
            out.append(int(m.group(1)))
    return out


def one(args):
    iid, root = args
    d = os.path.join(root, "data", "layout", iid)
    try:
        names = sorted(n for n in os.listdir(d) if re.fullmatch(r"page_\d+\.json", n))
    except OSError:
        return iid, None
    empty, run, best, black, small = 0, 0, 0, 0, 0
    for n in names:
        p = os.path.join(d, n)
        e = False
        try:
            if os.path.getsize(p) < EMPTY_BYTES:
                lay = json.load(open(p, encoding="utf-8"))
                e = not (lay.get("regions") or [])
                if e and 0 < max(float(lay.get("width") or 0), float(lay.get("height") or 0)) < SMALL_PX:
                    small += 1
        except (OSError, ValueError, TypeError):
            e = True
        if e:
            empty += 1
            black += is_black(os.path.join(root, "data", "pages", iid, n[:-5] + ".jpg"))   # only pages without output are looked at
            run += 1
            best = max(best, run)
        else:
            run = 0
    tb = 0
    try:
        with os.scandir(os.path.join(root, "data", "text", iid, "routeA")) as it:
            tb = sum(x.stat().st_size for x in it if x.name.endswith(".txt"))
    except OSError:
        pass
    st = {}
    try:
        st = json.load(open(os.path.join(root, "data", "corpus", "state", f"{iid}.json"), encoding="utf-8")).get("stages", {})
    except (OSError, ValueError):
        pass
    ia = ((st.get("downloaded") or {}).get("files") or {}).get("djvu_txt", {}).get("bytes")
    rd = st.get("read") or {}
    pages = len(names)
    ratio = round(tb / ia, 3) if ia else None
    return iid, {"pages": pages, "empty": empty, "black": black, "small": small, "longest_run": best, "text_bytes": tb, "ia_bytes": ia, "ratio": ratio,
                 "read": (rd.get("ts") or "")[:10] or None, "read_seconds": rd.get("seconds"),
                 "seconds_per_page": round(rd["seconds"] / pages, 3) if rd.get("seconds") and pages else None,
                 "status": classify(pages, empty, best, ratio)}


def build(root, workers=4):
    sel = json.load(open(os.path.join(root, "config", "corpus_issues.json"), encoding="utf-8"))["issues"]
    try:
        aside = {e["id"] for e in json.load(open(os.path.join(root, "config", "corpus_set_aside.json"), encoding="utf-8")).get("issues", [])}
    except (OSError, ValueError):
        aside = set()
    try:
        kinds = {i: (e.get("kind") if isinstance(e, dict) else e) for i, e in json.load(open(os.path.join(root, "config", "corpus_kinds.json"), encoding="utf-8")).get("kinds", {}).items()}
    except (OSError, ValueError):
        kinds = {}
    meta = {m["id"]: m for m in sel if m["id"] not in aside}
    jobs = [(i, root) for i in sorted(meta)]
    if workers > 1 and len(jobs) > 1:
        with Pool(workers) as pool:
            res = pool.map(one, jobs, chunksize=20)
    else:
        res = [one(j) for j in jobs]
    items = {}
    for iid, r in res:
        r = r or {"pages": 0, "empty": 0, "black": 0, "small": 0, "longest_run": 0, "text_bytes": 0, "ia_bytes": None, "ratio": None, "read": None, "read_seconds": None,
                  "seconds_per_page": None, "status": "not_processed"}
        r["kind"] = kinds.get(iid, "magazine")
        r["magazine"], r["cover_date"] = meta[iid].get("magazine"), meta[iid].get("cover_date")
        items[iid] = r
    by = Counter((r["kind"] == "magazine", r["status"]) for r in items.values())
    bad = {i: r for i, r in items.items() if r["status"] in NOT_COMPLETE}
    doc = {"written": time.strftime("%Y-%m-%dT%H:%M:%S"), "script": "scripts/ocr_coverage.py",
           "rules": {"recognition_failed": f"pages without OCR output >= {FAILED_SHARE} of the pages", "recognition_incomplete": f"a run of >= {INCOMPLETE_RUN} consecutive pages without OCR output",
                     "low_text_yield": f"text recognised < {LOW_YIELD_RATIO} of the archive's OCR text", "min_pages": MIN_PAGES},
           "counts": {"items": len(items), "magazine_issues": {c: n for (m, c), n in sorted(by.items()) if m},
                      "books_and_volumes": {c: n for (m, c), n in sorted(by.items()) if not m},
                      "pages": sum(r["pages"] for r in items.values()), "empty_pages": sum(r["empty"] for r in items.values()),
                      "black_pages": sum(r["black"] for r in items.values()), "items_with_black_pages": sum(1 for r in items.values() if r["black"]),
                      "small_pages": sum(r["small"] for r in items.values()), "items_with_small_pages": sorted(i for i, r in items.items() if r["small"]),
                      "black_pages_in_complete_items": sum(r["black"] for r in items.values() if r["status"] == "complete"),
                      "complete_items_with_black_pages": sum(1 for r in items.values() if r["status"] == "complete" and r["black"]),
                      "empty_pages_in_failed_and_incomplete": sum(r["empty"] for r in bad.values() if r["status"] != "low_text_yield"),
                      "by_day_read": dict(sorted(Counter(r["read"] or "?" for r in bad.values()).items())),
                      "by_magazine": dict(Counter(r["magazine"] for r in bad.values()).most_common(40))},
           "items": items}
    return doc


def write(root, doc):
    p = os.path.join(root, OUT)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    json.dump(doc, open(p + ".tmp", "w", encoding="utf-8"), ensure_ascii=False)
    os.replace(p + ".tmp", p)
    rows = sorted(((i, r) for i, r in doc["items"].items() if r["status"] != "complete" or r["black"] or r["small"]), key=lambda x: (x[1]["status"], x[0]))
    with open(p[:-5] + ".csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id", "ocr_status", "kind", "magazine", "cover_date", "pages", "empty", "black", "small", "longest_run", "text_bytes", "ia_bytes", "ratio", "read", "read_seconds", "seconds_per_page"])
        for i, r in rows:
            w.writerow([i, r["status"], r["kind"], r["magazine"], r["cover_date"], r["pages"], r["empty"], r["black"], r["small"], r["longest_run"], r["text_bytes"], r["ia_bytes"], r["ratio"],
                        r["read"], r["read_seconds"], r["seconds_per_page"]])
    return p


def summary(doc):
    c = doc["counts"]
    L = [f"items {c['items']:,} | pages {c['pages']:,} | empty pages {c['empty_pages']:,} ({100.0 * c['empty_pages'] / max(c['pages'], 1):.1f}%), "
         f"of them {c['empty_pages_in_failed_and_incomplete']:,} in the items with status recognition_failed or recognition_incomplete",
         f"black page images among the pages without output: {c['black_pages']:,} in {c['items_with_black_pages']:,} items; of them {c['black_pages_in_complete_items']:,} "
         f"in {c['complete_items_with_black_pages']:,} items with status complete",
         f"pages without output that are thumbnails, not pages (under {SMALL_PX} px): {c['small_pages']:,} in {len(c['items_with_small_pages'])} items"
         + (": " + ", ".join(c["items_with_small_pages"][:12]) if c["items_with_small_pages"] else ""),
         f"magazine issues: {c['magazine_issues']}", f"books and volumes: {c['books_and_volumes']}",
         f"not complete, by the day they were read: {c['by_day_read']}", f"not complete, by magazine: {c['by_magazine']}"]
    for cls in NOT_COMPLETE:
        rows = sorted(((i, r) for i, r in doc["items"].items() if r["status"] == cls), key=lambda x: (-x[1]["empty"], x[0]))
        L.append(f"{cls}: {len(rows)}" + ("; the first: " + "; ".join(f"{i} {r['empty']}/{r['pages']} run {r['longest_run']} ratio {r['ratio']}" for i, r in rows[:6]) if rows else ""))
    return "\n".join(L)


def selftest():
    root = tempfile.mkdtemp(prefix="ocr-coverage-")
    try:
        def put(rel, obj):
            p = os.path.join(root, rel)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w", encoding="utf-8") as f:
                f.write(obj if isinstance(obj, str) else json.dumps(obj))

        from PIL import Image

        def issue(iid, empties, n=20, ia=None, per_page=400, black=(), small=()):
            for k in range(1, n + 1):
                e = k in empties
                if k in black or k == 1:
                    os.makedirs(os.path.join(root, "data", "pages", iid), exist_ok=True)
                    Image.new("L", (300, 440), 1 if k in black else 230).save(os.path.join(root, "data", "pages", iid, f"page_{k:04d}.jpg"), "JPEG")
                put(f"data/layout/{iid}/page_{k:04d}.json", {"page": k, "width": 41.0 if k in small else 1480.0, "height": 60.0 if k in small else 2200.0, "regions": [] if e else [{"label": "Text", "text": "x" * 300}]})
                put(f"data/text/{iid}/routeA/page_{k:04d}.txt", "" if e else "x" * per_page)
            put(f"data/corpus/state/{iid}.json", {"id": iid, "stages": {"downloaded": {"files": {"djvu_txt": {"bytes": ia}} if ia else {}},
                                                                     "read": {"ts": "2026-10-06T05:27:22", "pages": n, "seconds": 11.5}}})
        put("config/corpus_issues.json", {"issues": [{"id": i, "magazine": "M", "cover_date": "1930-01"} for i in ("a_ok", "b_unread", "c_gap", "d_thin", "e_card", "f_aside", "g_nolayout")]})
        put("config/corpus_set_aside.json", {"issues": [{"id": "f_aside"}]})
        put("config/corpus_kinds.json", {"kinds": {"d_thin": {"kind": "book"}}})
        issue("a_ok", {2, 19}, ia=8000, small={2, 3})         # two blank leaves, one of them a thumbnail (page 3 has text: not counted)
        issue("b_unread", set(range(2, 21)), ia=8000, black=set(range(2, 20)))
        issue("c_gap", set(range(5, 14)), ia=4000)            # nine in a row
        issue("d_thin", {3}, ia=40000)                        # pages are read, the text is a fifth of the archive's
        issue("e_card", {1, 2, 3}, n=4)
        doc = build(root, workers=1)
        it = doc["items"]
        assert [it[i]["status"] for i in ("a_ok", "b_unread", "c_gap", "d_thin", "e_card", "g_nolayout")] == ["complete", "recognition_failed", "recognition_incomplete", "low_text_yield", "complete", "not_processed"], it
        assert it["b_unread"]["black"] == 18 and it["a_ok"]["black"] == 0 and black_pages(root, "b_unread") == list(range(2, 20)) and doc["counts"]["black_pages"] == 18
        assert it["a_ok"]["small"] == 1 and it["b_unread"]["small"] == 0 and doc["counts"]["small_pages"] == 1 and doc["counts"]["items_with_small_pages"] == ["a_ok"]
        assert "f_aside" not in it and it["b_unread"]["empty"] == 19 and it["c_gap"]["longest_run"] == 9 and it["d_thin"]["ratio"] == 0.19
        assert doc["counts"]["magazine_issues"] == {"complete": 2, "not_processed": 1, "recognition_failed": 1, "recognition_incomplete": 1} and doc["counts"]["books_and_volumes"] == {"low_text_yield": 1}
        assert doc["counts"]["by_day_read"] == {"2026-10-06": 3} and it["b_unread"]["seconds_per_page"] == 0.575
        p = write(root, doc)
        rows = list(csv.DictReader(open(p[:-5] + ".csv", encoding="utf-8")))
        assert [r["id"] for r in rows] == ["a_ok", "d_thin", "g_nolayout", "b_unread", "c_gap"] and "thumbnails, not pages (under 300 px): 1 in 1 items: a_ok" in summary(doc) and "recognition_failed: 1" in summary(doc)
        assert build(root, workers=2)["items"] == it
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("selftest ok")
    return True


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--workers", type=int, default=12)
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        sys.exit(0 if selftest() else 1)
    if not os.path.exists(os.path.join(ROOT, "config", "corpus_issues.json")):
        sys.exit("STOP: config/corpus_issues.json is not here: the corpus list and its data are on the server")
    doc = build(ROOT, a.workers)
    p = write(ROOT, doc)
    print(summary(doc))
    print("written:", os.path.relpath(p, ROOT), "and", os.path.relpath(p[:-5] + ".csv", ROOT))


if __name__ == "__main__":
    main()
