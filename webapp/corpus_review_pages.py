"""The corpus review (site v0.31.0, 30 November 2026): one workroom page for what is still to be decided about the
corpus before it is frozen. It takes the place of the two tabs "Not a magazine?" and "Fiction magazine?" (Sujin Kang,
30 November: one window, in the order of the work).

Two questions are asked of an item, and they are kept apart — on /review/fiction one button row held both, so an issue
could not be said to be a fiction magazine AND badly assembled:

  KIND      what the item is: FICTION MAGAZINE (it stays), BOOK, BOUND VOLUME (they stay, labelled), or why it leaves the
            corpus — NOT FICTION, COMIC, OUTSIDE THE PERIOD, NOT A TEXT, EXCERPT, NOT ENGLISH — or ? (not sure).
            One line per click in data/review/nonmagazine_review.jsonl, the log scripts/apply_kinds.py reads.
  ASSEMBLY  a mark, independent of the kind: "stories read as features" on or off, with a note.
            data/review/assembly_flags.jsonl. The earlier ASSEMBLY clicks of /review/fiction (a decision "assembly" in
            the kind log) are read as: the mark is on, and the item stays a fiction magazine unless a kind says otherwise.

Four queues, in the order of the work:

  /review/corpus?queue=kind       1  the titles with issues whose kind is undecided; a title opens with its issues
  /review/corpus?queue=assembly   2  the listed issues that stay in the corpus: the reading sample of long features
                                     (story / true story / article / department / cannot tell — data/review/
                                     feature_reading.jsonl), and the issues with a guess at the cause
  /review/corpus?queue=apply      3  what is decided and not yet applied to the corpus; titles of one family decided
                                     differently
  /review/corpus?queue=applied    4  what was applied, by date (config/corpus_set_aside.json)
  /review/corpus?title=<name>     one title

Nothing in the corpus changes by a click: the apply step is run from a paste, after the list of queue 3 is confirmed.
The table is the one scripts/kind_review_table.py writes (data/corpus/p52-2026-10-16/kind_review.json).

Bound to the site's helpers with bind(globals()) from app.py, like the other page modules.
"""
import html
import json
import os
import re
import time
import urllib.parse
from collections import Counter, defaultdict

_G = {}
_CACHE = {}
KINDS = {"magazine": "fiction magazine", "book": "book", "volume": "bound volume"}
REASONS = {"not_fiction": "not a fiction magazine", "true_story": "true-story magazine", "comic": "comic", "outside": "outside the period", "not_text": "not a text",
           "excerpt": "excerpt of a magazine", "not_english": "not English"}
DECISIONS = {**KINDS, **REASONS, "?": "not sure"}
BUTTONS = (("magazine", "FICTION MAGAZINE", "m"), ("not_fiction", "NOT FICTION", "o"), ("true_story", "TRUE-STORY MAGAZINE", "o"), ("comic", "COMIC", "o"), ("outside", "OUTSIDE", "o"),
           ("not_text", "NOT A TEXT", "o"), ("excerpt", "EXCERPT", "o"), ("not_english", "NOT ENGLISH", "o"), ("book", "BOOK", "k"),
           ("volume", "VOLUME", "k"), ("?", "?", ""))
READINGS = (("story", "STORY"), ("true_story", "TRUE STORY"), ("article", "ARTICLE"), ("department", "DEPARTMENT"), ("unclear", "CANNOT TELL"))
FLAG = "stories_as_features"
QUEUES = ("kind", "assembly", "apply", "applied")
# titles of one family that should be decided by one rule: the true-crime magazines (Sujin Kang kept True Detective
# Mysteries in October and set Real Detective, Startling Detective and True Crime Detective aside on 30 November)
TRUE_CRIME = re.compile(r"\b(detective|crime|police|confessions|cases)\b", re.I), re.compile(r"\b(true|real|actual|official|inside|front page|startling|amazing|complete|women in)\b", re.I)


def bind(g):
    _G.update(g)


def _esc(s):
    return _G["esc"](s)


def _p(*parts):
    return os.path.join(_G["DATA"], *parts)


def table_path():
    return _p("corpus", "p52-2026-10-16", "kind_review.json")


def kind_log():
    return _p("review", "nonmagazine_review.jsonl")


def flag_log():
    return _p("review", "assembly_flags.jsonl")


def reading_log():
    return _p("review", "feature_reading.jsonl")


def set_aside_path():
    return os.path.join(_G.get("ROOT") or os.path.dirname(_G["DATA"]), "config", "corpus_set_aside.json")


def _cached(path, loader):
    try:
        st = os.stat(path)
        sig = (st.st_mtime, st.st_size)
    except OSError:
        return None
    if (_CACHE.get(path) or (None,))[0] != sig:
        try:
            _CACHE[path] = (sig, loader(path))
        except Exception:
            return None
    return _CACHE[path][1]


def _jsonl(p):
    rows = []
    for line in open(p, encoding="utf-8"):
        try:
            rows.append(json.loads(line))
        except Exception:
            pass
    return rows


def _append(path, row):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    _CACHE.pop(path, None)


def table():
    return _cached(table_path(), lambda p: json.load(open(p, encoding="utf-8")))


def kinds():
    """id -> the latest kind line, exactly as scripts/apply_kinds.py reads the log (it does not read "assembly"). An
    item with no kind line, or only "?", and an earlier ASSEMBLY click reads as a fiction magazine (implied: the click
    meant "it stays, and is badly assembled"); the apply step leaves such an item where it is, which is the same."""
    out = {}
    for r in _cached(kind_log(), _jsonl) or []:                 # in the order written
        if not r.get("id"):
            continue
        if r.get("decision") in DECISIONS:
            out[r["id"]] = r
        elif r.get("decision") == "assembly" and (r["id"] not in out or out[r["id"]]["decision"] == "?" or out[r["id"]].get("implied")):
            out[r["id"]] = dict(r, decision="magazine", implied=True)
    return out


def conflicts():
    """Items with a reason to leave the corpus AND a later ASSEMBLY click ("it stays"): the apply step would set them
    aside. Shown in step 3 until a kind is clicked again."""
    last_reason, out = {}, {}
    for r in _cached(kind_log(), _jsonl) or []:
        if not r.get("id"):
            continue
        if r.get("decision") in DECISIONS:
            last_reason[r["id"]] = r
            out.pop(r["id"], None)
        elif r.get("decision") == "assembly" and (last_reason.get(r["id"]) or {}).get("decision") in REASONS:
            out[r["id"]] = last_reason[r["id"]]
    return out


def flags():
    """id -> the latest assembly mark (on or off): the flag log, and the earlier ASSEMBLY clicks of /review/fiction."""
    out = {}
    for r in _cached(kind_log(), _jsonl) or []:
        if r.get("id") and r.get("decision") == "assembly":
            out[r["id"]] = {"ts": r["ts"], "user": r.get("user"), "on": True, "note": re.sub(r"\s*\[by title:.*?\]", "", r.get("note") or ""), "from": "/review/fiction"}
    for r in _cached(flag_log(), _jsonl) or []:
        if r.get("id") and r.get("flag") == FLAG and (r["id"] not in out or r["ts"] >= out[r["id"]]["ts"]):
            out[r["id"]] = r
    return out


def readings():
    """(issue, record) -> the latest reading of a long feature."""
    return {(r.get("id"), r.get("record")): r for r in _cached(reading_log(), _jsonl) or [] if r.get("id") and r.get("record")}


def set_aside():
    d = _cached(set_aside_path(), lambda p: json.load(open(p, encoding="utf-8"))) or {}
    return {e["id"]: e for e in d.get("issues", []) if e.get("id")}, d.get("decisions") or []


def cause(r):
    """A guess at why an issue's story share is low, from the figures the assembly saved — to sort by, not a finding."""
    if r.get("long_features") and r.get("features") and r["features"][0]["words"] >= 0.6 * r["words"]:
        return "one record holds most of the issue"
    if not r.get("toc_page"):
        return "no contents page found"
    if not r.get("toc_entries"):
        return "contents page found, no entries read"
    if not r.get("toc_stories"):
        return "contents page found, no entry typed story"
    return "contents page with story entries, share still low"


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def _title(T, name):
    return next((t for t in T.get("titles", []) if t["title"] == name), None)


def handle_post(user, form):
    """One click. action=kind (id, or title with scope all|undecided), action=flag (id or title; on=1|0),
    action=reading (id, record, reading). Returns the address to go back to."""
    back = form("back") or "/review/corpus"
    action = form("action") or "kind"
    note = (form("note") or "")[:500]
    T = table() or {}
    t = _title(T, form("title")) if form("title") else None
    ids = [r["id"] for r in t["rows"]] if t else ([form("id")] if form("id") else [])
    by = f"[by title: {t['title']}]" if t else ""
    if action == "kind":
        d = form("decision")
        if d not in DECISIONS:
            return back
        done = kinds() if form("scope") == "undecided" else {}
        for i in ids:
            if i in done and not done[i].get("implied"):
                continue
            _append(kind_log(), {"ts": now(), "user": user, "id": i, "decision": d, "note": (note + " " + by).strip(), "page": "/review/corpus"})
    elif action == "flag":
        on = form("on") == "1"
        for i in ids:
            _append(flag_log(), {"ts": now(), "user": user, "id": i, "flag": FLAG, "on": on, "note": (note + " " + by).strip()})
    elif action == "reading":
        rd = form("reading")
        if rd in dict(READINGS) and form("id") and form("record"):
            _append(reading_log(), {"ts": now(), "user": user, "id": form("id"), "record": form("record"), "reading": rd, "note": note})
    return back


CSS = """
<style>
.cr table{font-size:12.5px}
.cr td{vertical-align:top}
.cr img.cov{width:54px;height:auto;border:1px solid var(--grid);border-radius:3px;background:#fff}
.cr .bar{display:inline-block;width:120px;height:9px;background:var(--surface2);border:1px solid var(--grid);border-radius:3px;overflow:hidden;vertical-align:middle}
.cr .bar i{display:block;height:100%;float:left}
.cr .bar i.s{background:#2a78d6}
.cr .bar i.n{background:#c98500}
.cr .bar i.f{background:#b7b7b0}
.cr tr.dstay{background:var(--okbg)}
.cr tr.dout{background:rgba(214,39,40,.07)}
.cr tr.dq{background:var(--warnbg)}
.cr tr.dmix{background:var(--surface2)}
.cr form.d{display:flex;gap:4px;flex-wrap:wrap;align-items:center;margin:0 0 4px}
.cr form.d button{font-size:11.5px;padding:3px 8px;border:1px solid var(--grid2);border-radius:6px;background:var(--surface);cursor:pointer;font-family:inherit}
.cr form.d button.m{background:var(--okbg)}
.cr form.d button.o{background:rgba(214,39,40,.08)}
.cr form.d button.k{background:rgba(42,120,214,.10)}
.cr form.d button.a{background:rgba(201,133,0,.16)}
.cr form.d button.on{outline:2px solid var(--ink);font-weight:600}
.cr form.d input.n{width:150px;font-size:11px;font-family:inherit}
.cr .flag{display:inline-block;font-size:11px;padding:1px 6px;border-radius:5px;background:rgba(201,133,0,.22)}
.cr .feat{font-size:11.5px;color:var(--ink2);max-width:420px}
.cr .txt{font-size:12.5px;max-width:560px;line-height:1.45}
.cr .txt .mid{color:var(--ink2)}
.cr .box{border:1px solid var(--grid);background:var(--surface);border-radius:10px;padding:10px 14px;margin:8px 0 12px;font-size:13px}
.cr .tabs{display:flex;gap:8px;flex-wrap:wrap;margin:10px 0 14px}
.cr .tabs a,.cr .tabs b{display:block;padding:8px 12px;border:1px solid var(--grid2);border-radius:10px;text-decoration:none;font-size:13px;background:var(--surface)}
.cr .tabs b{border-color:var(--ink);background:var(--surface2)}
.cr .tabs span{display:block;font-size:11.5px;color:var(--ink2);font-weight:400}
</style>"""

HOWTO = (
    "This page holds what is still to be decided about the corpus before it is frozen, in four steps. "
    "<b>1 Kind.</b> The titles listed have few of their words in story records. Say what each is: FICTION MAGAZINE keeps the issues; "
    "NOT FICTION, TRUE-STORY MAGAZINE (true crime, confession, true adventure: stories presented as fact — set aside from the fiction corpus "
    "and kept as a group of their own), COMIC, OUTSIDE (the period), NOT A TEXT, EXCERPT, NOT ENGLISH set them aside under that reason; BOOK and VOLUME keep them, "
    "labelled; ? when unsure. Open a title to see its issues and decide for the title or for single issues. "
    "<b>The assembly mark is a second, separate answer</b>: an issue can be a fiction magazine and badly assembled — press “stories read as "
    "features” for it; it stays in the corpus and goes to step 2. No issue leaves the corpus for a fault of the assembly. "
    "<b>2 Assembly.</b> Every listed issue that stays is here. The reading sample shows long features with the beginning and the middle of "
    "their text: say what each is — a story, a true story (told as fact: true crime, confession, memoir), an article, a department. The "
    "readings tell how often a long feature of these issues is in fact a story and what the cause is; they change nothing by themselves. "
    "<b>3 To apply</b> lists what is decided and not yet in the corpus, and titles of one family that were decided differently. "
    "<b>4 Applied</b> is the record. The bar shows where the words of an issue or title are: blue the stories, amber the long features "
    "whose text reads as narrative prose, grey the other features; the rest is advertising and page furniture. Every click is saved under "
    "your name and can be changed by clicking again; nothing in the corpus changes until the apply step is run.")


def _bar(story, narr, feat):
    f = max(feat - narr, 0)
    return (f"<span class='bar' title='story {story:.0%} · narrative features {narr:.0%} · other features {f:.0%}'>"
            f"<i class='s' style='width:{story * 100:.0f}%'></i><i class='n' style='width:{narr * 100:.0f}%'></i><i class='f' style='width:{f * 100:.0f}%'></i></span>")


def _hid(**kw):
    return "".join(f"<input type='hidden' name='{k}' value='{html.escape(str(v), quote=True)}'>" for k, v in kw.items() if v is not None)


def _kind_buttons(hidden, current=None, note="", can=True):
    if not can:
        return "<span class='muted'>log in to decide</span>"
    return ("<form method='POST' action='/review/corpus' class='d'>" + hidden + _hid(action="kind")
            + "".join(f"<button class='{c}{' on' if v == current else ''}' name='decision' value='{_esc(v)}'>{_esc(l)}</button>" for v, l, c in BUTTONS)
            + f"<input class='n' name='note' placeholder='note' value='{html.escape(note or '', quote=True)}'></form>")


def _flag_button(hidden, on, can=True, label="stories read as features"):
    if not can:
        return ""
    return ("<form method='POST' action='/review/corpus' class='d'>" + hidden + _hid(action="flag", on="0" if on else "1")
            + f"<button class='a{' on' if on else ''}'>{'✓ ' if on else ''}ASSEMBLY: {_esc(label)}{' — take the mark off' if on else ''}</button></form>")


def _state(d):
    if not d:
        return "<span class='muted'>—</span>"
    return (f"<span class='chip'>{_esc(DECISIONS.get(d['decision'], d['decision']))}</span>"
            + (" <span class='fine'>(from the ASSEMBLY click)</span>" if d.get("implied") else "")
            + f"<br><span class='fine'>{_esc(_G['display_name'](d.get('user')))} {_esc((d.get('ts') or '')[5:16].replace('T', ' '))}</span>")


def _class(decs):
    ks = {d for d in decs if d}
    if not ks:
        return ""
    return "dstay" if ks <= set(KINDS) else "dout" if ks <= set(REASONS) else "dq" if ks == {"?"} else "dmix"


def population(T, K, SA):
    """The issues of step 2: every listed issue that stays in the corpus (not set aside, no reason clicked)."""
    return [dict(r, title=t["title"]) for t in T.get("titles", []) for r in t["rows"]
            if r["id"] not in SA and (K.get(r["id"]) or {}).get("decision") not in REASONS]


def pending(T, K, SA):
    """What a run of the apply step would change: (to set aside: id -> reason, back into the corpus: ids)."""
    sel = set(T.get("selection") or [])                          # an id that is not in the corpus at all has nothing to apply
    out = {i: d["decision"] for i, d in K.items() if d["decision"] in REASONS and i not in SA and (not sel or i in sel)}
    back = [i for i, d in K.items() if d["decision"] in KINDS and not d.get("implied") and i in SA
            and (SA[i].get("class") in REASONS.values())]
    return out, back


def families(T, K):
    """Titles that belong together and are not decided alike: the same first two words (Air Trails, Air Trails 194804),
    and the true-crime magazines."""
    groups = defaultdict(list)
    for t in T.get("titles", []):
        if t["show"] != "title":
            continue
        ds = Counter((K.get(r["id"]) or {}).get("decision") or "undecided" for r in t["rows"])
        w = re.findall(r"[A-Za-z']+", t["title"].lower())
        stem = " ".join(x for x in w[:3] if x not in ("the", "a")) if w else t["title"]
        stem = " ".join(stem.split()[:2])
        groups[stem].append((t, ds))
        if TRUE_CRIME[0].search(t["title"]) and TRUE_CRIME[1].search(t["title"]):
            groups["true-crime titles"].append((t, ds))
    out = []
    for stem, ts in groups.items():
        if len(ts) < 2:
            continue
        sides = set()
        for _, ds in ts:
            for d in ds:
                sides.add("stays" if d in KINDS else "set aside" if d in REASONS else "undecided")
        if len(sides) > 1:
            out.append((stem, ts))
    return sorted(out, key=lambda x: (x[0] != "true-crime titles", x[0]))


def review_page(qs, user, render=None):
    T = table()
    head = [CSS, _G["howto"](HOWTO)]
    if not T:
        return _render(render, head + ["<h1>Corpus review</h1><div class='empty'>No table yet (scripts/kind_review_table.py writes "
                                       "data/corpus/p52-2026-10-16/kind_review.json).</div>"])
    K, F, R = kinds(), flags(), readings()
    SA, applied = set_aside()
    can = bool(user) and user != "guest"
    title = (qs.get("title") or [""])[0]
    queue = (qs.get("queue") or ["kind"])[0]
    queue = queue if queue in QUEUES else "kind"
    whole = [t for t in T["titles"] if t["show"] == "title"]
    und_titles = [t for t in whole if any(r["id"] not in K and r["id"] not in SA for r in t["rows"])]
    und_issues = sum(1 for t in und_titles for r in t["rows"] if r["id"] not in K and r["id"] not in SA)
    pop = population(T, K, SA)
    sample = [(r, f) for r in pop for f in r.get("features", []) if f.get("sample") == "A"]
    read = sum(1 for r, f in sample if (r["id"], f.get("aid")) in R)
    to_out, to_back = pending(T, K, SA)
    fam = families(T, K)

    def tab(q, n, label, sub):
        inner = f"{n} {_esc(label)}<span>{sub}</span>"
        return f"<b>{inner}</b>" if q == queue and not title else f"<a href='/review/corpus?queue={q}'>{inner}</a>"
    head += ["<h1>Corpus review</h1>",
             f"<p class='muted'>{T.get('issues_listed', 0):,} issues of {T.get('titles_listed', 0):,} titles are listed, of {T.get('magazine_issues', 0):,} magazine issues: "
             f"those with few words in story records (table written {_esc((T.get('written') or '')[:16].replace('T', ' '))}). Nothing in the corpus changes by a click.</p>",
             "<div class='cr'><div class='tabs'>"
             + tab("kind", "1", "Kind", f"{len(und_titles)} titles undecided ({und_issues} issues)")
             + tab("assembly", "2", "Assembly", f"{len(pop)} issues stay · {sum(1 for r in pop if (F.get(r['id']) or {}).get('on'))} marked · sample {read} of {len(sample)} read")
             + tab("apply", "3", "To apply", f"{len(to_out)} to set aside" + (f" · {len(to_back)} back" if to_back else "") + (f" · {len(fam)} families to settle" if fam else ""))
             + tab("applied", "4", "Applied", f"{len(SA):,} items set aside in the corpus")
             + "</div></div>"]
    if title:
        return _title_page(T, K, F, SA, title, can, head, render)
    if queue == "assembly":
        return _assembly_queue(T, K, F, R, pop, sample, qs, can, head, render)
    if queue == "apply":
        return _apply_queue(T, K, SA, to_out, to_back, fam, head, render)
    if queue == "applied":
        return _applied_queue(SA, applied, head, render)
    return _kind_queue(T, K, F, SA, whole, qs, head, render)


def _kind_queue(T, K, F, SA, whole, qs, head, render):
    only = (qs.get("only") or ["undecided"])[0]

    def link(label, v):
        return f"<b>{_esc(label)}</b>" if v == only else f"<a href='/review/corpus?queue=kind&only={v}'>{_esc(label)}</a>"
    rows = []
    for t in whole:
        live = [r for r in t["rows"] if r["id"] not in SA]
        decs = [(K.get(r["id"]) or {}).get("decision") for r in live]
        n_und = sum(1 for d in decs if not d)
        if (only == "undecided" and not n_und) or (only == "decided" and n_und) or not live:
            continue
        c = Counter(d for d in decs if d)
        marked = sum(1 for r in live if (F.get(r["id"]) or {}).get("on"))
        href = "/review/corpus?" + urllib.parse.urlencode({"title": t["title"]})
        first = t["rows"][0]["id"]
        rows.append(f"<tr class='{_class(decs) if not n_und else ''}'><td><a href='{href}'><img class='cov' src='/thumb/{_esc(first)}/page_0001.jpg' alt='' loading='lazy'></a></td>"
                    f"<td><a href='{href}'>{_esc(t['title'])}</a><br><span class='fine'>{_esc(t['years'])}</span></td>"
                    f"<td class='num'>{len(live)}</td><td class='num'>{t['words']:,}</td>"
                    f"<td>{_bar(t['story_share'], t['narrative_feature_share'], t['feature_share'])}<br><span class='fine'>story {t['story_share']:.0%} · narrative features "
                    f"{t['narrative_feature_share']:.0%} · features {t['feature_share']:.0%} · ads {t['ad_share']:.0%}</span></td>"
                    f"<td class='fine'>no contents page: {t['no_contents_page']} of {t['issues']}<br>rules " + ", ".join(f"{_esc(k)}×{v}" for k, v in sorted(t["backends"].items())) + "</td>"
                    f"<td>" + (", ".join(f"{_esc(DECISIONS.get(k, k))} {v}" for k, v in c.most_common()) or "<span class='muted'>—</span>")
                    + (f"<br><span class='fine'>{n_und} undecided</span>" if n_und else "") + (f"<br><span class='flag'>assembly mark: {marked}</span>" if marked else "")
                    + f"</td><td><a href='{href}'>open</a></td></tr>")
    body = head + ["<div class='cr'><p class='fine'>Show: " + " · ".join(link(l, v) for v, l in (("undecided", "undecided"), ("decided", "decided"), ("all", "all")))
                   + " &nbsp;|&nbsp; Titles that are fiction magazines by their figures are not listed here; their single low issues are in step 2."
                   + _other_page_note() + "</p>"
                   "<div style='overflow-x:auto'><table><tr><th>cover</th><th>title</th><th>issues</th><th>words</th><th>where the words are</th>"
                   "<th>assembly facts</th><th>kind</th><th></th></tr>" + "".join(rows) + "</table></div></div>"]
    if not rows:
        body.append("<div class='empty'>No title in this view." + (" Every listed title has a kind: go on to step 2 and step 3." if only == "undecided" else "") + "</div>")
    return _render(render, body)


def _other_page_note():
    """The candidates of the first review (books, excerpts, comics: /review/nonmagazine) that are still undecided."""
    try:
        NM = _G.get("NM")
        Tn = NM.table() if NM else None
        if not Tn:
            return ""
        D = NM.decisions()
        n = sum(1 for it in NM.listed(Tn) if it["id"] not in D)
        return (f" &nbsp;|&nbsp; <a href='/review/nonmagazine?proposed=all&only=undecided'>{n} candidate(s) of the first review (book, excerpt, comic …) are undecided</a>"
                if n else " &nbsp;|&nbsp; The candidates of the first review (book, excerpt, comic …) are all decided.")
    except Exception:
        return ""


def _title_page(T, K, F, SA, title, can, head, render):
    t = _title(T, title)
    if not t:
        return _render(render, head + [f"<h1>{_esc(title)}</h1><div class='empty'>This title is not in the table.</div>"])
    back = "/review/corpus?" + urllib.parse.urlencode({"title": title})
    live = [r for r in t["rows"] if r["id"] not in SA]
    und = sum(1 for r in live if r["id"] not in K)
    marked = sum(1 for r in live if (F.get(r["id"]) or {}).get("on"))
    head += [f"<h2>{_esc(title)}</h2>",
             f"<p class='muted'>{t['issues']} issue(s), {_esc(t['years'])}, {t['words']:,} words. {_bar(t['story_share'], t['narrative_feature_share'], t['feature_share'])} "
             f"story {t['story_share']:.0%} · narrative features {t['narrative_feature_share']:.0%} · features {t['feature_share']:.0%} · advertising {t['ad_share']:.0%}."
             + (f" This title is a fiction magazine by its figures; only its {len(t['rows'])} low issue(s) are shown." if t["show"] != "title" else "") + "</p>"]
    if can and live:
        head.append("<div class='cr'><div class='box'><b>Kind, all " + str(len(live)) + " issue(s) shown</b>"
                    + (f" (this overwrites the {len(live) - und} already decided)" if 0 < und < len(live) else "") + ":"
                    + _kind_buttons(_hid(title=title, back=back))
                    + (f"<b>Kind, only the {und} undecided</b>:" + _kind_buttons(_hid(title=title, scope="undecided", back=back)) if 0 < und < len(live) else "")
                    + "<b>Assembly mark, all issues shown</b>:" + _flag_button(_hid(title=title, back=back), marked == len(live)) + "</div></div>")
    rows = []
    thr = T.get("narrative_threshold", 12)
    for r in t["rows"]:
        d, fl, gone = K.get(r["id"]), F.get(r["id"]) or {}, SA.get(r["id"])
        feats = "".join(
            f"<div>{f['words']:,} w · <span style='{'color:#8a5a00' if f['narrative'] >= thr else ''}'>narrative {f['narrative']:.0f}</span>"
            + (" · department" if f["department"] else "") + (" · in the contents" if f["in_contents"] else "") + " — "
            + (f"<a href='/article/{_esc(f['aid'])}'>" if f.get("aid") else f"<a href='/issue/{_esc(r['id'])}'>") + f"{_esc(f['title'] or '(untitled)')}</a> "
            f"<span class='fine'>p.{f['page'] or '?'}</span>" + (f" <span class='fine'>{_esc(f['author'])}</span>" if f["author"] else "") + "</div>"
            for f in r.get("features", [])[:6])
        hid = _hid(id=r["id"], back=back)
        note = re.sub(r"\s*\[by title:.*?\]", "", (d or {}).get("note") or "")
        rows.append(f"<tr class='{'dout' if gone else _class([(d or {}).get('decision')])}'>"
                    f"<td><a href='/issue/{_esc(r['id'])}'><img class='cov' src='/thumb/{_esc(r['id'])}/page_0001.jpg' alt='' loading='lazy'></a></td>"
                    f"<td><a href='/issue/{_esc(r['id'])}'>{_esc(r['id'])}</a><br><span class='fine'>{r['year'] or 'undated'} · {r['words']:,} words · {r['stories']} stories</span></td>"
                    f"<td>{_bar(r['story_share'], r['narrative_feature_share'], r['feature_share'])}<br><span class='fine'>story {r['story_share']:.0%} · narrative features "
                    f"{r['narrative_feature_share']:.0%} · ads {r['ad_share']:.0%}</span></td>"
                    f"<td class='fine'>rules {_esc(r['backend'])}{' + post-process' if r['postprocessed'] else ''}<br>"
                    + (f"contents page p.{r['toc_page']}: {r['toc_entries']} entries, {r['toc_stories']} stories" if r["toc_page"] else "no contents page found")
                    + f"<br><i>{_esc(cause(r))}</i></td>"
                    f"<td class='feat'>{feats or '<span class=muted>no feature of 800 words or more</span>'}</td>"
                    f"<td>{_state(d)}" + (f"<br><span class='fine'>“{_esc(note)}”</span>" if note else "")
                    + (f"<br><span class='flag'>assembly: stories read as features</span>" if fl.get("on") else "")
                    + (f"<br><span class='fine'>set aside in the corpus: {_esc(gone.get('class'))}</span>" if gone else "") + "</td>"
                    f"<td>{_kind_buttons(hid, (d or {}).get('decision') if d and not d.get('implied') else None, note, can)}{_flag_button(hid, bool(fl.get('on')), can)}</td></tr>")
    body = head + ["<div class='cr'><div style='overflow-x:auto'><table><tr><th>cover</th><th>issue</th><th>where the words are</th><th>assembly facts</th>"
                   "<th>the longest features (words · how the text reads · title)</th><th>decided</th><th>kind · assembly mark</th></tr>" + "".join(rows) + "</table></div></div>"]
    return _render(render, body)


def _assembly_queue(T, K, F, R, pop, sample, qs, can, head, render):
    view = (qs.get("view") or ["sample"])[0]
    thr = T.get("narrative_threshold", 12)
    back = "/review/corpus?queue=assembly&view=" + urllib.parse.quote(view)
    rc = Counter(R[(r["id"], f.get("aid"))]["reading"] for r, f in sample if (r["id"], f.get("aid")) in R)
    names = dict(READINGS)
    scr = [(R[(r["id"], f.get("aid"))]["reading"], f["narrative"] >= thr) for r, f in sample if (r["id"], f.get("aid")) in R]
    hi = [x for x, above in scr if above]
    lo = [x for x, above in scr if not above]
    cc = Counter(cause(r) for r in pop)
    S = T.get("sample") or {}
    summary = ("<div class='box'><b>The issues of this step:</b> " + f"{len(pop)} listed issues stay in the corpus "
               f"({sum(1 for r in pop if (F.get(r['id']) or {}).get('on'))} carry the assembly mark; {sum(1 for r in pop if r['stories'] == 0)} have no story record). "
               "A guess at the cause, from the assembly's saved figures: " + "; ".join(f"{_esc(k)} {v}" for k, v in cc.most_common()) + "."
               f"<br><b>The reading sample</b> (seed {S.get('seed', '?')}; a second sample of {S.get('B', 0)} features is kept unread for the check of a remedy): "
               f"{sum(rc.values())} of {len(sample)} read" + (" — " + ", ".join(f"{_esc(names.get(k, k).lower())} {v}" for k, v in rc.most_common()) if rc else "") + "."
               + (f"<br><b>The narrative screen</b> (line {thr}, the score a tenth of the corpus's long stories fall under): of the features above it "
                  f"{sum(1 for x in hi if x == 'story')} of {len(hi)} read are stories; of those below it {sum(1 for x in lo if x == 'story')} of {len(lo)}." if scr else "")
               + "</div>")

    def vl(label, v):
        return f"<b>{_esc(label)}</b>" if v == view else f"<a href='/review/corpus?queue=assembly&view={v}'>{_esc(label)}</a>"
    V = T.get("validation") or {}
    summary += _validation_summary(T, V, R)
    nav = "<p class='fine'>Show: " + " · ".join((vl("the reading sample, unread", "sample"), vl("the reading sample, all", "sample_all"), vl("the issues", "issues"))
                                                 + ((vl("the check of the remedy, unread", "check"), vl("the check, all", "check_all")) if V else ())) + "</p>"
    rows = []
    if view in ("check", "check_all"):
        tbl = ""
        for key, label in (("listed", "From the listed issues (not in the reading sample)"), ("elsewhere", "From the rest of the corpus")):
            part = []
            for it in V.get(key, []):
                f = it["feature"]
                rd = R.get((it["id"], f["aid"]))
                if view == "check" and rd:
                    continue
                btn = ("<form method='POST' action='/review/corpus' class='d'>" + _hid(action="reading", id=it["id"], record=f["aid"], back=back)
                       + "".join(f"<button class='{'on' if rd and rd['reading'] == v else ''}' name='reading' value='{v}'>{l}</button>" for v, l in READINGS)
                       + f"<input class='n' name='note' placeholder='note' value='{html.escape((rd or {}).get('note') or '', quote=True)}'></form>") if can else ""
                part.append(f"<tr class='{'dstay' if rd else ''}'><td>{_esc(it['magazine'] or '')}<br><span class='fine'><a href='/issue/{_esc(it['id'])}'>{_esc(it['id'])}</a><br>"
                            f"{it['year'] or 'undated'} · rules {_esc(it['backend'])} · story {it['story_share']:.0%} · {it['stories']} stories</span></td>"
                            f"<td><a href='/article/{_esc(f['aid'])}'><b>{_esc(f['title'] or '(untitled)')}</b></a>" + (f"<br><span class='fine'>{_esc(f['author'])}</span>" if f.get("author") else "")
                            + f"<br><span class='fine'>{f['words']:,} words · p.{f['page'] or '?'} · narrative {f['narrative']:.0f}" + (" · in the contents" if f["in_contents"] else " · not in the contents") + "</span></td>"
                            f"<td class='txt'>{_esc(f.get('head') or '')} …<br><span class='mid'>… {_esc(f.get('mid') or '')} …</span></td>"
                            f"<td>{btn}" + (f"<span class='fine'>{_esc(names.get(rd['reading'], rd['reading']).lower())} — {_esc(_G['display_name'](rd.get('user')))} {_esc(rd['ts'][5:16].replace('T', ' '))}</span>" if rd else "") + "</td></tr>")
            rows += part
            tbl += (f"<h3>{_esc(label)}: {len(part)} shown</h3>" + ("<div style='overflow-x:auto'><table><tr><th>issue</th><th>the feature the rule would make a story</th>"
                    "<th>its text: the beginning … the middle</th><th>what is it?</th></tr>" + "".join(part) + "</table></div>" if part else "<p class='fine'>None in this view.</p>"))
    elif view in ("sample", "sample_all"):
        for r, f in sorted(sample, key=lambda x: (x[0]["title"], x[0]["id"], -x[1]["words"])):
            rd = R.get((r["id"], f.get("aid")))
            if view == "sample" and rd:
                continue
            btn = ("<form method='POST' action='/review/corpus' class='d'>" + _hid(action="reading", id=r["id"], record=f["aid"], back=back)
                   + "".join(f"<button class='{'on' if rd and rd['reading'] == v else ''}' name='reading' value='{v}'>{l}</button>" for v, l in READINGS)
                   + f"<input class='n' name='note' placeholder='note' value='{html.escape((rd or {}).get('note') or '', quote=True)}'></form>") if can else ""
            rows.append(f"<tr class='{'dstay' if rd else ''}'><td><a href='/review/corpus?{urllib.parse.urlencode({'title': r['title']})}'>{_esc(r['title'])}</a><br>"
                        f"<span class='fine'><a href='/issue/{_esc(r['id'])}'>{_esc(r['id'])}</a><br>{r['year'] or 'undated'} · rules {_esc(r['backend'])} · story {r['story_share']:.0%}<br><i>{_esc(cause(r))}</i></span></td>"
                        f"<td><a href='/article/{_esc(f['aid'])}'><b>{_esc(f['title'] or '(untitled)')}</b></a>" + (f"<br><span class='fine'>{_esc(f['author'])}</span>" if f["author"] else "")
                        + f"<br><span class='fine'>{f['words']:,} words · p.{f['page'] or '?'} · narrative {f['narrative']:.0f}" + (" · in the contents" if f["in_contents"] else " · not in the contents") + "</span></td>"
                        f"<td class='txt'>{_esc(f.get('head') or '')} …<br><span class='mid'>… {_esc(f.get('mid') or '')} …</span></td>"
                        f"<td>{btn}" + (f"<span class='fine'>{_esc(names.get(rd['reading'], rd['reading']).lower())} — {_esc(_G['display_name'](rd.get('user')))} {_esc(rd['ts'][5:16].replace('T', ' '))}</span>" if rd else "") + "</td></tr>")
        tbl = ("<div style='overflow-x:auto'><table><tr><th>issue</th><th>the long feature</th><th>its text: the beginning … the middle</th><th>what is it?</th></tr>"
               + "".join(rows) + "</table></div>")
    else:
        for r in sorted(pop, key=lambda r: (cause(r), r["title"], r["id"])):
            fl = F.get(r["id"]) or {}
            d = K.get(r["id"])
            rows.append(f"<tr><td><a href='/review/corpus?{urllib.parse.urlencode({'title': r['title']})}'>{_esc(r['title'])}</a><br><span class='fine'><a href='/issue/{_esc(r['id'])}'>{_esc(r['id'])}</a></span></td>"
                        f"<td class='fine'>{r['year'] or 'undated'}<br>{r['words']:,} words<br>{r['stories']} stories</td>"
                        f"<td>{_bar(r['story_share'], r['narrative_feature_share'], r['feature_share'])}<br><span class='fine'>story {r['story_share']:.0%} · features {r['feature_share']:.0%}</span></td>"
                        f"<td class='fine'><i>{_esc(cause(r))}</i><br>rules {_esc(r['backend'])}{' + post-process' if r['postprocessed'] else ''}"
                        + (f"<br>contents p.{r['toc_page']}: {r['toc_entries']} entries, {r['toc_stories']} stories" if r["toc_page"] else "") + "</td>"
                        f"<td>{_state(d)}</td><td>{_flag_button(_hid(id=r['id'], back=back), bool(fl.get('on')), can)}</td></tr>")
        tbl = ("<div style='overflow-x:auto'><table><tr><th>issue</th><th></th><th>where the words are</th><th>a guess at the cause</th><th>kind</th><th>assembly mark</th></tr>"
               + "".join(rows) + "</table></div>")
    body = head + ["<div class='cr'>" + summary + nav + tbl + "</div>"]
    if not rows:
        body.append("<div class='empty'>" + ("Every feature of the sample is read." if view == "sample" and sample else "Nothing in this view.") + "</div>")
    return _render(render, body)


def validation_counts(V, R):
    """key -> (read, stories, true stories, others, in the sample) for the two samples of the check."""
    out = {}
    for key in ("listed", "elsewhere"):
        rds = [R[(it["id"], it["feature"]["aid"])]["reading"] for it in V.get(key, []) if (it["id"], it["feature"]["aid"]) in R]
        out[key] = (len(rds), rds.count("story"), rds.count("true_story"), len(rds) - rds.count("story") - rds.count("true_story"), len(V.get(key, [])))
    return out


def _validation_summary(T, V, R):
    if not V:
        return ""
    rule = T.get("retype_rule") or {}
    c = validation_counts(V, R)

    def one(key, label):
        n, st, tr, ot, tot = c[key]
        k = rule.get(key) or {}
        return (f"<br>{label}: the rule would retype {k.get('records', 0):,} records ({k.get('words', 0):,} words, {k.get('issues', 0):,} issues); "
                f"{n} of {tot} of its sample read" + (f" — <b>{st} stories ({st / n:.0%})</b>, {tr} true stories, {ot} others" if n else "") + ".")
    return ("<div class='box'><b>The check of a remedy</b> (nothing is retyped by reading). The rule under check: a feature of "
            f"{rule.get('words', 5000):,} words or more whose text reads as narrative (score {rule.get('line', '?')} or more), not a department by flag or by its title, "
            "is a story. On the reading sample it took 76 features, 73 of them stories — but the rule was read off that sample, so it is checked on features "
            f"nobody has read (seed {V.get('seed', '?')}). The bar set before reading: nine in ten must be stories, in each of the two samples, for the rule to be applied there."
            + one("listed", "Listed issues") + one("elsewhere", "The rest of the corpus") + "</div>")


def _apply_queue(T, K, SA, to_out, to_back, fam, head, render):
    title_of = {r["id"]: t["title"] for t in T.get("titles", []) for r in t["rows"]}
    by = defaultdict(lambda: defaultdict(list))
    for i, d in to_out.items():
        by[d][title_of.get(i, i)].append(i)
    parts = ["<div class='box'>The apply step (scripts/apply_kinds.py) is run from a paste once this list is confirmed. It sets the items below aside under "
             "their reason — they stay on disk and in the approved list — and changes nothing else; the paste stops if anything else would change. "
             f"<b>{len(to_out)} item(s) to set aside</b>" + (f", <b>{len(to_back)} to come back</b> into the corpus" if to_back else "") + ".</div>"]
    for d in REASONS:
        if d not in by:
            continue
        n = sum(len(v) for v in by[d].values())
        parts.append(f"<h3>{_esc(REASONS[d])}: {n} item(s), {len(by[d])} title(s)</h3><p class='txt' style='max-width:none'>"
                     + "; ".join(f"<a href='/review/corpus?{urllib.parse.urlencode({'title': k})}'>{_esc(k)}</a> ({len(v)})" for k, v in sorted(by[d].items())) + "</p>")
    if to_back:
        parts.append("<h3>Decided to stay, set aside in the corpus now</h3><p class='txt' style='max-width:none'>" + "; ".join(f"<a href='/issue/{_esc(i)}'>{_esc(i)}</a> ({_esc(SA[i].get('class'))})" for i in sorted(to_back)) + "</p>")
    cf = {i: d for i, d in conflicts().items() if i in to_out}
    if cf:
        parts.append("<h3>Marked ASSEMBLY after a reason to leave</h3><p class='txt' style='max-width:none'>These carry a reason to leave the corpus and, later, the "
                     "ASSEMBLY click of the earlier page, which meant “it stays”. The apply step would set them aside: click the kind again. "
                     + "; ".join(f"<a href='/review/corpus?{urllib.parse.urlencode({'title': title_of.get(i, i)})}'>{_esc(i)}</a> ({_esc(REASONS[d['decision']])})" for i, d in sorted(cf.items())) + "</p>")
    if fam:
        parts.append("<h3>Titles of one family, not decided alike</h3><p class='fine'>Settle these before the apply: the same kind of magazine should leave or stay by one rule.</p>")
        for stem, ts in fam:
            parts.append(f"<p class='txt' style='max-width:none'><b>{_esc(stem)}</b>: " + "; ".join(
                f"<a href='/review/corpus?{urllib.parse.urlencode({'title': t['title']})}'>{_esc(t['title'])}</a> ("
                + ", ".join(f"{_esc(DECISIONS.get(k, k))} {v}" for k, v in ds.most_common()) + ")" for t, ds in ts) + "</p>")
    if not to_out and not to_back:
        parts.append("<div class='empty'>Nothing is waiting to be applied.</div>")
    return _render(render, head + ["<div class='cr'>" + "".join(parts) + "</div>"])


def _applied_queue(SA, applied, head, render):
    c = Counter(e.get("class") or "?" for e in SA.values())
    rows = "".join(f"<tr><td>{_esc(k)}</td><td class='num'>{v:,}</td></tr>" for k, v in c.most_common())
    runs = "".join(f"<tr><td>{_esc(d.get('decided'))}</td><td>{_esc(d.get('decided_by'))}</td><td class='num'>{d.get('added')}</td>"
                   f"<td class='fine'>{_esc(', '.join(f'{k} {v}' for k, v in (d.get('by_class') or {}).items()))}</td></tr>" for d in applied)
    return _render(render, head + ["<div class='cr'><h3>Set aside in the corpus, by reason</h3><table><tr><th>reason</th><th>items</th></tr>" + rows + "</table>"
                                   "<h3>The apply runs on record</h3>" + ("<table><tr><th>decided</th><th>by</th><th>added</th><th>by reason</th></tr>" + runs + "</table>" if runs else "<div class='empty'>None on record in the file.</div>")
                                   + "<p class='fine'>Every item set aside stays on disk and in the approved list; the reasons and the dates are in config/corpus_set_aside.json and docs/decisions.md.</p></div>"])


def _render(render, body):
    page = "".join(body)
    return render("Corpus review", page, "/review/corpus") if render else page
