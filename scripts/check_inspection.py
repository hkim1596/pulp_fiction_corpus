#!/usr/bin/env python3
"""A check of the inspection queue on the machine that serves it, to be run once the queue is built.

  1  The pages are made in this process, as the site makes them, for a lead: the queue, the first two items, a single
     record, the viewer's data for a page, the summary. No login is used and no request goes to the running site.
  2  Saving is tried from end to end — a draft, a completed reading, a draft that must leave it untouched, a discarded
     draft, a second version with proposed corrections (one work with two page ranges, one missing work whose end is
     open), the question before an issue is marked as read over unread named records, the reader's place — in a
     temporary copy of the queue. Nothing is saved into data/review/inspection/.
  3  Before and after, the size and time of every file of the release candidate, of the configuration, of the
     corrections by people, of the exports, of the other review logs and of the issues looked at are compared, and
     the listing of data/review/inspection/ with them.

Prints three lines that begin with SELF-CHECK ok, or one that begins with SELF-CHECK FAILED, and exits 0 or 1. It
writes nothing outside a temporary folder of its own, which it removes at the end.

  python3 scripts/check_inspection.py [--user ACCOUNT]
"""
import argparse
import json
import os
import shutil
import sys
import tempfile
import traceback

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, "webapp"), os.path.join(ROOT, "pipeline"), os.path.join(ROOT, "scripts")]


class Failed(Exception):
    pass


def need(cond, what):
    if not cond:
        raise Failed(what)


def walk(d):
    for base, _, files in os.walk(d, followlinks=True):
        for f in files:
            yield os.path.join(base, f)


def signature(root, data, release_dir, issues):
    """path -> (size, time of last change) for what a saving must leave alone, in groups for the report."""
    groups = {"the candidate": list(walk(release_dir)), "configuration": list(walk(os.path.join(root, "config"))),
              "corrections by people": list(walk(os.path.join(data, "annotations"))), "exports": list(walk(os.path.join(data, "export", "corpus"))),
              "other review logs": [p for p in walk(os.path.join(data, "review")) if os.sep + "inspection" + os.sep not in p], "the issues looked at": []}
    for iid in issues:
        for sub in (("articles", iid), ("assembly_v2", "rules", iid), ("layout", iid)):
            groups["the issues looked at"] += list(walk(os.path.join(data, *sub)))
    sig = {}
    for name, paths in groups.items():
        for p in paths:
            try:
                st = os.stat(p)
                sig[p] = (st.st_size, st.st_mtime_ns)
            except OSError:
                sig[p] = None
    return sig, {k: len(v) for k, v in groups.items()}


def listing(d):
    out = {}
    for name in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        p = os.path.join(d, name)
        out[name] = "folder" if os.path.isdir(p) else os.path.getsize(p)
    return out


def api(IP, user, **kw):
    return IP.handle_api(user, json.dumps(kw).encode("utf-8"))


def lines(path):
    return [json.loads(x) for x in open(path, encoding="utf-8")] if os.path.exists(path) else []


def run(IP, data, root, user=None, say=print):
    """The three steps, with the site's inspection module as it is bound to the site's own functions. Returns 0, or
    raises Failed."""
    real = IP.base()
    q = IP.queue()
    need(q and q.get("items"), "no queue is written on this machine (data/review/inspection/queue.json)")
    user = user or (q.get("leads") or [None])[0]
    need(user, "the queue names no lead; give --user")
    need(IP.is_lead(user), f"{user} is not a lead of this queue")
    release_dir = os.path.join(root, q.get("release_dir") or "")
    need(os.path.isdir(release_dir), f"the candidate's folder {q.get('release_dir')} is not here")
    items = q["items"]
    first, second = items[0], items[1] if len(items) > 1 else items[0]
    single = next((it for it in items if it["unit"] == "record"), None)
    looked = [it for it in (first, second, single) if it]
    issues = sorted({it["issue"] for it in looked})
    before, counts = signature(root, data, release_dir, issues)
    real_before = listing(real)

    # ---- 1. the pages, as the site makes them --------------------------------------------------------------------
    page = IP.queue_page({}, user)
    need("RESUME" in page or "NEXT UNREAD: item" in page, "the queue page does not offer the next unread item")
    need(f"/review/inspect/{first['n']}'" in page and q["release"] in page, "the queue page does not list the first item")
    shown = []
    for it in looked:
        html = IP.item_page(it["n"], {}, user)
        need("id='iqv'" in html and f"data-issue='{it['issue']}'" in html, f"item {it['n']}: the scan viewer is not on the page")
        need("<form class='iqform1'" in html and "data-act='submit'" in html, f"item {it['n']}: the reader's form is not on the page")
        need("id='iqrecs'" in html, f"item {it['n']}: the records of the issue are not listed")
        need(("id='iqf-issue'" in html) == (it["unit"] == "issue"), f"item {it['n']}: the reading of the issue is on the wrong kind of item")
        shown.append(it["n"])
    sc = IP.sidecar(first["issue"])
    need(sc and sc.get("records"), f"the records of {first['issue']} are not listed (issues/{first['issue']}.json)")
    rec = sc["by_id"].get((first.get("focus") or [{}])[0].get("record")) or sc["records"][0]
    text, src, _ = IP.record_text(first["issue"], rec)
    need(src == "release", f"the text of {rec['id']} is not read from the candidate ({src})")
    pj = IP.page_json(first["issue"], rec.get("first") or 1, {})
    need(pj and pj.get("width") and isinstance(pj.get("boxes"), list), "the viewer's data for a page could not be made")
    need("What the readings say" in IP.summary_page({}, user), "the summary page could not be made")
    say(f"SELF-CHECK ok — the pages: queue {q.get('name')} from {q.get('release')}, {len(items)} items; made for {user}: the queue, items "
          f"{', '.join(str(n) for n in shown)}, a page of the viewer ({len(pj['boxes'])} regions on scan {pj['page']} of {first['issue']}), the summary. Item 1 is {first['issue']}.")

    # ---- 2. saving, in a temporary copy of the queue -------------------------------------------------------------
    tmp = tempfile.mkdtemp(prefix="inspection-check-")
    copy = os.path.join(tmp, "data", "review", "inspection")
    os.makedirs(os.path.join(copy, "issues"))
    shutil.copy(os.path.join(real, "queue.json"), copy)
    for iid in issues:
        shutil.copy(os.path.join(real, "issues", iid + ".json"), os.path.join(copy, "issues"))
    try:
        IP.bind({"DATA": os.path.join(tmp, "data")})
        IP._CACHE.clear()
        IP._SIDE.clear()
        need(IP.base() == copy, "the temporary copy is not the one in use")
        n, iid, sid = first["n"], first["issue"], rec["id"]
        t = "record:" + sid
        asked = "not needed (item 1 names no record)"
        n_issue = 0
        if first["unit"] == "issue":
            code, w = api(IP, user, action="submit", item=n, unit="issue", j={"overall": "reassemble"})
            if code == 409:
                need(w.get("need_override") and w.get("unread"), "the question before an issue is marked as read was not asked properly")
                need(not os.path.exists(os.path.join(copy, "readings.jsonl")), "the issue was marked as read without the reader's word")
                code, w2 = api(IP, user, action="submit", item=n, unit="issue", j={"overall": "reassemble"}, override=True)
                need(code == 200 and lines(os.path.join(copy, "readings.jsonl"))[-1].get("override_unread"), "the reader's word was not recorded")
                asked = f"asked ({len(w['unread'])} named record(s) unread), then taken at the reader's word"
            else:
                need(code == 200, f"the issue could not be marked as read ({w})")
            n_issue = 1
        code, d1 = api(IP, user, action="draft", auto=True, item=n, unit="record", record=sid, p=rec.get("first"), j={"is": "several", "note": "self-check: a draft"})
        need(code == 200 and d1.get("saved") == "draft", f"a draft was not saved ({d1})")
        need(len(lines(os.path.join(copy, "readings.jsonl"))) == n_issue, "a draft wrote into the readings log")
        code, r1 = api(IP, user, action="submit", item=n, unit="record", record=sid, j={"is": "several", "note": "self-check: marked as read"})
        need(code == 200 and r1.get("version") == 1, f"a reading was not marked as read ({r1})")
        code, d2 = api(IP, user, action="draft", auto=True, item=n, unit="record", record=sid, j={"is": "story", "note": "self-check: thinking again"})
        comp, draft = IP.working(user, t)
        need(code == 200 and comp and comp["id"] == r1["id"] and comp["j"]["note"] == "self-check: marked as read" and draft and draft["j"]["is"] == "story",
             "a draft touched the completed reading")
        need(len(lines(os.path.join(copy, "readings.jsonl"))) == n_issue + 1, "a draft added a line to the readings log")
        code, x = api(IP, user, action="discard", item=n, unit="record", record=sid)
        need(code == 200 and x.get("discarded") and IP.working(user, t)[1] is None, "the draft was not discarded")
        long_note = "self-check: a long note. " * 4000
        props = [{"kind": "work", "title": "A work in two runs of pages", "author": "As Printed", "type": "story", "certainty": "probable",
                  "ranges": [{"from": "2", "from_region": "2A", "to": "5"}, {"from": "9", "to": "11", "to_region": "11C"}]},
                 {"kind": "missing", "title": "A work whose end is not known", "ranges": [{"from": "12"}], "certainty": "uncertain"}]
        code, r2 = api(IP, user, action="submit", item=n, unit="record", record=sid, seen=r1["id"], j={"is": "several", "proposals": props, "note": long_note})
        rows = [x for x in lines(os.path.join(copy, "readings.jsonl")) if x["target"] == t]
        need(code == 200 and r2.get("version") == 2 and len(rows) == 2 and rows[0]["id"] == r1["id"] and rows[1]["revises"] == r1["id"], "the second version did not keep the first")
        need(rows[1]["j"]["note"] == long_note.rstrip() and len(rows[1]["j"]["proposals"]) == 2 and rows[1]["j"]["proposals"][0]["ranges"] ==
             [{"from": 2, "from_region": "2A", "to": 5, "to_region": ""}, {"from": 9, "from_region": "", "to": 11, "to_region": "11C"}]
             and rows[1]["j"]["proposals"][1]["ranges"][0]["to"] is None, "a note or a proposed correction was not kept whole")
        code, pz = api(IP, user, action="position", item=n, record=sid, p=rec.get("first") or 1)
        pos = IP.position(user)
        need(code == 200 and pos and pos["item"] == n and pos["record"] == sid, "the reader's place was not kept")
        html = IP.item_page(n, {}, user)
        need("History: 2 version(s) marked as read" in html and "A work in two runs of pages" in html, "the item page does not show the saved versions")
        need("Proposed corrections</h2>" in IP.summary_page({}, user) and "2 [2A]–5, 9–11 [11C]" in IP.summary_page({}, user), "the summary does not list the proposed corrections")
        made = sorted(os.listdir(copy))
        need(made == ["drafts.jsonl", "issues", "positions.json", "queue.json", "readings.jsonl"], f"unexpected files were written: {made}")
    finally:
        IP.bind({"DATA": data})
        IP._CACHE.clear()
        IP._SIDE.clear()
        shutil.rmtree(tmp, ignore_errors=True)                   # the check's own temporary copy, made a moment ago
    say("SELF-CHECK ok — saving, in a temporary copy: a draft; a completed reading; a draft that left it untouched; a discarded draft; a second version with "
          f"two proposed works (one in two runs of pages, one with its end open) and a note of {len(long_note):,} characters kept whole; the question before the "
          f"issue is marked as read: {asked}; the reader's place.")

    # ---- 3. nothing else changed ---------------------------------------------------------------------------------
    after, _ = signature(root, data, release_dir, issues)
    changed = sorted(p for p in set(before) | set(after) if before.get(p) != after.get(p))
    if changed:
        raise Failed(f"{len(changed)} file(s) changed during the check, the first: {os.path.relpath(changed[0], root)}")
    real_after = listing(real)
    if real_after != real_before:
        raise Failed(f"data/review/inspection/ changed during the check: {real_before} -> {real_after}")
    say(f"SELF-CHECK ok — unchanged by all of it: {len(before):,} files (" + ", ".join(f"{k} {v:,}" for k, v in counts.items()) + "); data/review/inspection/ holds what it "
          "held: " + ", ".join(real_after) + ".")
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--user", help="the lead's account on the site (default: the first lead named in the queue)")
    a = ap.parse_args()
    import app                                                   # the site's own module: its routes are not started, only its functions used
    return run(app.IP, app.DATA, ROOT, a.user)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Failed as e:
        print(f"SELF-CHECK FAILED: {e}")
        sys.exit(1)
    except Exception as e:
        print(f"SELF-CHECK FAILED: {type(e).__name__}: {e}")
        print("".join(traceback.format_exc().splitlines(keepends=True)[-6:]))
        sys.exit(1)
