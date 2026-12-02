#!/usr/bin/env python3
"""Apply the decisions clicked on /review/nonmagazine (data/review/nonmagazine_review.jsonl, joined to the candidate
table data/corpus/p52-2026-10-16/nonmagazine_candidates.json): the kinds go to config/corpus_kinds.json (book), the
reasons to config/corpus_set_aside.json (excerpt of a magazine, not English, not a text, comic, outside the period, not a
fiction magazine),
the verification sample's slots held by books or set-aside items are redrawn (scripts/draw_verification_sample.py
--replace), and the books are re-assembled in the book mode (scripts/reassemble_books.py) unless --no-reassemble.

Decision 1 of 19 October 2026 as revised by Sujin Kang on 21 October: items are sorted by kind, not thrown out.
A magazine issue is the default kind and is not written. With --accept-proposed, an undecided row takes the rule's
suggestion: class book or dime novel -> book; index or portfolio -> not a text; comic -> comic; outside the period ->
outside the period; single story -> excerpt of a magazine (Sujin checked the suggestions on 21 October: a lone story
cut out of an issue is neither a magazine issue nor a book; whether its issue is in the corpus is noted for the
datasheet); not a fiction magazine -> magazine. "?" stays undecided.

    python3 scripts/apply_kinds.py --decided-by "Sujin Kang" --decided 2026-10-21 [--accept-proposed] [--dry-run] [--no-reassemble]
    python3 scripts/apply_kinds.py --migrate            # the 19 October clicks (x/k) turned into kinds, appended to the log

Safe to run again: an item already of that kind or already set aside is skipped; a kind can change (the file holds the
latest). Refuses an id that is not in the selection.

Since 2 December 2026 (the apply of the corpus review, /review/corpus):

- **An item comes back.** Until now the step only added to the set-aside list: the nine issues of 1891–1895 that Sujin
  Kang decided back into the corpus on 29 October stayed set aside for five weeks, the log and the documents saying
  otherwise. An item whose latest click is a kind (magazine, book, volume), set aside under one of the review's own
  reasons on an earlier day, is taken off the list; its entry moves to "returned" in the same file with the date and
  the click's note. Items set aside for any other cause (a failed download, a duplicate scan) are never returned here.
- **Conflicting clicks are held.** On /review/fiction (30 November) ASSEMBLY meant "a fiction magazine, badly assembled:
  it stays". An item with a reason to leave and a later ASSEMBLY click is neither set aside nor changed, and is listed,
  until a kind is clicked again.
- **--plan FILE** writes what a run would change (ids to set aside with their reasons, ids to return, kinds added or
  changed, ids held) and changes nothing; **--expect FILE** refuses to run unless the change is exactly that file's.
  The paste applies with --expect, so that what is applied is the list that was confirmed, not what the log says a
  day later.
"""
import argparse
import json
import os
import subprocess
import sys
import time
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "pipeline"))

LOG = os.path.join(ROOT, "data", "review", "nonmagazine_review.jsonl")
TABLE = os.path.join(ROOT, "data", "corpus", "p52-2026-10-16", "nonmagazine_candidates.json")
KINDS = ("magazine", "book", "volume")          # volume: a bound volume (Sujin Kang, 26 October 2026)
REASONS = {"excerpt": ("excerpt of a magazine", "pages cut out of a magazine issue; a duplicate of the issue when it is in the corpus"),
           "not_english": ("not English", "not in English"),
           "not_text": ("not a text", "an index, a checklist, a cover gallery or another item without reading text"),
           "comic": ("comic", "a comic"),
           "outside": ("outside the period", "a reprint, fanzine or magazine from after the period"),
           # Sujin Kang, 11 November 2026 (Ken, May 1938: a news magazine whose articles the paratext cues misread):
           # a magazine that is not a fiction magazine is set aside under its own reason
           # Sujin Kang, 2 December 2026: "true" magazines — true crime, confession, true adventure, stories presented as
           # fact — are not part of the pulp-fiction corpus (True Detective Mysteries: "실화이므로 코퍼스 제외") and are kept
           # apart from the other set-aside items, as a group that may be studied for reuse on its own later
           "true_story": ("true-story magazine", "a magazine of stories presented as true (true crime, confession, true adventure): outside the "
                                                 "fiction corpus, kept as a group for separate study"),
           "not_fiction": ("not a fiction magazine", "a magazine that is not a fiction magazine (news, politics, general interest without fiction)")}
PROPOSED = {"book": "book", "dime novel": "book", "index or portfolio": "not_text", "comic": "comic", "outside the period": "outside",
            "not a fiction magazine": "magazine", "single story": "excerpt"}      # single story: Sujin, 21 Oct — the suggestions stand


def read_log(path=LOG):
    rows = []
    try:
        for line in open(path, encoding="utf-8"):
            try:
                rows.append(json.loads(line))
            except ValueError:
                pass
    except OSError:
        pass
    return rows


def latest(rows, legacy=False):
    out = {}
    for r in rows:
        d = r.get("decision")
        if r.get("id") and (d in KINDS or d in REASONS or d == "?" or (legacy and d in ("x", "k"))):
            out[r["id"]] = r
    return out


def held_conflicts(rows):
    """id -> the reason line: items with a reason to leave and a later ASSEMBLY click of /review/fiction ("it stays")."""
    last, out = {}, {}
    for r in rows:
        d = r.get("decision")
        if not r.get("id"):
            continue
        if d in KINDS or d in REASONS or d == "?":
            last[r["id"]] = r
            out.pop(r["id"], None)
        elif d == "assembly" and (last.get(r["id"]) or {}).get("decision") in REASONS:
            out[r["id"]] = last[r["id"]]
    return out


def returning(kinds, D, path=None):
    """Items to take off the set-aside list: the latest click is a kind, the item is set aside under one of the review's
    reasons, and the click is of a later day than the setting aside. -> (ids, ids left because the click is not later)."""
    path = path or os.path.join(ROOT, "config", "corpus_set_aside.json")
    try:
        d = json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError):
        return [], []
    classes = {v[0] for v in REASONS.values()}
    back, same = [], []
    for e in d.get("issues", []):
        iid = e.get("id")
        if iid in kinds and e.get("class") in classes:
            (back if ((D.get(iid) or {}).get("ts") or "")[:10] > (e.get("decided") or "9999") else same).append(iid)
    return sorted(back), sorted(same)


def write_returned(ids, D, decided_by, decided, path=None, dry_run=False):
    """The entries of `ids` moved from "issues" to "returned" in config/corpus_set_aside.json; nothing is deleted."""
    path = path or os.path.join(ROOT, "config", "corpus_set_aside.json")
    if not ids:
        return []
    d = json.load(open(path, encoding="utf-8"))
    want, keep, moved = set(ids), [], []
    for e in d.get("issues", []):
        if e.get("id") in want:
            r = dict(e, returned=decided, returned_by=decided_by, kind=(D.get(e["id"]) or {}).get("decision"))
            note = (D.get(e["id"]) or {}).get("note")
            if note:
                r["return_note"] = note[:500]
            moved.append(r)
        else:
            keep.append(e)
    if moved and not dry_run:
        d["issues"] = keep
        d.setdefault("returned", []).extend(moved)
        d["written"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        d.setdefault("decisions", []).append({"decided_by": decided_by, "decided": decided, "returned": len(moved),
                                              "by_class": dict(Counter(e["class"] for e in moved)),
                                              "source": "/review/corpus clicks, applied by scripts/apply_kinds.py"})
        tmp = path + ".tmp"
        json.dump(d, open(tmp, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
        os.replace(tmp, path)
    return [e["id"] for e in moved]


def plan(kinds, reasons, rows, D, held, kinds_path=None, set_aside_path=None):
    """What a run would change, as a plain dictionary (sorted, so that two plans can be compared)."""
    added, changed = write_kinds(kinds, rows, D, "", "", path=kinds_path, dry_run=True)
    a2, _ = write_set_aside(reasons, rows, D, "", "", path=set_aside_path, dry_run=True)
    back, same = returning(kinds, D, path=set_aside_path)
    try:
        have = json.load(open(kinds_path or os.path.join(ROOT, "config", "corpus_kinds.json"), encoding="utf-8")).get("kinds") or {}
    except (OSError, ValueError):
        have = {}
    return {"set_aside": {e["id"]: e["class"] for e in a2}, "returned": back, "not_returned_same_day": same,
            "kinds_added": {i: kinds[i] for i in sorted(added)}, "kinds_changed": {i: kinds[i] for i in sorted(changed)},
            "kinds_dropped": sorted(i for i in reasons if i in have), "held": sorted(held)}


def migrate(user="sujin", table_path=TABLE, log_path=LOG, now=None):
    """The 19 October exclude/keep clicks as kinds: x on a 'Serials' compilation or with 'excerpt' in the note ->
    excerpt; x on a book or dime novel -> book; k on a book or dime novel -> book (Sujin kept the paperbacks and the
    nickel weekly as books on 19 October); other x/k -> left as they are (undecided). Appends the lines; returns them."""
    T = json.load(open(table_path, encoding="utf-8"))
    cls = {it["id"]: it for it in T.get("items", [])}
    rows = read_log(log_path)
    done = latest(rows)
    lines = []
    for iid, r in latest(rows, legacy=True).items():
        if r["decision"] not in ("x", "k") or iid in done:
            continue
        it = cls.get(iid, {})
        note = (r.get("note") or "").lower()
        name = (it.get("magazine") or "") + " " + (it.get("ia_title") or "")
        if r["decision"] == "x" and ("excerpt" in note or "serials" in name.lower()):
            new = "excerpt"
        elif it.get("class") in ("book", "dime novel"):
            new = "book"
        else:
            continue
        lines.append({"ts": now or time.strftime("%Y-%m-%dT%H:%M:%S"), "user": r.get("user") or user, "id": iid, "decision": new,
                      "note": (r.get("note") or "") + " [migrated from the 19 October click: " + r["decision"] + "]"})
    if lines:
        with open(log_path, "a", encoding="utf-8") as f:
            for l in lines:
                f.write(json.dumps(l, ensure_ascii=False) + "\n")
    return lines


def decide(table_path=TABLE, log_path=LOG, accept_proposed=False, selection_rows=None):
    """(kinds: id -> kind, reasons: id -> reason key, undecided ids, rows by id) over the table's listed items."""
    T = json.load(open(table_path, encoding="utf-8"))
    D = latest(read_log(log_path))
    kinds, reasons, undecided, rows = {}, {}, [], {}
    items = list(T.get("items", []))
    listed = {it["id"] for it in items}
    # a decision clicked on an item the table does not list (the contents-check page, since site v0.27.0): the
    # row comes from the selection
    for iid, r in D.items():
        if iid not in listed and r.get("decision") != "?":
            if selection_rows is not None and iid not in selection_rows:
                print(f"  (skipped: {iid} is not in the selection)")
                continue
            items.append({"id": iid, "proposed": "LOOK", "class": None, "ia_identifier": (selection_rows or {}).get(iid, {}).get("ia_identifier"),
                          "magazine": (selection_rows or {}).get(iid, {}).get("magazine"), "signals": []})
    for it in items:
        # a KEEP row the table does not show is skipped — unless someone decided it anyway (the contents-check page
        # since v0.27.0: Fu Manchu 1916, Horrophobic, Multum in Parvo were KEEP rows; 26 October)
        if it.get("proposed") == "KEEP" and not it.get("in_sample") and it["id"] not in D:
            continue
        rows[it["id"]] = it
        d = (D.get(it["id"]) or {}).get("decision")
        if d is None and accept_proposed and it.get("proposed") != "KEEP":
            d = PROPOSED.get(it.get("class") or "")
        if d in KINDS:
            kinds[it["id"]] = d
        elif d in REASONS:
            reasons[it["id"]] = d
        else:
            undecided.append(it["id"])
    return kinds, reasons, undecided, rows, D


def write_kinds(kinds, rows, D, decided_by, decided, path=None, dry_run=False):
    path = path or os.path.join(ROOT, "config", "corpus_kinds.json")
    try:
        d = json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError):
        d = {"_comment": "Items that are not magazine issues but stay in the data, by kind (Sujin Kang, 21 October 2026): 'book' — a standalone "
                         "book, a story collection, a paperback, a dime-novel or nickel-weekly number with one novel; 'volume' (26 October) — a bound "
                         "volume of several issues, assembled as a magazine, not counted as an issue. An item not listed is a magazine issue. The protocol's corpus is the magazine issues; the books are assembled as books (pipeline/s08_book.py) "
                         "and are the other side of a reuse match. Written by scripts/apply_kinds.py from the clicks on /review/nonmagazine.",
             "kinds": {}}
    have = d.setdefault("kinds", {})
    added, changed = [], []
    for iid, k in sorted(kinds.items()):
        if k == "magazine":
            if iid in have:
                del have[iid]; changed.append(iid)
            continue
        it = rows.get(iid, {})
        e = {"kind": k, "ia_identifier": it.get("ia_identifier"), "magazine": it.get("magazine"), "class_by_rule": it.get("class"),
             "decided_by": decided_by, "decided": decided}
        note = (D.get(iid) or {}).get("note")
        if note and note != "marked with the view":
            e["note"] = note[:500]
        if iid in have and have[iid].get("kind") == k:
            continue
        (changed if iid in have else added).append(iid)
        have[iid] = e
    if (added or changed) and not dry_run:
        d["written"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        tmp = path + ".tmp"
        json.dump(d, open(tmp, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
        os.replace(tmp, path)
    return added, changed


def drop_kinds(ids, path=None, dry_run=False):
    """An item set aside for a reason is no longer a book or a volume of the data: its line leaves config/corpus_kinds.json
    (11 November 2026: the Deep Red Horror Handbook, kept as a book on 21 October, is outside the period). Returns the ids dropped."""
    path = path or os.path.join(ROOT, "config", "corpus_kinds.json")
    try:
        d = json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError):
        return []
    have = d.get("kinds") or {}
    gone = sorted(i for i in ids if i in have)
    if gone and not dry_run:
        for i in gone:
            del have[i]
        d["written"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        tmp = path + ".tmp"
        json.dump(d, open(tmp, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
        os.replace(tmp, path)
    return gone


def write_set_aside(reasons, rows, D, decided_by, decided, path=None, selection=None, dry_run=False):
    path = path or os.path.join(ROOT, "config", "corpus_set_aside.json")
    try:
        d = json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError):
        d = {"_comment": "Issues set aside after the approval: they stay in the approved list, no stage touches them, the counts report them apart.", "issues": []}
    have = {e["id"] for e in d.get("issues", [])}
    if selection is not None:
        bad = [i for i in reasons if i not in selection]
        if bad:
            raise SystemExit(f"{len(bad)} ids are not in the selection: {', '.join(bad[:5])}; nothing written")
    added, skipped = [], []
    for iid, key in sorted(reasons.items()):
        if iid in have:
            skipped.append(iid); continue
        cls, words = REASONS[key]
        it = rows.get(iid, {})
        e = {"id": iid, "ia_identifier": it.get("ia_identifier"), "class": cls, "reason": f"{cls}: {words}", "kind_by_rule": it.get("class"),
             "signals": it.get("signals") or [], "decided_by": decided_by, "decided": decided}
        note = (D.get(iid) or {}).get("note")
        if note and note != "marked with the view":
            e["note"] = note[:500]
        added.append(e); have.add(iid)
    if added and not dry_run:
        d.setdefault("issues", []).extend(added)
        d["written"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        d.setdefault("decisions", []).append({"decided_by": decided_by, "decided": decided, "added": len(added), "by_class": dict(Counter(e["class"] for e in added)),
                                              "source": "/review/nonmagazine clicks, applied by scripts/apply_kinds.py"})
        tmp = path + ".tmp"
        json.dump(d, open(tmp, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
        os.replace(tmp, path)
    return added, skipped


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--decided-by", default="Sujin Kang")
    ap.add_argument("--decided", default=time.strftime("%Y-%m-%d"))
    ap.add_argument("--accept-proposed", action="store_true")
    ap.add_argument("--migrate", action="store_true", help="turn the 19 October exclude/keep clicks into kinds (appended to the log) and stop")
    ap.add_argument("--no-redraw", action="store_true")
    ap.add_argument("--no-reassemble", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--plan", help="write what a run would change to this file and change nothing")
    ap.add_argument("--expect", help="run only if the change is exactly this plan file's")
    args = ap.parse_args()
    if args.migrate:
        lines = migrate()
        print(f"{len(lines)} earlier clicks migrated: " + ", ".join(f"{k} {v}" for k, v in Counter(l['decision'] for l in lines).items()))
        return
    from corpus_lib import corpus_config
    sel_rows = {i["id"]: i for i in corpus_config()["issues"]}
    selection = set(sel_rows)
    kinds, reasons, undecided, rows, D = decide(accept_proposed=args.accept_proposed, selection_rows=sel_rows)
    held = held_conflicts(read_log(LOG))
    for i in held:
        reasons.pop(i, None)
    if held:
        print(f"held, conflicting clicks (a reason, then ASSEMBLY): {len(held)}: " + ", ".join(sorted(held)[:8]))
    P = plan(kinds, reasons, rows, D, held)
    print(f"the change: set aside {len(P['set_aside'])} {dict(Counter(P['set_aside'].values()))}; returned {len(P['returned'])}; kinds added "
          f"{len(P['kinds_added'])}, changed {len(P['kinds_changed'])}, dropped {len(P['kinds_dropped'])}; held {len(P['held'])}")
    if args.plan:
        json.dump(P, open(args.plan, "w", encoding="utf-8"), indent=1, ensure_ascii=False, sort_keys=True)
        print(f"plan written to {args.plan}; nothing changed")
        return
    if args.expect:
        E = json.load(open(args.expect, encoding="utf-8"))
        diff = [k for k in ("set_aside", "returned", "kinds_added", "kinds_changed", "kinds_dropped", "held") if E.get(k) != P[k]]
        if diff:
            for k in diff:
                a, b = E.get(k), P[k]
                ka, kb = set(a or []), set(b or [])
                print(f"  {k}: expected {len(ka)}, now {len(kb)}; only expected: {sorted(ka - kb)[:6]}; only now: {sorted(kb - ka)[:6]}"
                      + ("; same ids, other values" if ka == kb else ""))
            raise SystemExit("the change is not the one that was confirmed (the clicks changed since the plan); nothing written")
        print("the change is the confirmed plan")
    print(f"{len(rows)} listed items: kinds {dict(Counter(kinds.values()))}, set aside {dict(Counter(REASONS[r][0] for r in reasons.values()))}, "
          f"undecided {len(undecided)}" + (" (dry run)" if args.dry_run else ""))
    if undecided:
        print("  undecided (first 12): " + ", ".join(undecided[:12]))
    added, changed = write_kinds(kinds, rows, D, args.decided_by, args.decided, dry_run=args.dry_run)
    print(f"kinds: {len(added)} added, {len(changed)} changed" + ("" if args.dry_run else "; config/corpus_kinds.json written"))
    a2, skipped = write_set_aside(reasons, rows, D, args.decided_by, args.decided, selection=selection, dry_run=args.dry_run)
    print(f"set aside: {len(a2)} added, {len(skipped)} were already set aside" + ("" if args.dry_run else "; config/corpus_set_aside.json written"))
    back = write_returned(P["returned"], D, args.decided_by, args.decided, dry_run=args.dry_run)
    print(f"returned to the corpus: {len(back)}" + (": " + ", ".join(back[:12]) if back else "")
          + (f"; not returned, clicked the day they were set aside: {', '.join(P['not_returned_same_day'][:6])}" if P["not_returned_same_day"] else ""))
    gone = drop_kinds(list(reasons), dry_run=args.dry_run)
    if gone:
        print(f"kinds: {len(gone)} set-aside item(s) no longer listed as a book or volume: " + ", ".join(gone[:8]))
    if args.dry_run:
        return
    frozen = None
    try:
        S = json.load(open(os.path.join(ROOT, "config", "verification_sample.json"), encoding="utf-8"))
        leaving = [i for i in S["issues"] if kinds.get(i["id"]) in ("book", "volume") or i["id"] in reasons]
        frozen = S.get("frozen")
    except (OSError, ValueError):
        leaving = []
    print(f"{len(leaving)} sample slots to redraw" + (": " + ", ".join(f"#{i['order']}" for i in leaving[:40]) if leaving else "")
          + (f" — the sample is frozen since {frozen}: the slots stay" if frozen else ""))
    if leaving and not args.no_redraw and not frozen:
        subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "draw_verification_sample.py"), "--replace"], check=True)
    books = [i for i, k in kinds.items() if k == "book"]
    if books and not args.no_reassemble:
        print(f"re-assembling {len(books)} books in the book mode (scripts/reassemble_books.py) ...")
        subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "reassemble_books.py"), "--archive-annotations"], check=True)


if __name__ == "__main__":
    main()
