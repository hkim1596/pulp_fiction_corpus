#!/usr/bin/env python3
"""The table behind the fiction-magazine review (/review/fiction, site v0.30.0; 30 November 2026).

Two different things make an issue's share of story words low, and the review must not confuse them:

  (a) the item is not a fiction magazine — a hobby, health or general magazine, a humour sheet, a true-crime or film
      magazine, a study, a fanzine: a decision about the item's kind, Sujin Kang's to make;
  (b) the item is a fiction magazine and the assembly read its stories as features — a fault of the assembly, to be
      diagnosed and repaired, never a reason to set the item aside.

For every active item of kind "magazine" this script reads the assembled candidate (data/assembly_v2/rules/<id>/
articles.json) and its analysis (analysis.json) and writes, per issue: the words by record type and the story share;
the rules version that assembled it and whether the paratext post-process touched it; whether a contents page was
found and how many of its entries are stories; and the long features (800 words or more) with a narrative reading of
their text (pipeline/s08_assemble_rules.narrative_score per hundred words over three samples of the text: 12 or more
reads as narrative prose) — their words are the issue's "narrative feature" words, the measure of (b). Per title the
issues are summed. A title is listed for the review when its story share is under --listed-share (0.50), or any of its
issues is under --issue-share (0.35); the others are fiction magazines by their figures and are not shown.

Each title gets a suggestion, which is only a way to sort the page: "assembly" when the narrative features would lift
the story share over 0.50 (class b); "not fiction?" when the story share and the narrative features together stay
under 0.35 (class a); "mixed" otherwise.

Written to data/corpus/p52-2026-10-16/kind_review.json. Read-only for everything else.

    python3 scripts/kind_review_table.py [--workers 12]
    python3 scripts/kind_review_table.py --selftest
"""
import argparse
import json
import os
import re
import sys
import time
from collections import Counter, defaultdict
from multiprocessing import Pool

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
import s08_assemble_rules as S  # noqa: E402

OUT = os.path.join(ROOT, "data", "corpus", "p52-2026-10-16", "kind_review.json")
TYPES = ("story", "feature", "letters", "poem", "ad", "house", "toc")
LONG_FEATURE = 800
NARRATIVE = 12.0          # narrative_score per hundred words


def narrative_per100(text):
    """The narrative score per hundred words over three samples of the text (head, middle, tail; 150 words each)."""
    ws = (text or "").split()
    if len(ws) < 60:
        return 0.0
    if len(ws) <= 450:
        parts = [ws]
    else:
        mid = len(ws) // 2
        parts = [ws[:150], ws[mid - 75:mid + 75], ws[-150:]]
    scores = []
    for p in parts:
        t = " ".join(p)
        scores.append(_score(t, len(p)))
    return round(sum(scores) / len(scores), 1)


def _score(t, n):
    """narrative_score caps the third person and the past tense at six each (it was written for boxes of a few dozen
    words); for a 150-word sample the uncapped counts are used: said-verbs three, the third person and the past tense
    one each, per hundred words."""
    said = len(S.SAID_RE.findall(t))
    third = len(S.THIRD_RE.findall(t))
    past = len(S.PAST_RE.findall(t))
    return (3 * said + third + past) * 100.0 / max(n, 1)


def read_issue(args):
    iid, magazine, year, root = args
    p = os.path.join(root, "data", "assembly_v2", "rules", iid, "articles.json")
    try:
        doc = json.load(open(p, encoding="utf-8"))
    except (OSError, ValueError):
        return None
    words, counts = Counter(), Counter()
    feats = []
    for r in doc.get("articles", []):
        t = r.get("type") or "other"
        n = len((r.get("text") or "").split())
        words[t] += n
        counts[t] += 1
        if t == "feature" and n >= LONG_FEATURE:
            feats.append({"title": (r.get("title") or "")[:90], "author": (r.get("author") or "")[:50], "words": n,
                          "narrative": narrative_per100(r.get("text")), "department": bool(r.get("department")),
                          "in_contents": bool(r.get("toc")), "page": (r.get("pages") or [None])[0],
                          "flags": [f[:120] for f in (r.get("flags") or []) if f.startswith("typed ")][:2]})
    total = sum(words.values())
    if not total:
        return None
    toc_page, toc_entries, toc_story = None, 0, 0
    try:
        an = json.load(open(os.path.join(root, "data", "assembly_v2", "rules", iid, "analysis.json"), encoding="utf-8"))
        toc_page = an.get("toc_page")
        toc = an.get("toc") or []
        toc_entries = len(toc)
        toc_story = sum(1 for e in toc if e.get("type") in ("story", "serial_part"))
    except (OSError, ValueError):
        pass
    feats.sort(key=lambda f: -f["words"])
    narr = sum(f["words"] for f in feats if f["narrative"] >= NARRATIVE and not f["department"])
    return {"id": iid, "magazine": magazine, "year": year, "words": total, "stories": counts.get("story", 0),
            "story_share": round(words.get("story", 0) / total, 3),
            "feature_share": round(words.get("feature", 0) / total, 3),
            "ad_share": round((words.get("ad", 0) + words.get("house", 0)) / total, 3),
            "narrative_feature_share": round(narr / total, 3),
            "backend": (doc.get("backend") or "?").replace("rules_v", ""), "postprocessed": bool(doc.get("paratext_postprocess")),
            "toc_page": toc_page, "toc_entries": toc_entries, "toc_stories": toc_story,
            "long_features": len(feats), "features": feats[:6]}


def suggest(story_share, narrative_share):
    if story_share + narrative_share >= 0.50 and narrative_share >= 0.15:
        return "assembly"
    if story_share + narrative_share < 0.35:
        return "not fiction?"
    return "mixed"


def build(issue_rows, listed_share=0.50, issue_share=0.35):
    """issue_rows -> the table: the titles listed for the review, each with its issues."""
    by = defaultdict(list)
    for r in issue_rows:
        by[r["magazine"] or r["id"]].append(r)
    titles = []
    for name, rs in by.items():
        tw = sum(r["words"] for r in rs)
        ss = sum(r["words"] * r["story_share"] for r in rs) / tw
        ns = sum(r["words"] * r["narrative_feature_share"] for r in rs) / tw
        low = [r for r in rs if r["story_share"] < issue_share]
        if ss >= listed_share and not low:
            continue
        ys = [r["year"] for r in rs if r["year"]]
        rs.sort(key=lambda r: (r["year"] or 0, r["id"]))
        titles.append({"title": name, "issues": len(rs), "years": f"{min(ys)}–{max(ys)}" if ys else "", "words": tw,
                       "story_share": round(ss, 3), "narrative_feature_share": round(ns, 3),
                       "feature_share": round(sum(r["words"] * r["feature_share"] for r in rs) / tw, 3),
                       "ad_share": round(sum(r["words"] * r["ad_share"] for r in rs) / tw, 3),
                       "low_issues": len(low), "no_contents_page": sum(1 for r in rs if not r["toc_page"]),
                       "backends": dict(Counter(r["backend"] for r in rs)),
                       "suggestion": suggest(ss, ns),
                       # a title that is a fiction magazine by its figures, with single issues under the line: only
                       # those issues are shown for a decision
                       "show": "low issues" if ss >= listed_share else "title",
                       "rows": rs if ss < listed_share else low})
    titles.sort(key=lambda t: (t["show"] != "title", t["story_share"], t["title"]))
    return titles


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=12)
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        sys.exit(0 if selftest() else 1)
    from corpus_lib import corpus_config, magazine_issues
    issues = magazine_issues(corpus_config().get("issues", []))

    def year(i):
        m = re.match(r"(\d{4})", str(i.get("cover_date") or i.get("date") or ""))
        return int(m.group(1)) if m else None
    jobs = [(i["id"], i.get("magazine"), year(i), ROOT) for i in issues]
    with Pool(a.workers) as pool:
        rows = [r for r in pool.imap_unordered(read_issue, jobs, chunksize=16) if r]
    titles = build(rows)
    doc = {"written": time.strftime("%Y-%m-%dT%H:%M:%S"), "script": "scripts/kind_review_table.py",
           "magazine_issues": len(rows), "titles_all": len({r["magazine"] or r["id"] for r in rows}),
           "titles_listed": len(titles), "issues_listed": sum(len(t["rows"]) for t in titles),
           "by_suggestion": dict(Counter(t["suggestion"] for t in titles if t["show"] == "title")),
           "issues_under_0.35": sum(1 for r in rows if r["story_share"] < 0.35),
           "narrative_feature_words": sum(int(r["words"] * r["narrative_feature_share"]) for r in rows),
           "long_feature": LONG_FEATURE, "narrative_threshold": NARRATIVE, "titles": titles}
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    tmp = a.out + ".tmp"
    json.dump(doc, open(tmp, "w", encoding="utf-8"), ensure_ascii=False)
    os.replace(tmp, a.out)
    print(json.dumps({k: v for k, v in doc.items() if k != "titles"}))
    print(f"written {os.path.relpath(a.out, ROOT)}")


def selftest():
    import tempfile
    story = ("He rode into the valley at dusk and she watched him from the porch. \"You came back,\" she said. He nodded and "
             "said nothing; they had waited a long time and the men were tired. ") * 40
    article = ("The modern outboard motor is built in four sizes and the prices run from sixty to two hundred dollars. Owners "
               "who want speed should choose the larger propeller, and the makers supply a chart of sizes on request. ") * 40
    assert narrative_per100(story) >= NARRATIVE > narrative_per100(article), (narrative_per100(story), narrative_per100(article))
    with tempfile.TemporaryDirectory() as d:
        def put(iid, recs, toc=None):
            p = os.path.join(d, "data", "assembly_v2", "rules", iid)
            os.makedirs(p)
            json.dump({"backend": "rules_v2.15", "articles": recs}, open(os.path.join(p, "articles.json"), "w"))
            json.dump({"toc_page": 3 if toc else None, "toc": toc or []}, open(os.path.join(p, "analysis.json"), "w"))
        put("sf1", [{"type": "feature", "title": "The Star Road", "text": story, "pages": [5]}, {"type": "ad", "text": "Send no money " * 50}],
            toc=[{"type": "feature", "title": "The Star Road"}])
        put("boat1", [{"type": "feature", "title": "Choosing a Propeller", "text": article, "pages": [9]}, {"type": "ad", "text": "Write today " * 80}])
        put("pulp1", [{"type": "story", "title": "A", "text": story}, {"type": "feature", "title": "B", "text": article[:900]}])
        rows = [read_issue((i, m, 1930, d)) for i, m in (("sf1", "Science Stories"), ("boat1", "Motor Boating"), ("pulp1", "Argosy"))]
        assert rows[0]["story_share"] == 0 and rows[0]["narrative_feature_share"] > 0.8 and rows[0]["toc_page"] == 3, rows[0]
        assert rows[1]["narrative_feature_share"] == 0 and rows[1]["features"][0]["narrative"] < NARRATIVE, rows[1]
        titles = build(rows)
        got = {t["title"]: t["suggestion"] for t in titles}
        assert got == {"Science Stories": "assembly", "Motor Boating": "not fiction?"}, got       # Argosy is not listed
        assert suggest(0.30, 0.10) == "mixed"
    print("selftest ok")
    return True


if __name__ == "__main__":
    main()
