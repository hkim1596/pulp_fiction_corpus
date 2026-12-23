#!/usr/bin/env python3
"""Issues the corpus holds twice, found from the issues' own text (23 December 2026).

Why. The duplicate items of October were found from pairs of story records with long matches in the dry run of
15 October (scripts/duplicate_items.py, resolved by scripts/resolve_duplicates.py). That search cannot see an issue
without a story record, and it never saw text that was read after the dry run (the issues read anew in December).
On 23 December five pairs of magazine issues in the candidate 1.0rc-2026-12-23b were found to be the same issue
scanned twice — two of them issues without a story record, four of them with one undated scan. This script makes
the check complete and independent of the reuse stages: it compares issues as wholes and nothing smaller.

What it does. For every magazine issue in the corpus (kind magazine, not set aside) it reads the issue's export
(data/export/corpus/<id>.jsonl), leaves out the records typed ad, house and toc, and cuts the rest into runs of
--k words. One run in --mod (by its hash) is kept as the issue's sketch. Two issues are candidates when the share of
the smaller sketch found in the other is --estimate or more; for the candidates the full sets of runs are compared.
A pair is kept when at least --share of the smaller issue's runs are in the other. An issue with fewer than about
2,000 words outside advertisements, house matter and contents pages has too small a sketch and is not compared.

The classes of a pair (the letters are those of scripts/resolve_duplicates.py):

  B  the same issue scanned twice: each issue holds at least --whole of the other's runs and the dates do not
     contradict each other, however the archive spells the magazine's name (Astounding / Astounding Science
     Fiction, Unknown / Unknown Worlds) — one scan is kept (the order of resolve_duplicates: the frozen verification
     sample, records verified or modified by people, more stories, more pages, a fuller date, a cover, the first
     id), the other is to be set aside as "duplicate scan of an issue in the corpus";
  A  the same contents, one of the two a British, Canadian or Australian edition by its name — the edition is to be
     set aside as "another edition of an issue in the corpus" (decision D-5 of 4 November 2026);
  C  the same contents under two dates of one magazine that cannot both be right — for a reader;
  T  the same contents under two magazine names and two dates — for a reader;
  P  one issue is a part of the other (the smaller is inside the larger and is under half its length) — for a
     reader (an excerpt of a magazine is an existing class);
  E  a partial overlap — a reprint issue, serial matter or the like. Nothing is done with these and the report gives
     their number only: what issues share short of being the same issue is the subject of the registered study and
     is not looked at before the protocol is accepted.

Nothing is changed by --plan. --apply adds to config/corpus_set_aside.json only the decisions of the plan whose ids
are in the confirmed list (a JSON list of ids, written after the plan has been read), and stops when a confirmed id
is not a decision of the plan. An item of the frozen verification sample is never set aside here; it is listed.
A pair of class C, T or P is resolved only by a reader: --by-hand names a JSON list of {id, duplicate_of, class,
reason}; each entry must be a pair of the plan with one of those classes and one of the three set-aside classes
(duplicate scan, another edition, excerpt of a magazine), or nothing is written.

    python3 scripts/issue_duplicates.py --plan [--workers 12] [--out-dir DIR]
    python3 scripts/issue_duplicates.py --apply --plan-file DIR/plan.json --confirmed ids.json --decided-by "Sujin Kang" [--decided 2026-12-23]
    python3 scripts/issue_duplicates.py --selftest

--plan writes <out-dir>/plan.json (every kept pair with its class and figures, the decisions, the lists for a reader)
and <out-dir>/report.md. Default out-dir: data/corpus/p52-2026-10-16/issue_duplicates.
"""
import argparse
import itertools
import json
import os
import re
import sys
import time
import zlib
from collections import Counter, defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import resolve_duplicates as RD  # noqa: E402  (the classes' names, the dates' relation, the keep order)

EXPORT_DIR = os.path.join(ROOT, "data", "export", "corpus")
OUT_DIR = os.path.join(ROOT, "data", "corpus", "p52-2026-10-16", "issue_duplicates")
SET_ASIDE = os.path.join(ROOT, "config", "corpus_set_aside.json")
PARATEXT_TYPES = {"ad", "house", "toc"}
WORD = re.compile(r"[a-z']+")
NAME_NOISE = re.compile(r"\b(the|magazine|mag|british|canadian|australian|edition|ed|uk|[a-z]*\d[a-z0-9]*|jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)\b")
SOURCE = "scripts/issue_duplicates.py"


def run_hashes(path, k=6):
    """The hashes of every run of k words in the issue's records that are not advertisements, house matter or a
    contents page. A run does not cross from one record into the next."""
    out = set()
    n_words = 0
    with open(path, encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            rec = json.loads(line)
            if rec.get("type") in PARATEXT_TYPES:
                continue
            w = WORD.findall((rec.get("text") or "").lower())
            n_words += len(w)
            for i in range(len(w) - k + 1):
                out.add(zlib.crc32(" ".join(w[i:i + k]).encode("utf-8")))
    return out, n_words


def _sketch(args):
    iid, path, k, mod = args
    if not os.path.exists(path):
        return iid, None, 0, 0
    runs, n_words = run_hashes(path, k)
    return iid, sorted(h for h in runs if h % mod == 0), len(runs), n_words


def sketches(ids, export_dir, k, mod, workers):
    jobs = [(i, os.path.join(export_dir, f"{i}.jsonl"), k, mod) for i in ids]
    if workers > 1:
        import multiprocessing
        with multiprocessing.Pool(workers) as pool:
            return pool.map(_sketch, jobs, chunksize=16)
    return [_sketch(j) for j in jobs]


def candidates(sk, estimate=0.3, min_size=30, max_df=40):
    """Pairs of issues whose sketches share at least `estimate` of the smaller one. A sampled run found in more than
    max_df issues (a formula of the house, a much-reprinted line) joins nobody."""
    index = defaultdict(list)
    for n, (_, hs, _, _) in enumerate(sk):
        for h in hs or ():
            index[h].append(n)
    shared = Counter()
    for lst in index.values():
        if 2 <= len(lst) <= max_df:
            for a, b in itertools.combinations(lst, 2):
                shared[(a, b)] += 1
    out = []
    for (a, b), c in shared.items():
        m = min(len(sk[a][1]), len(sk[b][1]))
        if m >= min_size and c / m >= estimate:
            out.append((a, b))
    return sorted(out)


def norm_name(name):
    s = re.sub(r"[^a-z0-9]+", " ", (name or "").lower())
    return " ".join(NAME_NOISE.sub(" ", s).split())


def classify(p, whole=0.9):
    """The class of one kept pair and the reason, from the shares, the names and the dates."""
    both_whole = p["share_of_a"] >= whole and p["share_of_b"] >= whole
    ea, eb = bool(RD.EDITION.search(p.get("magazine_a") or "")), bool(RD.EDITION.search(p.get("magazine_b") or ""))
    same_name = norm_name(p.get("magazine_a")) == norm_name(p.get("magazine_b"))
    rel = RD.date_relation(p.get("date_a"), p.get("date_b"))
    if both_whole:
        if ea != eb:
            return "A", "the same contents; one item's magazine name says British, Canadian or Australian edition"
        if rel != "different":
            return "B", f"the same issue scanned twice (dates {rel}" + ("" if same_name else "; the name spelt two ways") + ")"
        if same_name:
            return "C", f"the same contents under {p.get('date_a')} and {p.get('date_b')}"
        return "T", f"the same contents under two magazine names and two dates ({p.get('date_a')}, {p.get('date_b')})"
    small, large = sorted((p["runs_a"], p["runs_b"]))
    if max(p["share_of_a"], p["share_of_b"]) >= whole and small < 0.5 * large:
        return "P", "the smaller item's text is inside the larger one"
    return "E", "a partial overlap"


def find_pairs(issues, export_dir=EXPORT_DIR, k=6, mod=64, share=0.5, estimate=0.3, whole=0.9, workers=1, log=None):
    """issues: [{id, magazine, cover_date}]. Returns (pairs, missing): every pair with at least `share` of the smaller
    issue's runs in the other, classed; and the ids without an export."""
    meta = {i["id"]: i for i in issues}
    sk = sketches(sorted(meta), export_dir, k, mod, workers)
    missing = [iid for iid, hs, _, _ in sk if hs is None]
    cand = candidates(sk, estimate)
    if log:
        log(f"issues read {len(sk) - len(missing)} (no export {len(missing)}); candidate pairs {len(cand)}")
    cache = {}

    def runs(n):
        if n not in cache:
            if len(cache) > 40:
                cache.clear()
            cache[n] = run_hashes(os.path.join(export_dir, f"{sk[n][0]}.jsonl"), k)[0]
        return cache[n]

    pairs = []
    for a, b in cand:
        ra, rb = runs(a), runs(b)
        if not ra or not rb:
            continue
        inter = len(ra & rb)
        sa, sb = inter / len(ra), inter / len(rb)
        if max(sa, sb) < share:
            continue
        ia, ib = sk[a][0], sk[b][0]
        p = {"issue_a": ia, "issue_b": ib, "magazine_a": meta[ia].get("magazine"), "magazine_b": meta[ib].get("magazine"),
             "date_a": meta[ia].get("cover_date"), "date_b": meta[ib].get("cover_date"), "runs_a": len(ra), "runs_b": len(rb),
             "words_a": sk[a][3], "words_b": sk[b][3], "share_of_a": round(sa, 4), "share_of_b": round(sb, 4)}
        p["cls"], p["why"] = classify(p, whole)
        pairs.append(p)
    pairs.sort(key=lambda p: (p["cls"], -min(p["share_of_a"], p["share_of_b"]), p["issue_a"]))
    return pairs, missing


def plan(pairs, missing, facts=None, settings=None):
    ids = sorted({p["issue_a"] for p in pairs} | {p["issue_b"] for p in pairs})
    facts = facts if facts is not None else RD.issue_facts(ids)
    decisions = []
    for g in RD.groups_of([p for p in pairs if p["cls"] == "B"]):
        order = RD.keep_order(g, facts)
        for i in order[1:]:
            decisions.append({"id": i, "class": RD.CLASS_DUP, "duplicate_of": order[0], "cls": "B",
                              "reason": f"the same issue as {order[0]} scanned twice (the issues' whole texts compared); that scan is kept"})
    for p in pairs:
        if p["cls"] == "A":
            ed, orig = (p["issue_a"], p["issue_b"]) if RD.EDITION.search(p.get("magazine_a") or "") else (p["issue_b"], p["issue_a"])
            decisions.append({"id": ed, "class": RD.CLASS_ED, "duplicate_of": orig, "cls": "A",
                              "reason": f"a whole-issue edition of {orig} ({p.get('magazine_a')} / {p.get('magazine_b')}; the issues' whole texts compared)"})
    seen, uniq, attention = set(), [], []
    for x in decisions:
        if x["id"] in seen or x["id"] == x["duplicate_of"]:
            continue
        seen.add(x["id"])
        if facts.get(x["id"], {}).get("in_sample"):
            attention.append(dict(x, note="in the frozen verification sample: not set aside here; decide by hand"))
            continue
        uniq.append(x)
    by_class = Counter(p["cls"] for p in pairs)
    return {"generated": time.strftime("%Y-%m-%d %H:%M"), "script": SOURCE, "settings": settings or {},
            "pairs_kept": len(pairs), "by_class": dict(sorted(by_class.items())), "issues_without_export": missing,
            "decisions": uniq, "attention": attention,
            "for_a_reader": [p for p in pairs if p["cls"] in ("C", "T", "P")],
            "partial_overlaps_not_looked_at": by_class.get("E", 0),
            "pairs": pairs, "facts": {i: facts[i] for i in ids if i in facts}}


def report(p):
    L = [f"# Issues in the corpus twice — the plan of {p['generated']}", "",
         f"Pairs of magazine issues with at least {p['settings'].get('share', '')} of the smaller issue's runs of "
         f"{p['settings'].get('k', '')} words in the other: {p['pairs_kept']}. By class: "
         + (", ".join(f"{k} {v}" for k, v in p["by_class"].items()) or "none") + ".",
         f"Issues without an export, not compared: {len(p['issues_without_export'])}.",
         f"Partial overlaps (class E): {p['partial_overlaps_not_looked_at']} — counted, not listed, not looked at before acceptance.", "",
         "## To set aside (when confirmed)", "", "| set aside | class | stands for | shares | why |", "|---|---|---|---|---|"]
    share = {}
    for q in p["pairs"]:
        share[(q["issue_a"], q["issue_b"])] = share[(q["issue_b"], q["issue_a"])] = f"{q['share_of_a']:.3f} / {q['share_of_b']:.3f}"
    for x in p["decisions"]:
        L.append(f"| {x['id']} | {x['cls']} | {x['duplicate_of']} | {share.get((x['id'], x['duplicate_of']), 'through a third scan')} | {x['reason']} |")
    if p["attention"]:
        L += ["", "## In the frozen verification sample — not set aside, to decide by hand", ""]
        L += [f"- {x['id']} ({x['cls']}; stands for {x['duplicate_of']})" for x in p["attention"]]
    L += ["", "## For a reader (nothing is done with these)", "",
          "| class | issue A | issue B | magazine A / B | date A / B | words A / B | share of A / of B |", "|---|---|---|---|---|---|---|"]
    for q in p["for_a_reader"]:
        L.append(f"| {q['cls']} | {q['issue_a']} | {q['issue_b']} | {q['magazine_a']} / {q['magazine_b']} | {q['date_a']} / {q['date_b']} | "
                 f"{q['words_a']:,} / {q['words_b']:,} | {q['share_of_a']:.3f} / {q['share_of_b']:.3f} |")
    return "\n".join(L) + "\n"


def by_hand_decisions(p, entries):
    """The decisions a reader wrote for pairs of class C, T or P, checked against the plan."""
    reader = {}
    for q in p.get("for_a_reader", []):
        reader[(q["issue_a"], q["issue_b"])] = reader[(q["issue_b"], q["issue_a"])] = q["cls"]
    out = []
    for e in entries:
        if e.get("class") not in (RD.CLASS_DUP, RD.CLASS_ED, RD.CLASS_EXCERPT):
            raise ValueError(f"by hand: {e.get('id')}: not a set-aside class of this script: {e.get('class')}")
        cls = reader.get((e.get("id"), e.get("duplicate_of")))
        if not cls:
            raise ValueError(f"by hand: {e.get('id')} / {e.get('duplicate_of')} is not a pair the plan lists for a reader")
        if not (e.get("reason") or "").strip():
            raise ValueError(f"by hand: {e.get('id')}: no reason given")
        out.append({"id": e["id"], "class": e["class"], "duplicate_of": e["duplicate_of"], "cls": cls, "reason": e["reason"].strip() + " (read and decided by hand)"})
    return out


def apply(p, confirmed, decided_by, decided, path=SET_ASIDE, by_hand=()):
    """Add the plan's decisions whose ids are confirmed, and the decisions written by hand. Returns (added, already
    set aside). Raises when a confirmed id is not a decision of the plan — nothing is written then."""
    by_id = {x["id"]: x for x in p.get("decisions", [])}
    unknown = sorted(i for i in confirmed if i not in by_id)
    if unknown:
        raise ValueError(f"confirmed ids that are not decisions of the plan: {unknown[:6]}")
    hand = by_hand_decisions(p, list(by_hand))
    twice = sorted({x["id"] for x in hand} & set(confirmed))
    if twice or len({x["id"] for x in hand}) != len(hand):
        raise ValueError(f"an id is decided twice: {twice[:6]}")
    by_id = dict(by_id, **{x["id"]: x for x in hand})
    confirmed = list(confirmed) + [x["id"] for x in hand]
    d = RD._json(path, {"issues": []})
    have = {e["id"] for e in d.get("issues", [])}
    kept = {x["duplicate_of"] for i, x in by_id.items() if i in confirmed}
    clash = sorted(kept & (have | set(confirmed)))
    if clash:
        raise ValueError(f"an issue that stands for another is itself set aside or to be set aside: {clash[:6]}")
    added, skipped = [], []
    for i in sorted(confirmed):
        x = by_id[i]
        if i in have:
            skipped.append(i)
            continue
        d["issues"].append({"id": i, "class": x["class"], "reason": x["reason"], "duplicate_of": x["duplicate_of"],
                            "decided_by": decided_by, "decided": decided, "source": SOURCE})
        added.append(i)
    if added:
        d["written"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        json.dump(d, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return added, skipped


def selftest():
    import random
    import tempfile
    rnd = random.Random(20261223)
    vocab = ["w%04d" % i for i in range(3000)]
    vocab = ["".join(chr(97 + (ord(c) - 48) % 26) if c.isdigit() else c for c in v) for v in vocab]

    def text(n):
        return " ".join(rnd.choice(vocab) for _ in range(n))

    def noisy(t, every=120):
        w = t.split()
        return " ".join("x" if i % every == 7 else x for i, x in enumerate(w))

    with tempfile.TemporaryDirectory() as d:
        t1, t2, t3, ad = text(6000), text(6000), text(6000), text(1500)

        def put(iid, recs):
            with open(os.path.join(d, f"{iid}.jsonl"), "w", encoding="utf-8") as f:
                for r in recs:
                    f.write(json.dumps(r) + "\n")

        put("aa_1950_01", [{"type": "story", "text": t1}, {"type": "ad", "text": ad}])
        put("aa_undated", [{"type": "feature", "text": noisy(t1)}, {"type": "ad", "text": ad}])            # the same issue, read a little differently
        put("bb_1940_02", [{"type": "story", "text": t2}, {"type": "ad", "text": ad}])                     # another issue with the same advertisement
        put("bb_british_1940", [{"type": "story", "text": noisy(t2)}])                                     # its British edition
        put("aa_science_1950_01", [{"type": "story", "text": noisy(t1, 200)}])                              # the same issue under a longer name
        put("cc_1930_05", [{"type": "story", "text": t3}])
        put("cc_1931_07", [{"type": "story", "text": noisy(t3)}])                                          # the same contents, another date
        put("dd_1930", [{"type": "story", "text": " ".join(t3.split()[:2400])}])                           # a part of cc
        put("ee_1933", [{"type": "story", "text": " ".join(t1.split()[:3600]) + " " + text(2400)}])        # three fifths of aa and other matter
        issues = [{"id": "aa_1950_01", "magazine": "Aa Stories", "cover_date": "1950-01"}, {"id": "aa_undated", "magazine": "Aa Stories Magazine", "cover_date": None},
                  {"id": "aa_science_1950_01", "magazine": "Aa Science Stories", "cover_date": "1950"},
                  {"id": "bb_1940_02", "magazine": "Bb Tales", "cover_date": "1940-02"}, {"id": "bb_british_1940", "magazine": "Bb Tales British Ed.", "cover_date": "1940"},
                  {"id": "cc_1930_05", "magazine": "Cc", "cover_date": "1930-05"}, {"id": "cc_1931_07", "magazine": "Cc", "cover_date": "1931-07"},
                  {"id": "dd_1930", "magazine": "Dd Weekly", "cover_date": "1930"}, {"id": "ee_1933", "magazine": "Ee", "cover_date": "1933"},
                  {"id": "zz_1920", "magazine": "Zz", "cover_date": "1920"}]
        pairs, missing = find_pairs(issues, export_dir=d, workers=1)
        assert missing == ["zz_1920"], missing
        cls = {tuple(sorted((p["issue_a"], p["issue_b"]))): p["cls"] for p in pairs}
        assert cls[("aa_1950_01", "aa_undated")] == "B" and cls[("aa_1950_01", "aa_science_1950_01")] == "B", cls
        assert cls[("bb_1940_02", "bb_british_1940")] == "A", cls
        assert cls[("cc_1930_05", "cc_1931_07")] == "C", cls
        assert cls[("cc_1930_05", "dd_1930")] == "P" and cls[("cc_1931_07", "dd_1930")] == "P", cls
        assert cls[("aa_1950_01", "ee_1933")] == "E" and cls[("aa_undated", "ee_1933")] == "E" and cls[("aa_science_1950_01", "ee_1933")] == "E", cls
        assert ("aa_1950_01", "bb_1940_02") not in cls                                                     # a shared advertisement joins nobody
        facts = {i["id"]: {"in_sample": 0, "verified": 0, "modified": 0, "stories": 1, "pages": 100, "date_form": 2 if len(i["cover_date"] or "") >= 7 else (1 if i["cover_date"] else 0), "cover": 0}
                 for i in issues}
        p = plan(pairs, missing, facts=facts, settings={"k": 6, "share": 0.5})
        dec = {x["id"]: x for x in p["decisions"]}
        assert dec["aa_undated"]["duplicate_of"] == "aa_1950_01" and dec["aa_undated"]["class"] == RD.CLASS_DUP    # the dated scan is kept
        assert dec["bb_british_1940"]["duplicate_of"] == "bb_1940_02" and dec["bb_british_1940"]["class"] == RD.CLASS_ED
        assert dec["aa_science_1950_01"]["duplicate_of"] == "aa_1950_01"                                    # a group of three: one scan kept
        assert sorted(dec) == ["aa_science_1950_01", "aa_undated", "bb_british_1940"] and p["partial_overlaps_not_looked_at"] == 3
        assert {q["cls"] for q in p["for_a_reader"]} == {"C", "P"}
        assert "ee_1933" not in report(p)                                                                  # a partial overlap is counted, not listed
        facts["aa_undated"]["in_sample"] = 1                                                               # the sample's scan is the one kept
        p2 = plan(pairs, missing, facts=facts)
        assert {x["id"]: x["duplicate_of"] for x in p2["decisions"]}["aa_1950_01"] == "aa_undated"
        path = os.path.join(d, "set_aside.json")
        json.dump({"issues": [{"id": "old", "class": "comic", "reason": "a comic"}]}, open(path, "w"))
        added, skipped = apply(p, ["aa_undated"], "Sujin Kang", "2026-12-23", path=path)
        assert added == ["aa_undated"] and skipped == []
        e = {x["id"]: x for x in json.load(open(path))["issues"]}
        assert e["aa_undated"]["duplicate_of"] == "aa_1950_01" and e["aa_undated"]["source"] == SOURCE and "bb_british_1940" not in e
        assert apply(p, ["aa_undated"], "Sujin Kang", "2026-12-23", path=path) == ([], ["aa_undated"])          # safe to repeat
        try:
            apply(p, ["cc_1931_07"], "Sujin Kang", "2026-12-23", path=path)
            raise AssertionError("an id that is not a decision was applied")
        except ValueError:
            pass
        hand = [{"id": "dd_1930", "duplicate_of": "cc_1930_05", "class": RD.CLASS_EXCERPT, "reason": "one story cut out of cc_1930_05"}]
        assert apply(p, [], "Sujin Kang", "2026-12-23", path=path, by_hand=hand) == (["dd_1930"], [])
        e = {x["id"]: x for x in json.load(open(path))["issues"]}
        assert e["dd_1930"]["class"] == RD.CLASS_EXCERPT and e["dd_1930"]["duplicate_of"] == "cc_1930_05"
        for bad in ([{"id": "ee_1933", "duplicate_of": "aa_1950_01", "class": RD.CLASS_DUP, "reason": "r"}],              # a partial overlap is nobody's to set aside
                    [{"id": "cc_1931_07", "duplicate_of": "cc_1930_05", "class": "comic", "reason": "r"}],
                    [{"id": "cc_1931_07", "duplicate_of": "cc_1930_05", "class": RD.CLASS_DUP, "reason": " "}]):
            try:
                apply(p, [], "Sujin Kang", "2026-12-23", path=path, by_hand=bad)
                raise AssertionError("a decision by hand that the plan does not carry was applied")
            except ValueError:
                pass
    print("selftest ok")
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", action="store_true")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--out-dir", default=OUT_DIR)
    ap.add_argument("--plan-file")
    ap.add_argument("--confirmed")
    ap.add_argument("--by-hand")
    ap.add_argument("--decided-by", default="")
    ap.add_argument("--decided", default=time.strftime("%Y-%m-%d"))
    ap.add_argument("--k", type=int, default=6)
    ap.add_argument("--mod", type=int, default=64)
    ap.add_argument("--share", type=float, default=0.5)
    ap.add_argument("--estimate", type=float, default=0.3)
    ap.add_argument("--whole", type=float, default=0.9)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        sys.exit(0 if selftest() else 1)
    if a.plan:
        from corpus_lib import corpus_config, magazine_issues
        issues = magazine_issues(corpus_config().get("issues", []))
        t0 = time.time()
        pairs, missing = find_pairs(issues, k=a.k, mod=a.mod, share=a.share, estimate=a.estimate, whole=a.whole, workers=a.workers,
                                    log=lambda m: print(f"[issue_duplicates] {m}", flush=True))
        p = plan(pairs, missing, settings={"k": a.k, "mod": a.mod, "share": a.share, "estimate": a.estimate, "whole": a.whole, "magazine_issues": len(issues)})
        os.makedirs(a.out_dir, exist_ok=True)
        json.dump(p, open(os.path.join(a.out_dir, "plan.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        open(os.path.join(a.out_dir, "report.md"), "w", encoding="utf-8").write(report(p))
        print(f"magazine issues {len(issues)}; pairs kept {p['pairs_kept']}; by class {p['by_class']}; to set aside {len(p['decisions'])}; "
              f"in the sample {len(p['attention'])}; for a reader {len(p['for_a_reader'])}; {time.time() - t0:.0f}s; "
              f"written {os.path.relpath(a.out_dir, ROOT)}/plan.json and report.md")
    if a.apply:
        if not (a.decided_by and a.plan_file and a.confirmed):
            sys.exit("--apply needs --plan-file, --confirmed and --decided-by")
        p = RD._json(a.plan_file, None)
        if not p:
            sys.exit(f"no plan at {a.plan_file}")
        confirmed = json.load(open(a.confirmed, encoding="utf-8"))
        hand = json.load(open(a.by_hand, encoding="utf-8")) if a.by_hand else []
        try:
            added, skipped = apply(p, confirmed, a.decided_by, a.decided, by_hand=hand)
        except ValueError as exc:
            sys.exit(f"NOT APPLIED: {exc}")
        print(f"set aside: {len(added)} added, {len(skipped)} already set aside")


if __name__ == "__main__":
    main()
