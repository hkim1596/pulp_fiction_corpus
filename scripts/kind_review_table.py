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

Since site v0.31.0 (30 November 2026, evening) three things are different. (1) The narrative reading takes up to
eight samples of 150 words spread over the text instead of three, and **the line between narrative and not is no longer
the fixed 12**: on the first table real stories read as features scored 6 to 11 (Astounding Stories of Super Science,
1930: "Phantoms of Reality" 8.2, "The Beetle Horde" 9.1) and a whole novel 6.7 to 6.9, so the screen missed what it was
made to find. The line is now set from the corpus: the score below which only a tenth of the story records of 800
words or more fall (their deciles are written into the table). (2) Every kept feature carries its record id and, for
the reading sample, the head and the middle of its text. (3) Two seeded samples of long features are drawn from the
listed issues (seed 20261130): A, the development sample, read on /review/corpus; B, kept unread for the check of a
remedy (design, section 3.6, steps 3 and 6) — B's text is not written into the table.

Since site v0.32.0 (3 December 2026) the table also carries **the check of a remedy** (design, section 3.6, step 6).
Sujin Kang read sample A (200 long features of the listed issues): 106 are stories, and by words 89% — what is
mistyped is the long pieces. The remedy the sample supports is the rule of retype_candidate() below: a feature of
5,000 words or more whose text reads as narrative, not a department by flag or by its title, is a story (on sample A:
76 taken, 73 stories, 2 true stories, 1 article). That figure is from the sample the rule was read off, so the table
draws **two validation samples of what the rule would retype, from features nobody has read** (seed 20261203, 100
each): "listed" — the listed issues, sample A left out — and "elsewhere" — every other magazine issue of the corpus,
where no sample was ever drawn. They are read on /review/corpus; nothing is retyped by this script. The table also
lists the ids of the whole selection, so that the page does not count clicks on items that are not in the corpus.

Written to data/corpus/p52-2026-10-16/kind_review.json. Read-only for everything else.

    python3 scripts/kind_review_table.py [--workers 12]
    python3 scripts/kind_review_table.py --selftest
"""
import argparse
import hashlib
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
NARRATIVE = 12.0          # narrative_score per hundred words: the line of the first table; main() sets it from the corpus
SAMPLE_SEED = 20261130
SAMPLE_N = 200            # features in each of the samples A and B
KEEP_FEATURES = 12
RETYPE_WORDS = 5000       # the remedy under check: a narrative feature of this length or more is a story
VALIDATION_SEED = 20261203
VALIDATION_N = 100
# a title that names a department: such a piece stays a feature whatever its text reads like
DEPARTMENT_TITLE_RE = re.compile(
    r"\b(editorial|editor'?s?|department|letters?|readers?|camp-?fire|discussions?|meet the authors?|contents|quiz|puzzles?|"
    r"questions?|answers|column|club|corner|mail ?bag|forecast|coming|next (?:issue|month)|vizigraph|ether vibrates|"
    r"thrills in science|interesting people|numerology|hodge podge)\b", re.I)


def narrative_per100(text):
    """The narrative score per hundred words over samples of the text: the whole text to 450 words, else windows of 150
    words spread evenly from head to tail — three to 1,200 words, up to eight for the longest."""
    ws = (text or "").split()
    if len(ws) < 60:
        return 0.0
    if len(ws) <= 450:
        parts = [ws]
    else:
        k = min(8, max(3, len(ws) // 400))
        step = (len(ws) - 150) / (k - 1)
        parts = [ws[int(i * step):int(i * step) + 150] for i in range(k)]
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
    feats, story_scores = [], []
    for r in doc.get("articles", []):
        t = r.get("type") or "other"
        text = r.get("text") or ""
        ws = text.split()
        n = len(ws)
        words[t] += n
        counts[t] += 1
        if t == "story" and n >= LONG_FEATURE:
            story_scores.append(narrative_per100(text))
        if t == "feature" and n >= LONG_FEATURE:
            mid = n // 2
            feats.append({"aid": r.get("article_id"), "title": (r.get("title") or "")[:90], "author": (r.get("author") or "")[:50], "words": n,
                          "narrative": narrative_per100(text), "department": bool(r.get("department")),
                          "in_contents": bool(r.get("toc")), "page": (r.get("pages") or [None])[0],
                          "flags": [f[:120] for f in (r.get("flags") or []) if f.startswith("typed ")][:2],
                          "head": " ".join(ws[:60]), "mid": " ".join(ws[mid:mid + 45])})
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
    return {"_long": [(f["words"], f["narrative"], f["department"]) for f in feats], "_story_scores": story_scores, "id": iid, "magazine": magazine, "year": year, "words": total, "stories": counts.get("story", 0),
            "story_share": round(words.get("story", 0) / total, 3),
            "feature_share": round(words.get("feature", 0) / total, 3),
            "ad_share": round((words.get("ad", 0) + words.get("house", 0)) / total, 3),
            "narrative_feature_share": round(narr / total, 3),
            "backend": (doc.get("backend") or "?").replace("rules_v", ""), "postprocessed": bool(doc.get("paratext_postprocess")),
            "toc_page": toc_page, "toc_entries": toc_entries, "toc_stories": toc_story,
            "long_features": len(feats), "features": feats[:KEEP_FEATURES]}


def calibrate(rows, share=0.10):
    """(the line, the deciles): the narrative score below which only `share` of the long story records fall."""
    v = sorted(x for r in rows for x in r.get("_story_scores", []))
    if len(v) < 50:
        return NARRATIVE, []
    dec = [round(v[min(len(v) - 1, int(len(v) * q / 10))], 1) for q in range(1, 10)]
    return round(v[int(len(v) * share)], 1), dec


def finalize(rows, line):
    """The narrative-feature share of every issue with the calibrated line; the working fields dropped."""
    for r in rows:
        long = r.pop("_long", None)
        r.pop("_story_scores", None)
        if long is not None and r["words"]:
            r["narrative_feature_share"] = round(sum(w for w, s, dept in long if s >= line and not dept) / r["words"], 3)
    return rows


def retype_candidate(f, line, words=RETYPE_WORDS):
    """The remedy under check: is this long feature a story by the rule? (Nothing is retyped here.)"""
    return (f["words"] >= words and f["narrative"] >= line and not f.get("department")
            and not DEPARTMENT_TITLE_RE.search(f.get("title") or ""))


def validation(rows, titles, line, n=VALIDATION_N, seed=VALIDATION_SEED):
    """Two samples of what the rule would retype, with the text to read: from the listed issues (sample A left out) and
    from the other issues. Call it before draw_samples() takes the text out of the features. -> (doc, counts)"""
    listed = {r["id"] for t in titles for r in t["rows"]}

    def cands(where):
        out = []
        for r in rows:
            if (r["id"] in listed) != where:
                continue
            for f in r.get("features", []):
                if f.get("aid") and retype_candidate(f, line):
                    out.append((hashlib.sha1(f"{seed}|{r['id']}|{f['aid']}".encode()).hexdigest(), r, f))
        return sorted(out, key=lambda x: (x[0], x[1]["id"]))

    def item(r, f):
        return {"id": r["id"], "magazine": r["magazine"], "year": r["year"], "backend": r["backend"], "story_share": r["story_share"],
                "stories": r["stories"], "feature": {k: f.get(k) for k in ("aid", "title", "author", "words", "narrative", "in_contents", "page", "head", "mid")}}
    a, b = cands(True), cands(False)
    texts = {(r["id"], f["aid"]): (f.get("head"), f.get("mid")) for _, r, f in a}
    counts = {"words": RETYPE_WORDS, "line": line,
              "listed": {"records": len(a), "words": sum(f["words"] for _, _, f in a), "issues": len({r["id"] for _, r, _ in a})},
              "elsewhere": {"records": len(b), "words": sum(f["words"] for _, _, f in b), "issues": len({r["id"] for _, r, _ in b})}}
    return {"seed": seed, "listed_pool": [(r, f) for _, r, f in a], "elsewhere": [item(r, f) for _, r, f in b[:n]], "_item": item, "n": n,
            "_texts": texts}, counts


def finish_validation(V):
    """After draw_samples(): the listed sample is the first n candidates that are not in sample A."""
    item, n, texts = V.pop("_item"), V.pop("n"), V.pop("_texts")
    out = []
    for r, f in V.pop("listed_pool"):
        if f.get("sample") == "A":
            continue
        it = item(r, f)
        it["feature"]["head"], it["feature"]["mid"] = texts[(r["id"], f["aid"])]
        out.append(it)
    V["listed"] = out[:n]
    return V


def draw_samples(titles, n=SAMPLE_N, seed=SAMPLE_SEED):
    """Two seeded samples of the kept long features of the listed issues: A to be read, B kept unread (its text is
    taken out of the table). The order is a hash of seed, issue and record, so a table written again draws the same."""
    fs = [(hashlib.sha1(f"{seed}|{r['id']}|{f.get('aid')}".encode()).hexdigest(), r["id"], f) for t in titles for r in t["rows"]
          for f in r.get("features", []) if f.get("aid") and not f.get("department")]
    fs.sort(key=lambda x: (x[0], x[1]))
    for k, (_, _, f) in enumerate(fs):
        f["sample"] = "A" if k < n else "B" if k < 2 * n else None
    for _, _, f in fs:
        if f["sample"] != "A":
            f.pop("head", None)
            f.pop("mid", None)
    for t in titles:
        for r in t["rows"]:
            for f in r.get("features", []):
                if "sample" not in f:
                    f["sample"] = None
                    f.pop("head", None)
                    f.pop("mid", None)
    return {"seed": seed, "A": sum(1 for x in fs[:n]), "B": sum(1 for x in fs[n:2 * n]), "features": len(fs)}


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
    line, deciles = calibrate(rows)
    finalize(rows, line)
    titles = build(rows)
    V, retype = validation(rows, titles, line)
    sample = draw_samples(titles)
    finish_validation(V)
    doc = {"written": time.strftime("%Y-%m-%dT%H:%M:%S"), "script": "scripts/kind_review_table.py",
           "magazine_issues": len(rows), "titles_all": len({r["magazine"] or r["id"] for r in rows}),
           "titles_listed": len(titles), "issues_listed": sum(len(t["rows"]) for t in titles),
           "by_suggestion": dict(Counter(t["suggestion"] for t in titles if t["show"] == "title")),
           "issues_under_0.35": sum(1 for r in rows if r["story_share"] < 0.35),
           "narrative_feature_words": sum(int(r["words"] * r["narrative_feature_share"]) for r in rows),
           "long_feature": LONG_FEATURE, "narrative_threshold": line, "story_score_deciles": deciles, "sample": sample,
           "retype_rule": retype, "validation": V, "selection": sorted(i["id"] for i in corpus_config().get("issues", [])), "titles": titles}
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    tmp = a.out + ".tmp"
    json.dump(doc, open(tmp, "w", encoding="utf-8"), ensure_ascii=False)
    os.replace(tmp, a.out)
    print(json.dumps({k: v for k, v in doc.items() if k not in ("titles", "validation", "selection")}))
    print(f"validation samples: listed {len(V['listed'])}, elsewhere {len(V['elsewhere'])} (seed {V['seed']})")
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
        put("sf1", [{"article_id": "sf1_a001", "type": "feature", "title": "The Star Road", "text": story, "pages": [5]}, {"type": "ad", "text": "Send no money " * 50}],
            toc=[{"type": "feature", "title": "The Star Road"}])
        put("boat1", [{"article_id": "boat1_a001", "type": "feature", "title": "Choosing a Propeller", "text": article, "pages": [9]}, {"type": "ad", "text": "Write today " * 80}])
        put("pulp1", [{"type": "story", "title": "A", "text": story}, {"type": "feature", "title": "B", "text": article[:900]}])
        rows = [read_issue((i, m, 1930, d)) for i, m in (("sf1", "Science Stories"), ("boat1", "Motor Boating"), ("pulp1", "Argosy"))]
        assert rows[2]["_story_scores"] and calibrate(rows)[0] == NARRATIVE          # too few stories to move the line
        many = [dict(rows[2], _story_scores=[float(x) for x in range(5, 105)])]
        assert calibrate(many)[0] == 15.0 and len(calibrate(many)[1]) == 9, calibrate(many)
        finalize(rows, NARRATIVE)
        assert "_long" not in rows[0] and rows[0]["features"][0]["head"].startswith("He rode into the valley")
        assert rows[0]["story_share"] == 0 and rows[0]["narrative_feature_share"] > 0.8 and rows[0]["toc_page"] == 3, rows[0]
        assert rows[1]["narrative_feature_share"] == 0 and rows[1]["features"][0]["narrative"] < NARRATIVE, rows[1]
        titles = build(rows)
        got = {t["title"]: t["suggestion"] for t in titles}
        assert got == {"Science Stories": "assembly", "Motor Boating": "not fiction?"}, got       # Argosy is not listed
        assert suggest(0.30, 0.10) == "mixed"
        s1 = draw_samples(titles, n=1)
        fa = [f for t in titles for r in t["rows"] for f in r["features"]]
        assert s1 == {"seed": SAMPLE_SEED, "A": 1, "B": 1, "features": 2} and sorted(f["sample"] for f in fa) == ["A", "B"]
        assert [("head" in f) for f in fa if f["sample"] == "B"] == [False] and [("head" in f) for f in fa if f["sample"] == "A"] == [True]
        assert narrative_per100(story * 3) >= NARRATIVE                               # eight windows over a long text
        long_story = story * 8                                                       # some 9,000 words
        put("sf2", [{"article_id": "sf2_a001", "type": "feature", "title": "The Long Road", "text": long_story, "pages": [5]},
                    {"article_id": "sf2_a002", "type": "feature", "title": "The Reader Speaks", "text": long_story, "pages": [90]}])
        put("pulp2", [{"type": "story", "title": "A", "text": long_story * 3}, {"article_id": "pulp2_a002", "type": "feature", "title": "Men of the Sea", "text": long_story, "pages": [70]},
                      {"article_id": "pulp2_a003", "type": "feature", "title": "Propellers", "text": article * 6, "pages": [80]}])
        rows += [finalize([read_issue((i, m, 1930, d))], NARRATIVE)[0] for i, m in (("sf2", "Science Stories"), ("pulp2", "Argosy"))]
        f = rows[3]["features"]
        assert [retype_candidate(x, NARRATIVE) for x in f] == [True, False] and not retype_candidate(rows[0]["features"][0], NARRATIVE)   # a department title; too short
        titles = build(rows)
        V, counts = validation(rows, titles, NARRATIVE, n=5)
        draw_samples(titles, n=0)
        finish_validation(V)
        assert [x["feature"]["aid"] for x in V["listed"]] == ["sf2_a001"] and V["listed"][0]["feature"]["head"].startswith("He rode"), V["listed"]
        assert [x["feature"]["aid"] for x in V["elsewhere"]] == ["pulp2_a002"] and V["elsewhere"][0]["magazine"] == "Argosy"       # Argosy is not listed
        assert counts["listed"]["records"] == 1 and counts["elsewhere"]["records"] == 1 and "_item" not in V
    print("selftest ok")
    return True


if __name__ == "__main__":
    main()
