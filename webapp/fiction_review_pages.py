"""The fiction-magazine review (site v0.30.0, 30 November 2026): which titles of the corpus are not fiction magazines.

  /review/fiction                 the titles whose share of story words is low (scripts/kind_review_table.py wrote
                                  data/corpus/p52-2026-10-16/kind_review.json), each with its figures and a suggestion
  /review/fiction?title=<name>    one title: its issues with cover, figures, the long features and how their text reads;
                                  the decision for the whole title, and for single issues

A low story share has two causes that the page keeps apart: the item is not a fiction magazine (a decision about its
kind), or it is one and the assembly read its stories as features (a fault of the assembly: marked ASSEMBLY, it goes to
the diagnosis and is never set aside for it). The figures that tell them apart are the story share and the "narrative
feature" share — the words of long features whose text reads as narrative prose.

Decisions, per issue (a click on a title writes one line for each of its issues shown):
  FICTION MAGAZINE   it stays (decision "magazine")
  NOT FICTION        set aside as "not a fiction magazine" ("not_fiction")
  COMIC / OUTSIDE THE PERIOD / NOT A TEXT   set aside under that reason, as on /review/nonmagazine
  ASSEMBLY           a fiction magazine whose stories were read as features ("assembly": no change to the corpus;
                     the list of these issues is what the diagnosis works on)
  ?                  not sure

The lines go to the same log as the non-magazine review (data/review/nonmagazine_review.jsonl; the latest line per
item counts), so scripts/apply_kinds.py applies them with no change: "magazine" and the reasons are its own;
"assembly" it does not read. Nothing in the corpus changes by a click.

Bound to the site's helpers with bind(globals()) from app.py, like the other page modules.
"""
import html
import json
import os
import time
import urllib.parse
from collections import Counter

_G = {}
_CACHE = {"table": (None, None), "log": (None, None)}
DECISIONS = {"magazine": "fiction magazine", "not_fiction": "not a fiction magazine", "comic": "comic", "outside": "outside the period",
             "not_text": "not a text", "assembly": "assembly: stories read as features", "?": "not sure"}
OTHER = {"true_story": "true-story magazine", "book": "book", "volume": "bound volume", "excerpt": "excerpt of a magazine", "not_english": "not English"}   # decided on the other page
BUTTONS = (("magazine", "FICTION MAGAZINE", "m"), ("not_fiction", "NOT FICTION", "o"), ("comic", "COMIC", "o"), ("outside", "OUTSIDE", "o"),
           ("not_text", "NOT A TEXT", "o"), ("assembly", "ASSEMBLY", "a"), ("?", "?", ""))
SUGGESTIONS = ("not fiction?", "mixed", "assembly")


def bind(g):
    _G.update(g)


def _esc(s):
    return _G["esc"](s)


def table_path():
    return os.path.join(_G["DATA"], "corpus", "p52-2026-10-16", "kind_review.json")


def log_path():
    return os.path.join(_G["DATA"], "review", "nonmagazine_review.jsonl")


def _cached(name, path, loader):
    try:
        st = os.stat(path)
        sig = (st.st_mtime, st.st_size)
    except OSError:
        return None
    if _CACHE[name][0] != sig:
        try:
            _CACHE[name] = (sig, loader(path))
        except Exception:
            return None
    return _CACHE[name][1]


def table():
    return _cached("table", table_path(), lambda p: json.load(open(p, encoding="utf-8")))


def _load_log(p):
    rows = []
    for line in open(p, encoding="utf-8"):
        try:
            rows.append(json.loads(line))
        except Exception:
            pass
    return rows


def decisions():
    """id -> the latest decision line of the shared log (this page's decisions and the other page's)."""
    out = {}
    for r in _cached("log", log_path(), _load_log) or []:
        if r.get("id") and (r.get("decision") in DECISIONS or r.get("decision") in OTHER):
            out[r["id"]] = r
    return out


def append_decision(user, iid, decision, note=""):
    if decision not in DECISIONS or not iid:
        return False
    os.makedirs(os.path.dirname(log_path()), exist_ok=True)
    with open(log_path(), "a", encoding="utf-8") as f:
        f.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "user": user, "id": iid, "decision": decision,
                            "note": (note or "")[:500], "page": "/review/fiction"}, ensure_ascii=False) + "\n")
    _CACHE["log"] = (None, None)
    return True


def handle_post(user, form):
    """One click: a decision on one issue, or on every issue shown for a title (the ids come from the table, not from
    the form: a title's name is looked up and its listed issues are marked). Returns the address to go back to."""
    back = form("back") or "/review/fiction"
    decision = form("decision")
    if decision not in DECISIONS:
        return back
    note = form("note") or ""
    title = form("title")
    if title:
        T = table() or {}
        t = next((t for t in T.get("titles", []) if t["title"] == title), None)
        if t:
            only_undecided = form("scope") == "undecided"
            done = decisions()
            for r in t["rows"]:
                if only_undecided and r["id"] in done:
                    continue
                append_decision(user, r["id"], decision, (note + " " if note else "") + f"[by title: {title}]")
        return back
    append_decision(user, form("id"), decision, note)
    return back


CSS = """
<style>
.fr table{font-size:12.5px}
.fr td{vertical-align:top}
.fr img.cov{width:54px;height:auto;border:1px solid var(--grid);border-radius:3px;background:#fff}
.fr .bar{display:inline-block;width:120px;height:9px;background:var(--surface2);border:1px solid var(--grid);border-radius:3px;overflow:hidden;vertical-align:middle}
.fr .bar i{display:block;height:100%;float:left}
.fr .bar i.s{background:#2a78d6}
.fr .bar i.n{background:#c98500}
.fr .bar i.f{background:#b7b7b0}
.fr tr.dmagazine{background:var(--okbg)}
.fr tr.dout{background:rgba(214,39,40,.07)}
.fr tr.dasm{background:rgba(201,133,0,.12)}
.fr tr.dq{background:var(--warnbg)}
.fr tr.dmix{background:var(--surface2)}
.fr form.d{display:flex;gap:4px;flex-wrap:wrap;align-items:center}
.fr form.d button{font-size:11.5px;padding:3px 8px;border:1px solid var(--grid2);border-radius:6px;background:var(--surface);cursor:pointer;font-family:inherit}
.fr form.d button.m{background:var(--okbg)}
.fr form.d button.o{background:rgba(214,39,40,.08)}
.fr form.d button.a{background:rgba(201,133,0,.16)}
.fr form.d input.n{width:150px;font-size:11px;font-family:inherit}
.fr .feat{font-size:11.5px;color:var(--ink2);max-width:420px}
.fr .feat .nar{color:#8a5a00}
.fr .box{border:1px solid var(--grid);background:var(--surface);border-radius:10px;padding:10px 14px;margin:8px 0 12px;font-size:13px}
.fr .key{font-size:12px;color:var(--ink2)}
</style>"""


def _bar(story, narr, feat):
    f = max(feat - narr, 0)
    return (f"<span class='bar' title='story {story:.0%} · narrative features {narr:.0%} · other features {f:.0%}'>"
            f"<i class='s' style='width:{story * 100:.0f}%'></i><i class='n' style='width:{narr * 100:.0f}%'></i><i class='f' style='width:{f * 100:.0f}%'></i></span>")


def _title_state(t, D):
    c = Counter((D.get(r["id"]) or {}).get("decision") for r in t["rows"])
    done = sum(v for k, v in c.items() if k)
    if not done:
        return "", "<span class='muted'>—</span>", 0
    names = {**DECISIONS, **OTHER}
    parts = ", ".join(f"{_esc(names.get(k, k))} {v}" for k, v in c.most_common() if k)
    kinds = {k for k in c if k}
    klass = ("dmagazine" if kinds == {"magazine"} else "dasm" if kinds == {"assembly"} else "dq" if kinds == {"?"}
             else "dout" if kinds and kinds <= {"not_fiction", "comic", "outside", "not_text", "excerpt", "not_english"} else "dmix")
    return klass, parts + (f" <span class='fine'>({done} of {len(t['rows'])})</span>" if done < len(t["rows"]) else ""), done


def _buttons(hidden, note="", can=True):
    if not can:
        return "<span class='muted'>log in to decide</span>"
    return ("<form method='POST' action='/review/fiction' class='d'>" + hidden
            + "".join(f"<button class='{c}' name='decision' value='{v}'>{_esc(l)}</button>" for v, l, c in BUTTONS)
            + f"<input class='n' name='note' placeholder='note' value='{html.escape(note or '', quote=True)}'></form>")


HOWTO = (
    "A title is listed here when few of its words are in story records. That has two causes, and they are not the same decision. "
    "(a) The item is not a fiction magazine — a hobby, health or general magazine, a humour sheet, a true-crime or film magazine, a "
    "study, a fanzine: say what it is. (b) It is a fiction magazine and the assembly read its stories as features: mark it ASSEMBLY — "
    "it stays in the corpus, and the list of these issues goes to the diagnosis of the assembly. The bar shows the words of an issue or "
    "title: blue the stories, amber the long features whose text reads as narrative prose (said-verbs, the third person, the past tense), "
    "grey the other features; the rest is advertising and page furniture. Much amber under a fiction title is cause (b). The SUGGESTION "
    "column sorts the titles by these figures and decides nothing. Open a title to see its issues, their covers, the longest features "
    "with their first pages, and to decide for the whole title or for single issues. FICTION MAGAZINE keeps the issues; NOT FICTION, "
    "COMIC, OUTSIDE (the period), NOT A TEXT set them aside under that reason; ASSEMBLY keeps them and lists them for repair; ? when "
    "unsure. Every click is saved under your name and can be changed by clicking again; nothing in the corpus changes until the apply "
    "step is run. A title of many issues that is a fiction magazine by its figures is shown only with its low issues (scan fragments, "
    "supplements, issues the assembly read badly): decide those one by one.")


def review_page(qs, user, render=None):
    T = table()
    head = [CSS, _G["howto"](HOWTO)]
    if not T:
        return _render(render, head + ["<h1>Is it a fiction magazine?</h1><div class='empty'>No table yet (scripts/kind_review_table.py writes "
                                       "data/corpus/p52-2026-10-16/kind_review.json).</div>"])
    D = decisions()
    can = bool(user) and user != "guest"
    title = (qs.get("title") or [""])[0]
    if title:
        return _title_page(T, D, title, qs, can, head, render)
    sug = (qs.get("suggestion") or ["not fiction?"])[0]
    show = (qs.get("show") or ["title"])[0]              # title | low issues
    only = (qs.get("only") or ["all"])[0]                # all | undecided | decided
    titles = [t for t in T["titles"] if t["show"] == show and (show != "title" or sug == "all" or t["suggestion"] == sug)]
    states = {t["title"]: _title_state(t, D) for t in titles}
    if only == "undecided":
        titles = [t for t in titles if states[t["title"]][2] < len(t["rows"])]
    elif only == "decided":
        titles = [t for t in titles if states[t["title"]][2] == len(t["rows"])]
    all_rows = [r for t in T["titles"] for r in t["rows"]]
    dc = Counter((D.get(r["id"]) or {}).get("decision") for r in all_rows)
    n_done = sum(v for k, v in dc.items() if k)
    names = {**DECISIONS, **OTHER}

    def link(label, **kw):
        p = {"suggestion": sug, "show": show, "only": only}
        cur = all(p[k] == v for k, v in kw.items())
        p.update(kw)
        return f"<b>{_esc(label)}</b>" if cur else f"<a href='/review/fiction?{urllib.parse.urlencode(p)}'>{_esc(label)}</a>"
    bs = T.get("by_suggestion") or {}
    head += ["<h1>Is it a fiction magazine?</h1>",
             f"<p class='muted'>{T.get('titles_listed', 0):,} titles listed of {T.get('titles_all', 0):,} ({T.get('issues_listed', 0):,} issues of "
             f"{T.get('magazine_issues', 0):,} magazine issues; table written {_esc((T.get('written') or '')[:16].replace('T', ' '))}). "
             f"<b>Decided: {n_done:,} of {len(all_rows):,} issues</b>"
             + (" — " + ", ".join(f"{_esc(names.get(k, k))} {v}" for k, v in dc.most_common() if k) if n_done else "") + ".</p>",
             "<p class='fine'>Titles by suggestion: "
             + " · ".join(link(f"{s} ({bs.get(s, 0)})", suggestion=s, show="title") for s in SUGGESTIONS) + " · " + link("all", suggestion="all", show="title")
             + " &nbsp;|&nbsp; " + link("single low issues of fiction titles", show="low issues")
             + " &nbsp;|&nbsp; Show: " + " · ".join(link(l, only=v) for v, l in (("all", "all"), ("undecided", "undecided"), ("decided", "decided"))) + "</p>",
             "<p class='key fr'><span class='bar'><i class='s' style='width:34%'></i><i class='n' style='width:33%'></i><i class='f' style='width:33%'></i></span> "
             "blue: story words · amber: long features that read as narrative prose · grey: other features · empty: advertising and furniture</p>"]
    rows = []
    for t in titles:
        klass, state, _ = states[t["title"]]
        href = "/review/fiction?" + urllib.parse.urlencode({"title": t["title"]})
        first = t["rows"][0]["id"] if t["rows"] else ""
        rows.append(f"<tr class='{klass}'><td><a href='{href}'><img class='cov' src='/thumb/{_esc(first)}/page_0001.jpg' alt='' loading='lazy'></a></td>"
                    f"<td><a href='{href}'>{_esc(t['title'])}</a><br><span class='fine'>{_esc(t['years'])}</span></td>"
                    f"<td class='num'>{t['issues']}" + (f"<br><span class='fine'>{t['low_issues']} low</span>" if t["show"] != "title" else "") + "</td>"
                    f"<td class='num'>{t['words']:,}</td>"
                    f"<td>{_bar(t['story_share'], t['narrative_feature_share'], t['feature_share'])}<br><span class='fine'>story {t['story_share']:.0%} · narrative features "
                    f"{t['narrative_feature_share']:.0%} · features {t['feature_share']:.0%} · ads {t['ad_share']:.0%}</span></td>"
                    f"<td>{_esc(t['suggestion'])}<br><span class='fine'>no contents page: {t['no_contents_page']} · rules "
                    + ", ".join(f"{_esc(k)}×{v}" for k, v in sorted(t["backends"].items())) + "</span></td>"
                    f"<td>{state}</td><td><a href='{href}'>open</a></td></tr>")
    body = head + ["<div class='fr'><div style='overflow-x:auto'><table><tr><th>cover</th><th>title</th><th>issues</th><th>words</th><th>where the words are</th>"
                   "<th>suggestion</th><th>decided</th><th></th></tr>" + "".join(rows) + "</table></div></div>"]
    if not rows:
        body.append("<div class='empty'>Nothing in this view.</div>")
    return _render(render, body)


def _title_page(T, D, title, qs, can, head, render):
    t = next((t for t in T["titles"] if t["title"] == title), None)
    if not t:
        return _render(render, head + [f"<h1>{_esc(title)}</h1><div class='empty'>This title is not in the table.</div>"])
    back = "/review/fiction?" + urllib.parse.urlencode({"title": title})
    hid_back = f"<input type='hidden' name='back' value='{html.escape(back, quote=True)}'>"
    names = {**DECISIONS, **OTHER}
    undecided = sum(1 for r in t["rows"] if r["id"] not in D)
    head += [f"<p class='fine'><a href='/review/fiction?suggestion={urllib.parse.quote(t['suggestion'])}'>← the list ({_esc(t['suggestion'])})</a></p>",
             f"<h1>{_esc(title)}</h1>",
             f"<p class='muted'>{t['issues']} issue(s), {_esc(t['years'])}, {t['words']:,} words. {_bar(t['story_share'], t['narrative_feature_share'], t['feature_share'])} "
             f"story {t['story_share']:.0%} · narrative features {t['narrative_feature_share']:.0%} · features {t['feature_share']:.0%} · advertising {t['ad_share']:.0%}. "
             f"Suggestion: <b>{_esc(t['suggestion'])}</b>."
             + (f" This title is a fiction magazine by its figures; only its {len(t['rows'])} low issue(s) are shown." if t["show"] != "title" else "") + "</p>"]
    if can:
        head.append("<div class='fr'><div class='box'>" + (f"<b>All {len(t['rows'])} issue(s) shown</b>" if undecided == len(t["rows"]) or not undecided
                                                            else f"<b>All {len(t['rows'])} issue(s) shown</b> (this overwrites the {len(t['rows']) - undecided} already decided)")
                    + ": " + _buttons(f"<input type='hidden' name='title' value='{html.escape(title, quote=True)}'>" + hid_back)
                    + (f"<div style='margin-top:8px'><b>Only the {undecided} undecided</b>: "
                       + _buttons(f"<input type='hidden' name='title' value='{html.escape(title, quote=True)}'><input type='hidden' name='scope' value='undecided'>" + hid_back) + "</div>"
                       if 0 < undecided < len(t["rows"]) else "") + "</div></div>")
    rows = []
    for r in t["rows"]:
        d = D.get(r["id"])
        klass = ({"magazine": "dmagazine", "assembly": "dasm", "?": "dq"}.get(d["decision"], "dout") if d else "")
        feats = "".join(
            f"<div>{f['words']:,} w · <span class='{'nar' if f['narrative'] >= T.get('narrative_threshold', 12) else ''}'>narrative {f['narrative']:.0f}</span>"
            + (" · department" if f["department"] else "") + (" · in the contents" if f["in_contents"] else "")
            + f" — <a href='/issue/{_esc(r['id'])}'>{_esc(f['title'] or '(untitled)')}</a> <span class='fine'>p.{f['page'] or '?'}</span>"
            + (f" <span class='fine'>{_esc(f['author'])}</span>" if f["author"] else "") + "</div>" for f in r.get("features", []))
        state = (f"<span class='chip'>{_esc(names.get(d['decision'], d['decision']))}</span><br><span class='fine'>{_esc(_G['display_name'](d['user']))} "
                 f"{_esc(d['ts'][5:16].replace('T', ' '))}</span>" + (f"<br><span class='fine'>“{_esc(d['note'])}”</span>" if d.get("note") else "")) if d else "<span class='muted'>—</span>"
        note = (d or {}).get("note") or ""
        hid = f"<input type='hidden' name='id' value='{_esc(r['id'])}'>" + hid_back
        rows.append(f"<tr class='{klass}'><td><a href='/issue/{_esc(r['id'])}'><img class='cov' src='/thumb/{_esc(r['id'])}/page_0001.jpg' alt='' loading='lazy'></a></td>"
                    f"<td><a href='/issue/{_esc(r['id'])}'>{_esc(r['id'])}</a><br><span class='fine'>{r['year'] or 'undated'} · {r['words']:,} words · {r['stories']} stories</span></td>"
                    f"<td>{_bar(r['story_share'], r['narrative_feature_share'], r['feature_share'])}<br><span class='fine'>story {r['story_share']:.0%} · narrative features "
                    f"{r['narrative_feature_share']:.0%} · ads {r['ad_share']:.0%}</span></td>"
                    f"<td class='fine'>rules {_esc(r['backend'])}{' + post-process' if r['postprocessed'] else ''}<br>"
                    + (f"contents page p.{r['toc_page']}: {r['toc_entries']} entries, {r['toc_stories']} stories" if r["toc_page"] else "no contents page found") + "</td>"
                    f"<td class='feat'>{feats or '<span class=muted>no feature of 800 words or more</span>'}</td><td>{state}</td>"
                    f"<td>{_buttons(hid, note if '[by title' not in note else '', can)}</td></tr>")
    body = head + ["<div class='fr'><div style='overflow-x:auto'><table><tr><th>cover</th><th>issue</th><th>where the words are</th><th>assembly</th>"
                   "<th>the longest features (words · how the text reads · title)</th><th>decided</th><th>decide</th></tr>" + "".join(rows) + "</table></div></div>"]
    return _render(render, body)


def _render(render, body):
    page = "".join(body)
    return render("Fiction magazine?", page, "/review/fiction") if render else page
