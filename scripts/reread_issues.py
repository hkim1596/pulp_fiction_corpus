#!/usr/bin/env python3
"""Read again the issues the reading stage left without output, and assemble them (14 December 2026).

scripts/ocr_coverage.py found 79 magazine issues and 13 books whose pages the reading server answered empty in the
run of 4–17 October, recorded as read (build log, 14 December). This script does for a named set of issues what the
run does for a new one — read (s02, Surya through a reading server), clean (s04), lemmatise (s04b), assemble (s08,
the rules of this working tree) — and nothing for any other issue. Per issue, in this order:

  1. refused when the issue is not in the corpus, is set aside, has corrections by people (data/annotations/<id>.jsonl
     with a line in it; --allow-corrected lifts this for one run), or while an upgrade is under way;
  2. what is there is kept: data/corpus/p52-2026-10-16/ocr_reread/<id>/before/ gets the layout, the text read, the
     state file, the rules' records and their analysis, the live records, and — moved, not copied — the model's
     decisions (data/assembly_v2/llm/<id>) and the issue's evidence of recurring boxes (box_recurrence/<id>.json):
     both name boxes of the old reading by page and index and must not be applied to the new one. Until the model
     reads the issue again it is published as "rules (not yet checked by the model)"; until the recurring boxes are
     counted again rule R-A does nothing in it (the records say so in their flags);
  2b. with --reimage (the cause found by the trial of 14 December — the page images themselves are black, bitonal
     leaves saved with the values 0 and 1): the black images are moved to the "before" folder, the master is fetched
     again from the archive and the imaging stage, which now scales such leaves (s01c_fetch.normalise_levels), writes
     the missing pages; every other page image stays; the master is removed again. An issue whose black images
     remain is not read;
  3. the reading: `s02_layout_ocr.py --issue <id> --force` with SURYA_INFERENCE_URL set to --server;
  4. the reading is measured (scripts/ocr_coverage.py); an issue that comes back `recognition_failed` again, or with
     as many pages without output as before, is reported as such — and still taken through to its records, because
     the reading on disk is the new one;
  5. the state file: "read" written again (with reread, the server, and the earlier record), "cleaned", "lemmatized",
     "assembled" and "linked" taken out (kept under "before_reread"), then run_corpus._post_job cleans, lemmatises
     and assembles and marks each;
  6. one line per issue in data/corpus/p52-2026-10-16/ocr_reread/report.jsonl and an event "reread".

Afterwards, once for the whole set (not done here): the cross-issue pass (`run_corpus.py --link`), the recount of the
recurring boxes and a second assembly of these issues with it (R-A needs evidence for the new boxes), the model's
check. The site's refresh publishes each issue when its assembly is newer than its live records.

    python3 scripts/reread_issues.py --server http://127.0.0.1:8025/v1 --issues a,b,c
    python3 scripts/reread_issues.py --server … --from-coverage [--status recognition_failed] [--also x,y] [--limit N]
    python3 scripts/reread_issues.py --server … --reimage --from-coverage --min-black 8 --skip a,b   # the whole set
    python3 scripts/reread_issues.py --reassemble-only --issues a,b,c
    python3 scripts/reread_issues.py --plan --from-coverage          # what would be read; nothing is touched
    python3 scripts/reread_issues.py --selftest
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import ocr_coverage as COV  # noqa: E402

RUN = os.path.join("data", "corpus", "p52-2026-10-16")
WORK = os.path.join(RUN, "ocr_reread")
REDO = ("cleaned", "lemmatized", "assembled", "linked")


def read_json(p):
    try:
        return json.load(open(p, encoding="utf-8"))
    except (OSError, ValueError):
        return None


def write_json(p, obj):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p + ".tmp", "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
    os.replace(p + ".tmp", p)


def corrected(root, iid):
    p = os.path.join(root, "data", "annotations", f"{iid}.jsonl")
    try:
        return os.path.getsize(p) > 0
    except OSError:
        return False


def selection(root, ids=None, from_coverage=False, statuses=("recognition_failed",), also=(), limit=0, min_black=0, skip=(), shard=None, max_black=0, need_pages=True):
    """(the issues to read with their meta, the ones refused with the reason). `need_pages` False for --image-anew:
    an item never imaged has no page images, and that is why it is named."""
    sel = {m["id"]: m for m in json.load(open(os.path.join(root, "config", "corpus_issues.json"), encoding="utf-8"))["issues"]}
    aside = {e["id"] for e in (read_json(os.path.join(root, "config", "corpus_set_aside.json")) or {}).get("issues", [])}
    want = list(ids or [])
    if from_coverage:
        cov = (read_json(os.path.join(root, RUN, "ocr_coverage.json")) or {}).get("items") or {}
        want += sorted(i for i, r in cov.items() if r.get("status") in statuses
                       or (min_black and (r.get("black") or 0) >= min_black and (not max_black or (r.get("black") or 0) <= max_black)))
    want += [i for i in also if i]
    seen, todo, refused = set(skip), [], []
    for iid in want:
        if iid in seen:
            continue
        seen.add(iid)
        if iid not in sel:
            refused.append((iid, "not in the corpus list"))
        elif iid in aside:
            refused.append((iid, "set aside"))
        elif need_pages and (not os.path.isdir(os.path.join(root, "data", "pages", iid)) or not any(n.lower().endswith((".jpg", ".jpeg", ".png")) for n in os.listdir(os.path.join(root, "data", "pages", iid)))):
            refused.append((iid, "no page images on disk"))
        else:
            todo.append(sel[iid])
    if shard:                                   # (k, n): every n-th issue of the list, from the k-th — for workers side by side
        todo = [m for j, m in enumerate(todo) if j % shard[1] == shard[0]]
    if limit:
        todo = todo[:limit]
    return todo, refused


def keep_before(root, iid):
    """What is there, kept once: a second run on the same issue does not write over the first copy."""
    d = os.path.join(root, WORK, iid, "before")
    if os.path.exists(os.path.join(d, "kept.json")):
        return d, False
    os.makedirs(d, exist_ok=True)
    pairs = [(os.path.join("data", "layout", iid), "layout"), (os.path.join("data", "text", iid, "routeA"), "routeA"),
             (os.path.join("data", "corpus", "state", f"{iid}.json"), "state.json"),
             (os.path.join("data", "assembly_v2", "rules", iid, "articles.json"), "rules_articles.json"),
             (os.path.join("data", "assembly_v2", "rules", iid, "analysis.json"), "rules_analysis.json"),
             (os.path.join("data", "articles", iid, "articles.json"), "live_articles.json"),
             (os.path.join("data", "articles", iid, "published.json"), "live_published.json")]
    kept = []
    for src, name in pairs:
        s, t = os.path.join(root, src), os.path.join(d, name)
        if os.path.isdir(s):
            shutil.copytree(s, t, dirs_exist_ok=True)
            kept.append(name)
        elif os.path.exists(s):
            shutil.copy2(s, t)
            kept.append(name)
    write_json(os.path.join(d, "kept.json"), {"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "kept": kept})
    return d, True


def set_aside_box_data(root, iid):
    """Two things name boxes of the old reading by page and index and must not be applied to a new one: the model's
    decisions (data/assembly_v2/llm/<id>) and the evidence of recurring boxes (box_recurrence/<id>.json, rule R-A).
    Both are moved to the issue's "before" folder — every time an issue is about to be read or assembled anew, not
    once: on 14 December the third trial ran with both back in place (the second trial had given them back to issues
    it did not read), and the three issues were assembled and published with them. A later copy does not replace
    the first. -> what was moved."""
    d = os.path.join(root, WORK, iid, "before")
    os.makedirs(d, exist_ok=True)
    moved = []
    for src, name in ((os.path.join(root, "data", "assembly_v2", "llm", iid), "llm"),
                      (os.path.join(root, RUN, "box_recurrence", f"{iid}.json"), "box_recurrence.json")):
        if os.path.exists(src):
            dst = os.path.join(d, name)
            if os.path.exists(dst):
                dst = os.path.join(d, f"{name}.later-{time.strftime('%Y%m%dT%H%M%S')}")
            shutil.move(src, dst)
            moved.append(os.path.basename(dst))
    return moved


def reimage(root, meta, imager=None, leaves=False):
    """The black page images of an issue made again from its master (--reimage). The cause of the empty readings,
    found on 14 December: a bitonal leaf was saved with the values 0 and 1, a black page (s01c_fetch.normalise_levels
    is the repair). The master was deleted after the run and is fetched again from the archive (size and md5 checked
    by the downloader); the imaging stage writes only the pages that are missing, so the black images are moved to
    the issue's "before" folder and every other page image stays as it is. The master is removed again afterwards."""
    iid = meta["id"]
    black = COV.black_pages(root, iid)
    keep = os.path.join(root, WORK, iid, "before")
    # a run that was cut off between moving the black images away and writing their successors left pages without an
    # image: they are work to do, as much as the black ones (14 December: the weakness named when the run was slow)
    cut_off = []
    if os.path.isdir(os.path.join(keep, "pages_black")):
        for n in sorted(os.listdir(os.path.join(keep, "pages_black"))):
            m = re.fullmatch(r"page_(\d+)\.jpg", n)
            if m and not os.path.exists(os.path.join(root, "data", "pages", iid, n)):
                cut_off.append(int(m.group(1)))
    out = {"black_before": len(black) + len(cut_off)}
    if cut_off:
        out["cut_off_before"] = len(cut_off)
    if not black and not cut_off:
        return out
    moved = []
    for sub in ("pages", "thumbs"):
        os.makedirs(os.path.join(keep, f"{sub}_black"), exist_ok=True)
        for k in black:
            src = os.path.join(root, "data", sub, iid, f"page_{k:04d}.jpg")
            if os.path.exists(src):
                dst = os.path.join(keep, f"{sub}_black", f"page_{k:04d}.jpg")
                shutil.move(src, dst)
                moved.append((dst, src))
    try:
        if imager:
            rec = imager(iid, sorted(black + cut_off))
        else:
            import s01c_fetch as F
            from corpus_lib import mark
            import run_corpus
            del F.NORMALISED[:]
            if leaves:                               # the leaves alone, by range requests; the master is not fetched
                rec = F.image_pages_remote(iid, sorted(black + cut_off))
                out.update(leaf_bytes=rec.get("leaf_bytes"), fetched_bytes=rec.get("fetched_bytes"), requests=rec.get("requests"))
            else:
                dl = F.fetch_issue(meta)
                rec = F.image_issue(iid)
                mark(iid, "imaged", **rec, reimaged=len(black) + len(cut_off))
                out.update(master=dl.get("master"), master_bytes=(dl.get("files") or {}).get("master", {}).get("bytes"))
                run_corpus.remove_master(iid)
            out.update(normalised=len(F.NORMALISED), decoded_as=[list(x) for x in F.NORMALISED[:1]])
    except Exception:
        for dst, src in moved:                       # the page numbering must stay whole: the black images go back
            if not os.path.exists(src):
                shutil.move(dst, src)
        raise
    out["pages"] = (rec or {}).get("pages")
    out["page_numbers"] = sorted(black + cut_off)
    still = [k for k in cut_off + black if not os.path.exists(os.path.join(root, "data", "pages", iid, f"page_{k:04d}.jpg"))]
    out["black_after"] = len(COV.black_pages(root, iid)) + len(still)
    return out


def image_whole(root, meta, imager=None):
    """The whole item imaged anew from its master (--image-anew): for an item that was never imaged (a master the
    imaging could not unpack on 17 October) and for one imaged with files that are not pages (the Argosy All-Story
    Weekly of 4 November 1922: 187 thumbnails of a viewer before the 187 pages). Everything that is numbered by page
    — page images, thumbs, the layout, the text — is moved into the item's "before" folder (nothing is deleted), the
    master is fetched again, imaged and removed. A failure puts back what was moved."""
    iid = meta["id"]
    keep = os.path.join(root, WORK, iid, "before", "whole-" + time.strftime("%Y%m%dT%H%M%S"))
    k = 1
    while os.path.exists(keep):                              # a second imaging within the second: never into the first one's folder
        k += 1
        keep = os.path.join(root, WORK, iid, "before", "whole-" + time.strftime("%Y%m%dT%H%M%S") + f"-{k}")
    pairs = [(os.path.join(root, "data", sub, iid), sub) for sub in ("pages", "thumbs", "layout", "text")]
    out = {"pages_before": len([n for n in os.listdir(pairs[0][0]) if n.endswith(".jpg")]) if os.path.isdir(pairs[0][0]) else 0}
    moved = []
    for src, name in pairs:
        if os.path.isdir(src) and os.listdir(src):
            os.makedirs(keep, exist_ok=True)
            shutil.move(src, os.path.join(keep, name))
            moved.append((os.path.join(keep, name), src))
    out["moved"] = [os.path.basename(d) for d, _s in moved]
    try:
        if imager:
            rec = imager(iid)
        else:
            import s01c_fetch as F
            from corpus_lib import mark
            import run_corpus
            dl = F.fetch_issue(meta)
            rec = F.image_issue(iid)
            mark(iid, "imaged", **rec, imaged_anew=True)
            out.update(master=dl.get("master"), master_bytes=(dl.get("files") or {}).get("master", {}).get("bytes"))
            run_corpus.remove_master(iid)
    except Exception:
        for dst, src in moved:
            shutil.rmtree(src, ignore_errors=True)               # what a failed imaging began
            shutil.move(dst, src)
        raise
    out["pages"] = (rec or {}).get("pages")
    if (rec or {}).get("lost_pages"):
        out["lost_pages"] = [x["page"] for x in rec["lost_pages"]]
    return out


def reset_state(root, iid, read_rec, redo=REDO):
    """The state file after a second reading: "read" is the new record; the later stages are to be done again. With
    read_rec None (--reassemble-only) the reading stays and only the stages of `redo` are taken out."""
    p = os.path.join(root, "data", "corpus", "state", f"{iid}.json")
    st = read_json(p) or {"id": iid, "stages": {}, "errors": []}
    before = st.setdefault("before_reread", {})
    for k in (("read",) if read_rec else ()) + tuple(redo):
        if k in st["stages"]:
            before.setdefault(k, st["stages"][k])               # the first reading's records are kept, once
            if k != "read":
                del st["stages"][k]
    if read_rec:
        st["stages"]["read"] = read_rec
    write_json(p, st)
    return st


def read_one(root, iid, server, timeout=3600, runner=None):
    """s02 --force for one issue through the server. -> seconds. `runner` replaces the subprocess in the selftest."""
    t0 = time.time()
    if runner:
        runner(iid)
    else:
        env = os.environ.copy()
        env.update(PULP_ISSUES=os.path.join("config", "corpus_issues.json"), SURYA_INFERENCE_URL=server, SURYA_INFERENCE_KEEP_ALIVE="true")
        env.setdefault("VLLM_GPU_TYPE", "h100")
        r = subprocess.run([sys.executable, os.path.join(root, "pipeline", "s02_layout_ocr.py"), "--issue", iid, "--force"], cwd=root, env=env,
                           capture_output=True, text=True, timeout=timeout)
        if r.returncode != 0:
            raise RuntimeError(f"s02 exit {r.returncode}: {(r.stderr or r.stdout)[-500:]}")
    return round(time.time() - t0, 1)


def repair_pages(root, meta, server, imager=None, reader=None, cleaner=None):
    """--pages-only: an item with a few black page images. The black images are made again from their leaves (taken
    out of the master on the archive by range requests), those pages alone are read, and the item is cleaned and
    lemmatised; the layout of every other page stays, so the boxes that the item's records, people's corrections,
    the model's decisions and the recurrence evidence name are untouched — nothing is set aside. The assembly is not
    made here: it goes in through the continuity guard (scripts/upgrade_continuity.py --force), which holds an item
    people have corrected. So an item corrected by people is repaired too."""
    iid = meta["id"]
    rec = {"id": iid, "ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "server": server, "mode": "pages"}
    b = COV.one((iid, root))[1] or {}
    rec["before"] = {k: b.get(k) for k in ("pages", "empty", "black", "longest_run", "text_bytes", "ia_bytes", "ratio", "status")}
    keep_before(root, iid)
    try:
        rec["imaging"] = reimage(root, meta, imager=imager, leaves=True)
    except Exception as e:
        rec["result"] = f"imaging failed: {type(e).__name__}: {str(e)[:400]}"
        return rec
    pages = rec["imaging"].get("page_numbers") or []
    if not rec["imaging"]["black_before"]:
        rec["result"] = "no black page images: nothing done"
        return rec
    if rec["imaging"].get("black_after", 0):
        rec["result"] = "black page images remain: not read"
        return rec
    try:
        t0 = time.time()
        if reader:
            rec["regions"] = reader(iid, pages)
        else:
            os.environ.update(PULP_ISSUES=os.path.join("config", "corpus_issues.json"), SURYA_INFERENCE_URL=server, SURYA_INFERENCE_KEEP_ALIVE="true")
            os.environ.setdefault("VLLM_GPU_TYPE", "h100")
            import s02_layout_ocr as S2
            rec["regions"] = {str(k): v for k, v in S2.read_pages(iid, pages).items()}
        rec["seconds"] = round(time.time() - t0, 1)
    except Exception as e:
        rec["result"] = f"reading the pages failed: {type(e).__name__}: {str(e)[:400]}"
        return rec
    try:
        if cleaner:
            cleaner(iid)
        else:
            import s04_rules
            import s04b_lemma
            from corpus_lib import mark
            s04_rules.run_issue(iid, "routeA")
            mark(iid, "cleaned", pages_reread=len(pages))
            r = s04b_lemma.run_issue(iid, "routeA")
            mark(iid, "lemmatized", **(r or {}))
    except Exception as e:
        rec["result"] = f"read; cleaning failed: {type(e).__name__}: {str(e)[:300]}"
        return rec
    a = COV.one((iid, root))[1] or {}
    rec["after"] = {k: a.get(k) for k in ("pages", "empty", "black", "longest_run", "text_bytes", "ratio", "status")}
    rec["result"] = "pages repaired: for the assembly through the guard"
    return rec


def read_anew(root):
    """The items the re-reading read anew and took through to their records (not the ones repaired page by page): the
    ids of report.jsonl whose last whole reading ended in an assembly. For the second assembly after the recount."""
    last = {}
    try:
        for l in open(os.path.join(root, WORK, "report.jsonl"), encoding="utf-8"):
            r = json.loads(l)
            if r.get("mode") != "pages" and r.get("result"):
                if r["result"].startswith(("read and assembled", "assembled again")):
                    last[r["id"]] = True
    except OSError:
        pass
    return sorted(last)


def assemble_again(root, meta, post=None, from_clean=False, keep_box_data=False):
    """--reassemble-only: the assembly of an issue made again from the reading it has, with the old box data out of the
    way (the three issues of the third trial of 14 December). With --from-clean the cleaning and the lemmatising are
    done again too: for an issue that was read anew and not taken further."""
    iid = meta["id"]
    # keep_box_data: after the recount of recurring boxes the evidence names the boxes of the new reading and is to be
    # used, not set aside (the second assembly of the items read anew)
    rec = {"id": iid, "ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "set_aside": [] if keep_box_data else set_aside_box_data(root, iid)}
    reset_state(root, iid, None, redo=REDO if from_clean else ("assembled", "linked"))
    if post is None:
        import run_corpus
        post = run_corpus._post_job
    _, stage, err = post(iid, meta)
    st = (read_json(os.path.join(root, "data", "corpus", "state", f"{iid}.json")) or {}).get("stages", {})
    rec["records"], rec["story_records"] = (st.get("assembled") or {}).get("records"), (st.get("assembled") or {}).get("story_records")
    rec["result"] = f"{stage} failed: {err[:300]}" if err else "assembled again"
    return rec


def reread(root, meta, server, assemble=True, allow_corrected=False, runner=None, post=None, log=print, do_reimage=False, imager=None, image_anew=False):
    iid = meta["id"]
    rec = {"id": iid, "ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "server": server}
    if corrected(root, iid) and not allow_corrected:
        rec["result"] = "refused: corrected by people"
        return rec
    b = COV.one((iid, root))[1] or {}
    rec["before"] = {k: b.get(k) for k in ("pages", "empty", "black", "longest_run", "text_bytes", "ia_bytes", "ratio", "status")}
    keep_before(root, iid)
    if image_anew:
        try:
            rec["imaging"] = image_whole(root, meta, imager=imager)
        except Exception as e:
            rec["result"] = f"imaging failed: {type(e).__name__}: {str(e)[:400]}"
            return rec
        if not rec["imaging"].get("pages"):
            rec["result"] = "imaging gave no pages: not read"
            return rec
    elif do_reimage:
        try:
            rec["imaging"] = reimage(root, meta, imager=imager)
        except Exception as e:
            rec["result"] = f"imaging failed: {type(e).__name__}: {str(e)[:400]}"
            return rec
        if not rec["imaging"]["black_before"]:
            rec["result"] = "no black page images: nothing done"      # also an issue repaired by an earlier run
            return rec
        if rec["imaging"].get("black_after", 0) >= rec["imaging"]["black_before"]:
            rec["result"] = "black page images remain: not read"
            return rec
    rec["set_aside"] = set_aside_box_data(root, iid)
    try:
        secs = read_one(root, iid, server, runner=runner)
    except Exception as e:
        rec["result"] = f"reading failed: {type(e).__name__}: {str(e)[:400]}"
        return rec
    a = COV.one((iid, root))[1] or {}
    rec["after"] = {k: a.get(k) for k in ("pages", "empty", "black", "longest_run", "text_bytes", "ratio", "status")}
    rec["seconds"], rec["seconds_per_page"] = secs, round(secs / a["pages"], 2) if a.get("pages") else None
    # Once an item has been read anew it is always taken through to its records: the layout on disk is the new
    # reading, and records of the old one must not stay over it. What the reading achieved is said in the result.
    # (14 December: "not assembled" was the rule for a reading that came back failed or no better; it left a book of
    # 1931 and The English Illustrated Magazine of 1899 — black leaves made again, blank when read — with old records
    # over a new reading, finished by hand with --reassemble-only --from-clean.)
    note = ""
    if a.get("status") == "recognition_failed":
        note = " (recognition_failed again)"
    elif b.get("empty") and (a.get("empty") or 0) >= b["empty"]:
        note = " (as many pages without output as before)"
    reset_state(root, iid, {"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "pages": a.get("pages"), "seconds": secs, "server": server, "reread": True})
    if not assemble:
        rec["result"] = "read" + note
        return rec
    if post is None:
        import run_corpus
        post = run_corpus._post_job
    _, stage, err = post(iid, meta)
    if err:
        rec["result"] = f"read; {stage} failed: {err[:300]}"
        return rec
    st = (read_json(os.path.join(root, "data", "corpus", "state", f"{iid}.json")) or {}).get("stages", {})
    rec["records"], rec["story_records"] = (st.get("assembled") or {}).get("records"), (st.get("assembled") or {}).get("story_records")
    rec["result"] = "read and assembled" + note
    return rec


def line(r):
    b, a = r.get("before") or {}, r.get("after") or {}
    im = r.get("imaging") or {}
    if r.get("mode") == "pages":
        reg = r.get("regions") or {}
        return (f"{r['id']}: {r.get('result')} | black images {im.get('black_before')} -> {im.get('black_after', '-')} | pages read {len(reg)}, with text {sum(1 for v in reg.values() if v)} | "
                f"fetched {round((im.get('fetched_bytes') or 0) / 1e6, 1)} MB | without output {b.get('empty')} -> {a.get('empty')} | text against the archive's {b.get('ratio')} -> {a.get('ratio')}")
    if "pages_before" in im:
        return (f"{r['id']}: {r.get('result')} | imaged anew: pages {im.get('pages_before')} -> {im.get('pages')}"
                f"{' | lost at the archive, written blank: pages ' + str(im['lost_pages']) if im.get('lost_pages') else ''} | without output {b.get('empty')} -> {a.get('empty')} | "
                f"text {b.get('text_bytes')} -> {a.get('text_bytes')} bytes | {r.get('seconds_per_page')} s a page | records {r.get('records')}, stories {r.get('story_records')}")
    return (f"{r['id']}: {r.get('result')} | pages {a.get('pages', b.get('pages'))} | black images {im.get('black_before', b.get('black'))} -> {im.get('black_after', '-')}"
            f"{' (decoded as ' + str(im['decoded_as'][0]) + ')' if im.get('decoded_as') else ''} | without output {b.get('empty')} -> {a.get('empty')} | text against the archive's "
            f"{b.get('ratio')} -> {a.get('ratio')} | {r.get('seconds_per_page')} s a page | records {r.get('records')}, stories {r.get('story_records')}")


def selftest():
    root = tempfile.mkdtemp(prefix="reread-")
    try:
        def put(rel, obj):
            p = os.path.join(root, rel)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w", encoding="utf-8") as f:
                f.write(obj if isinstance(obj, str) else json.dumps(obj))

        def layout(iid, empties, n=12):
            for k in range(1, n + 1):
                e = k in empties
                put(f"data/layout/{iid}/page_{k:04d}.json", {"page": k, "regions": [] if e else [{"label": "Text", "text": "x" * 300}]})
                put(f"data/text/{iid}/routeA/page_{k:04d}.txt", "" if e else "x" * 400)
                put(f"data/pages/{iid}/page_{k:04d}.jpg", "jpg")
        ids = ("a_failed", "b_corrected", "c_aside", "d_stillfailed")
        put("config/corpus_issues.json", {"issues": [{"id": i, "magazine": "M", "cover_date": "1930-01"} for i in ids] + [{"id": "e_nopages", "magazine": "M"}]})
        put("config/corpus_set_aside.json", {"issues": [{"id": "c_aside"}]})
        for i in ids:
            layout(i, set(range(2, 13)))
            put(f"data/corpus/state/{i}.json", {"id": i, "stages": {"downloaded": {"files": {"djvu_txt": {"bytes": 4000}}}, "imaged": {}, "read": {"ts": "2026-10-06T05:27:22", "seconds": 1.2},
                                                                    "cleaned": {}, "lemmatized": {}, "assembled": {"records": 2}, "linked": {}}, "errors": []})
            put(f"data/assembly_v2/rules/{i}/articles.json", {"articles": []})
            put(f"data/assembly_v2/llm/{i}/pages.jsonl", "{}\n")
            put(f"{RUN}/box_recurrence/{i}.json", {"1:3": {"share": 0.9}})
        put("data/annotations/b_corrected.jsonl", '{"action": "verify"}\n')
        put(f"{RUN}/ocr_coverage.json", {"items": {i: {"status": "recognition_failed"} for i in ids + ("e_nopages",)}})
        todo, refused = selection(root, from_coverage=True, also=["zz_unknown", "a_failed"])
        assert [m["id"] for m in todo] == ["a_failed", "b_corrected", "d_stillfailed"], todo
        assert dict(refused) == {"c_aside": "set aside", "e_nopages": "no page images on disk", "zz_unknown": "not in the corpus list"}

        def good(iid):
            layout(iid, {7})

        def post(iid, meta):
            p = os.path.join(root, "data", "corpus", "state", f"{iid}.json")
            st = json.load(open(p))
            assert "cleaned" not in st["stages"] and "assembled" not in st["stages"] and st["stages"]["read"]["reread"] is True
            st["stages"]["assembled"] = {"records": 40, "story_records": 9}
            json.dump(st, open(p, "w"))
            return iid, "assembled", None
        r = reread(root, todo[0], "http://x/v1", runner=good, post=post)
        assert r["result"] == "read and assembled" and r["before"]["status"] == "recognition_failed" and r["after"]["status"] == "complete" and r["story_records"] == 9, r
        st = json.load(open(os.path.join(root, "data/corpus/state/a_failed.json")))
        assert st["before_reread"]["read"]["ts"] == "2026-10-06T05:27:22" and st["before_reread"]["assembled"] == {"records": 2} and "linked" not in st["stages"]
        d = os.path.join(root, WORK, "a_failed", "before")
        assert json.load(open(os.path.join(d, "layout", "page_0002.json")))["regions"] == [] and os.path.isdir(os.path.join(d, "llm"))
        assert r["set_aside"] == ["llm", "box_recurrence.json"]
        assert not os.path.exists(os.path.join(root, RUN, "box_recurrence", "a_failed.json")) and os.path.exists(os.path.join(d, "box_recurrence.json"))
        assert os.path.exists(os.path.join(root, RUN, "box_recurrence", "b_corrected.json"))
        assert not os.path.exists(os.path.join(root, "data/assembly_v2/llm/a_failed")) and os.path.getsize(os.path.join(d, "routeA", "page_0002.txt")) == 0
        assert reread(root, todo[1], "http://x/v1", runner=good, post=post)["result"] == "refused: corrected by people"
        assert os.path.isdir(os.path.join(root, "data/assembly_v2/llm/b_corrected"))                    # a refused issue is not touched
        from PIL import Image

        def blacken(iid, pages, level=1):
            for k in pages:
                for sub in ("pages", "thumbs"):
                    os.makedirs(os.path.join(root, "data", sub, iid), exist_ok=True)
                    Image.new("L", (300, 440), level).save(os.path.join(root, "data", sub, iid, f"page_{k:04d}.jpg"), "JPEG")
        blacken("d_stillfailed", range(2, 13))

        def imager(iid, black):
            assert black == list(range(2, 13)) and not os.path.exists(os.path.join(root, "data", "pages", iid, "page_0002.jpg"))
            blacken(iid, black, level=235)
            return {"pages": 12}
        r = reread(root, todo[2], "http://x/v1", runner=good, post=post, do_reimage=True, imager=imager)
        assert r["result"] == "read and assembled" and {k: r["imaging"][k] for k in ("black_before", "pages", "black_after")} == {"black_before": 11, "pages": 12, "black_after": 0} and "black images 11 -> 0" in line(r), r
        kept = os.path.join(root, WORK, "d_stillfailed", "before")
        assert len(os.listdir(os.path.join(kept, "pages_black"))) == 11 and len(os.listdir(os.path.join(kept, "thumbs_black"))) == 11
        layout("d_stillfailed", set(range(2, 13)))
        blacken("d_stillfailed", range(2, 13))

        def broken(iid, black):
            raise RuntimeError("the archive does not answer")
        r = reread(root, todo[2], "http://x/v1", runner=good, post=post, do_reimage=True, imager=broken)
        assert r["result"].startswith("imaging failed: RuntimeError: the archive") and COV.black_pages(root, "d_stillfailed") == list(range(2, 13))   # put back
        r = reread(root, todo[2], "http://x/v1", runner=lambda iid: None, post=post, do_reimage=True, imager=lambda iid, black: blacken(iid, black) or {"pages": 12})
        assert r["result"] == "black page images remain: not read", r
        r = reread(root, todo[2], "http://x/v1", runner=lambda iid: None, post=post)
        assert r["result"] == "read and assembled (recognition_failed again)" and r["story_records"] == 9, r
        layout("a_failed", {3, 4, 5})
        r3 = reread(root, todo[0], "http://x/v1", runner=lambda iid: None, post=post)
        assert r3["result"] == "read and assembled (as many pages without output as before)", r3
        blacken("a_failed", [3, 4, 5])                                   # three black leaves that are blank when made again
        r4 = reread(root, todo[0], "http://x/v1", runner=lambda iid: None, post=post, do_reimage=True, imager=lambda iid, black: blacken(iid, black, level=250) or {"pages": 12})
        assert r4["result"].startswith("read and assembled") and r4["after"]["empty"] == 3 and r4["imaging"]["black_after"] == 0, r4
        st4 = json.load(open(os.path.join(root, "data/corpus/state/a_failed.json")))
        st4["stages"].update(cleaned={}, lemmatized={}); json.dump(st4, open(os.path.join(root, "data/corpus/state/a_failed.json"), "w"))
        seen = []
        assemble_again(root, todo[0], post=lambda iid, meta: (seen.append(sorted(json.load(open(os.path.join(root, "data/corpus/state/a_failed.json")))["stages"])), (iid, "assembled", None))[1], from_clean=True)
        assert "cleaned" not in seen[0] and "lemmatized" not in seen[0] and "read" in seen[0], seen
        good("a_failed")
        r2 = reread(root, todo[0], "http://x/v1", runner=good, post=post)                                # a second run keeps the first copy
        assert json.load(open(os.path.join(d, "layout", "page_0002.json")))["regions"] == [] and r2["before"]["status"] == "complete"
        assert json.load(open(os.path.join(root, "data/corpus/state/a_failed.json")))["before_reread"]["read"]["ts"] == "2026-10-06T05:27:22"
        assert "without output 11 -> 1" in line(r)
        # --pages-only: three black leaves of an item whose other pages are read; nothing set aside, no assembly
        layout("b_corrected", {4, 5, 9})
        blacken("b_corrected", [4, 5])
        put("data/assembly_v2/llm/b_corrected/pages.jsonl", "{}\n")

        def page_reader(iid, pages):
            assert pages == [4, 5]
            for k in pages:
                put(f"data/layout/{iid}/page_{k:04d}.json", {"page": k, "regions": [{"label": "Text", "text": "y" * 300}]})
                put(f"data/text/{iid}/routeA/page_{k:04d}.txt", "y" * 400)
            return {4: 1, 5: 1}
        cleaned = []
        rp = repair_pages(root, todo[1], "http://x/v1", imager=lambda iid, black: blacken(iid, black, level=240) or {"pages": 2}, reader=page_reader, cleaner=cleaned.append)
        assert rp["result"].startswith("pages repaired") and rp["before"]["empty"] == 3 and rp["after"]["empty"] == 1 and cleaned == ["b_corrected"], rp
        assert os.path.isdir(os.path.join(root, "data/assembly_v2/llm/b_corrected")) and "set_aside" not in rp        # the old boxes stand: nothing moved
        assert "pages read 2, with text 2" in line(rp) and json.load(open(os.path.join(root, "data/layout/b_corrected/page_0003.json")))["regions"]
        assert repair_pages(root, todo[1], "http://x/v1", imager=None, reader=page_reader, cleaner=cleaned.append)["result"] == "no black page images: nothing done"
        put(f"{RUN}/ocr_coverage.json", {"items": {"a_failed": {"status": "complete", "black": 9}, "b_corrected": {"status": "complete", "black": 2},
                                                  "d_stillfailed": {"status": "complete", "black": 0}}})
        t4, _ = selection(root, from_coverage=True, statuses=(), min_black=1, max_black=7)
        assert [m["id"] for m in t4] == ["b_corrected"], t4
        put(f"{RUN}/ocr_coverage.json", {"items": {"a_failed": {"status": "complete", "black": 9}, "b_corrected": {"status": "complete", "black": 2},
                                                  "d_stillfailed": {"status": "recognition_failed", "black": 0}}})
        t2, _ = selection(root, from_coverage=True, min_black=8, skip=["d_stillfailed"])
        assert [m["id"] for m in t2] == ["a_failed"]
        t3 = [[m["id"] for m in selection(root, ids=["a_failed", "b_corrected", "d_stillfailed"], shard=(k, 2))[0]] for k in (0, 1)]
        assert t3 == [["a_failed", "d_stillfailed"], ["b_corrected"]], t3
        # a run cut off after the black images were moved away: the pages without an image are done by the next run
        layout("d_stillfailed", set(range(2, 13)))
        blacken("d_stillfailed", range(2, 13))
        for k in range(2, 13):
            for sub in ("pages", "thumbs"):
                os.replace(os.path.join(root, "data", sub, "d_stillfailed", f"page_{k:04d}.jpg"), os.path.join(root, WORK, "d_stillfailed", "before", f"{sub}_black", f"page_{k:04d}.jpg"))
        assert COV.black_pages(root, "d_stillfailed") == []
        rc = reread(root, todo[2], "http://x/v1", runner=good, post=post, do_reimage=True, imager=lambda iid, black: blacken(iid, black, level=235) or {"pages": 12})
        assert rc["result"] == "read and assembled" and rc["imaging"]["black_before"] == 11 and rc["imaging"]["cut_off_before"] == 11 and rc["imaging"]["black_after"] == 0, rc
        put("data/assembly_v2/llm/a_failed/pages.jsonl", "{}\n")                 # the model's records, back in place as after the second trial
        ra = assemble_again(root, todo[0], post=lambda iid, meta: (iid, "assembled", None))
        assert ra["result"] == "assembled again" and ra["set_aside"][0].startswith("llm.later-") and not os.path.exists(os.path.join(root, "data/assembly_v2/llm/a_failed"))
        assert os.path.isdir(os.path.join(d, "llm")) and "read" in json.load(open(os.path.join(root, "data/corpus/state/a_failed.json")))["stages"]
        put(f"{RUN}/box_recurrence/a_failed.json", {"2:0": {"share": 0.9}})        # counted again over the new reading
        rk = assemble_again(root, todo[0], post=lambda iid, meta: (iid, "assembled", None), keep_box_data=True)
        assert rk["set_aside"] == [] and os.path.exists(os.path.join(root, RUN, "box_recurrence", "a_failed.json"))
        put(f"{WORK}/report.jsonl", "\n".join(json.dumps(x) for x in [
            {"id": "a_failed", "result": "read and assembled"}, {"id": "b_corrected", "result": "pages repaired: for the assembly through the guard", "mode": "pages"},
            {"id": "d_stillfailed", "result": "read and assembled (recognition_failed again)"}, {"id": "zz", "result": "refused: corrected by people"}]) + "\n")
        assert read_anew(root) == ["a_failed", "d_stillfailed"]
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("selftest ok")
    return True


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--server", help="the reading server, e.g. http://127.0.0.1:8025/v1")
    ap.add_argument("--issues", default="", help="comma-separated ids")
    ap.add_argument("--from-coverage", action="store_true", help="the issues of ocr_coverage.json with --status")
    ap.add_argument("--status", default="recognition_failed", help="comma-separated OCR statuses for --from-coverage")
    ap.add_argument("--min-black", type=int, default=0, help="with --from-coverage: also the items with this many black page images or more")
    ap.add_argument("--skip", default="", help="ids to leave out, comma-separated")
    ap.add_argument("--shard", default="", help="k/n: this worker takes every n-th issue of the list, from the k-th (0-based); n workers side by side take it all")
    ap.add_argument("--reassemble-only", action="store_true", help="no imaging, no reading: the assembly again, with the old box data set aside")
    ap.add_argument("--from-clean", action="store_true", help="with --reassemble-only: clean and lemmatise again first")
    ap.add_argument("--keep-box-data", action="store_true", help="with --reassemble-only: leave the recurrence evidence and the model's decisions in place "
                    "(after scripts/box_recurrence.py has counted the boxes of the new reading)")
    ap.add_argument("--from-report", action="store_true", help="the items report.jsonl says were read anew and assembled")
    ap.add_argument("--pages-only", action="store_true", help="black page images made again from their leaves, those pages read, the item cleaned and lemmatised; "
                    "no assembly (it goes through scripts/upgrade_continuity.py --force); writes the ids to --repaired")
    ap.add_argument("--max-black", type=int, default=0, help="with --from-coverage --min-black: only the items with at most this many black page images")
    ap.add_argument("--repaired", default=os.path.join(WORK, "pages-repaired.json"), help="the JSON list of the items --pages-only repaired")
    ap.add_argument("--also", default="", help="more ids, comma-separated")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--no-assemble", action="store_true", help="read and measure only")
    ap.add_argument("--reimage", action="store_true", help="first make the black page images again from the master (fetched again from the archive)")
    ap.add_argument("--image-anew", action="store_true", help="the whole item imaged anew from its master (pages, thumbs, layout and text moved to its before folder), "
                    "then read and assembled: for an item never imaged, or imaged with files that are not pages")
    ap.add_argument("--allow-corrected", action="store_true")
    ap.add_argument("--plan", action="store_true", help="print what would be read; touch nothing")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        sys.exit(0 if selftest() else 1)
    if not os.path.exists(os.path.join(ROOT, "config", "corpus_issues.json")):
        sys.exit("STOP: config/corpus_issues.json is not here: the corpus list and its data are on the server")
    todo, refused = selection(ROOT, [x for x in a.issues.split(",") if x] + (read_anew(ROOT) if a.from_report else []), a.from_coverage, tuple(a.status.split(",")), a.also.split(","), a.limit,
                              min_black=a.min_black, skip=[x for x in a.skip.split(",") if x],
                              shard=tuple(int(x) for x in a.shard.split("/")) if a.shard else None, max_black=a.max_black, need_pages=not a.image_anew)
    for iid, why in refused:
        print(f"refused: {iid}: {why}")
    held = [m["id"] for m in todo if corrected(ROOT, m["id"])] if not a.pages_only else []
    print(f"{'to assemble again' if a.reassemble_only else 'to repair page by page' if a.pages_only else 'to read'}: {len(todo)} issues, {sum(len(os.listdir(d)) for d in (os.path.join(ROOT, 'data', 'pages', m['id']) for m in todo) if os.path.isdir(d)):,} page images"
          + (f"; corrected by people (refused unless --allow-corrected): {held}" if held else ""))
    if a.plan:
        for m in todo:
            print(" ", m["id"])
        return
    if not a.server and not a.reassemble_only:
        sys.exit("give --server")
    if os.path.exists(os.path.join(ROOT, "data", "corpus", "CONTINUITY_UPGRADE")):
        sys.exit("STOP: CONTINUITY_UPGRADE is set: an upgrade of the assembly is under way")
    from corpus_lib import event
    rep = os.path.join(ROOT, WORK, "report.jsonl")
    os.makedirs(os.path.dirname(rep), exist_ok=True)
    counts = {}
    repaired = list(read_json(os.path.join(ROOT, a.repaired)) or []) if a.pages_only else []
    for k, m in enumerate(todo, 1):
        if os.path.exists(os.path.join(ROOT, "data", "corpus", "STOP_REREAD")):
            print("STOP_REREAD is there: stopped before", m["id"])
            break
        if a.pages_only:
            r = repair_pages(ROOT, m, a.server)
            if r["result"].startswith("pages repaired"):
                repaired.append(m["id"])
                write_json(os.path.join(ROOT, a.repaired), sorted(set(repaired)))
        elif a.reassemble_only:
            r = {"result": "refused: corrected by people", "id": m["id"]} if corrected(ROOT, m["id"]) and not a.allow_corrected else assemble_again(ROOT, m, from_clean=a.from_clean, keep_box_data=a.keep_box_data)
        else:
            r = reread(ROOT, m, a.server, assemble=not a.no_assemble, allow_corrected=a.allow_corrected, do_reimage=a.reimage, image_anew=a.image_anew)
        with open(rep, "a", encoding="utf-8") as f:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
        event("reread", issue=m["id"], result=r.get("result"), before=(r.get("before") or {}).get("empty"), after=(r.get("after") or {}).get("empty"))
        counts[r["result"].split(":")[0]] = counts.get(r["result"].split(":")[0], 0) + 1
        print(f"[{k}/{len(todo)}] " + line(r), flush=True)
    print("REREAD-DONE", counts)


if __name__ == "__main__":
    main()
