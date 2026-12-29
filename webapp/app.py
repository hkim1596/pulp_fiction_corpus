#!/usr/bin/env python3
"""Pulp Fiction Corpus — pilot website. One dependency-free Python file.

Runs on 127.0.0.1:8092 behind the Cloudflare tunnel (pulp.digihumeng.org).
Reads the pipeline's data/ tree in place — nothing is exported (same doctrine
as the causal-inference sites). Landing page is open and capability-only;
every other page requires the shared passcode.

Access control:
  password file: $PULP_SITE_PASSWORD_FILE (default ~/shared/khj/.pulp_site_password)
                 read on EVERY request; absent = site fully open
  cookie: pfauth = <expiry_ts>.<hmac_sha256(secret, expiry_ts)>, HttpOnly, 45 days
  secret: $PULP_SECRET_FILE (default ~/shared/khj/.pulp_webapp_secret), auto-created

House rules honored here: no /<strong> anywhere; a HOW TO READ THIS PAGE box
on every members page; plain English; honest empty states with live numbers;
Cache-Control: no-store on every page.
"""
import difflib
import glob
import hashlib
import hmac
import html
import json
import os
import re
import secrets as pysecrets
import sys
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

APP_VERSION = "0.33.0"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
from article_guard import article_write_lock, assembly_sha256, upgrade_active
CONFIG = os.environ.get("PULP_CONFIG",
                        os.path.join(ROOT, "config", "pilot_issues.json"))
PASS_FILE = os.environ.get("PULP_SITE_PASSWORD_FILE",
                           os.path.expanduser("~/shared/khj/.pulp_site_password"))
SECRET_FILE = os.environ.get("PULP_SECRET_FILE",
                             os.path.expanduser("~/shared/khj/.pulp_webapp_secret"))
USERS_FILE = os.environ.get("PULP_USERS_FILE",
                            os.path.expanduser("~/shared/khj/.pulp_users.json"))
API_TOKEN_FILE = os.environ.get(
    "PULP_API_TOKEN_FILE",
    os.path.expanduser("~/shared/khj/.pulp_api_token"))
ANNDIR = os.path.join(DATA, "annotations")
FEEDBACK = os.path.join(DATA, "feedback.jsonl")
FEEDBACK_LOCK = threading.Lock()


def feedback_id(ts, user):
    return hashlib.sha1(f"{ts}|{user or ''}".encode("utf-8")).hexdigest()[:12]


def feedback_items():
    """Every feedback entry, oldest first, each with a stable id (entries
    written before ids existed get one derived from their time and name)."""
    items = []
    if os.path.exists(FEEDBACK):
        for line in open(FEEDBACK, encoding="utf-8"):
            try:
                it = json.loads(line)
            except Exception:
                continue
            if not it.get("id"):
                it["id"] = hashlib.sha1(
                    f"{it.get('ts')}|{it.get('name')}|{(it.get('comment') or '')[:40]}".encode("utf-8")
                ).hexdigest()[:12]
            it.setdefault("done", False)
            it.setdefault("history", [])
            items.append(it)
    return items


def feedback_owner(item, user):
    """An entry belongs to a member when it carries their username, or, for
    entries written before usernames were stored, their display name."""
    if not user or user == "guest":
        return False
    return item.get("user") == user or (
        not item.get("user") and item.get("name") == display_name(user))


def feedback_update(fid, user, admin, comment=None, done=None):
    """Edit in place with history kept; the whole file is rewritten under
    the lock. Members may edit their own entries, admins any; only admins
    set the done mark."""
    with FEEDBACK_LOCK:
        items = feedback_items()
        hit = next((it for it in items if it["id"] == fid), None)
        if not hit or not (admin or feedback_owner(hit, user)):
            return False
        ts = time.strftime("%Y-%m-%dT%H:%M:%S")
        if comment is not None and comment != hit.get("comment"):
            hit["history"].append({"ts": ts, "user": user, "comment": hit.get("comment", "")})
            hit["comment"] = comment
            hit["edited"] = ts
        if done is not None and admin:
            hit["done"] = bool(done)
            hit["done_by"] = user if done else None
            hit["done_at"] = ts if done else None
        tmp = FEEDBACK + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            for it in items:
                f.write(json.dumps(it, ensure_ascii=False) + "\n")
        os.replace(tmp, FEEDBACK)
        return True
COOKIE_DAYS = 45
CONTACT = "hkim1596@knu.ac.kr"

# canonical display order for text stages (only those present are shown)
STAGE_ORDER = ["ia", "routeA", "routeB", "rules_ia", "rules_routeA",
               "rules_routeB", "llm_qwen_routeA", "llm_claude_routeA",
               "llm_qwen_routeB", "llm_claude_routeB", "llm_qwen_ia",
               "llm_claude_ia"]
STAGE_LABEL = {
    "ia": "IA baseline OCR", "routeA": "our OCR (layout route)",
    "routeB": "our OCR (vision-LLM route)", "rules_ia": "rules on IA text",
    "rules_routeA": "rules on layout route", "rules_routeB": "rules on VLM route",
    "llm_qwen_routeA": "LLM cleanup - Qwen (layout route)",
    "llm_claude_routeA": "LLM cleanup - Claude (layout route)",
    "llm_qwen_routeB": "LLM cleanup - Qwen (VLM route)",
    "llm_claude_routeB": "LLM cleanup - Claude (VLM route)",
    "llm_qwen_ia": "LLM cleanup - Qwen (IA text)",
    "llm_claude_ia": "LLM cleanup - Claude (IA text)",
}

# ---------------- data access ----------------

def cfg():
    try:
        return json.load(open(CONFIG, encoding="utf-8"))
    except Exception:
        return {"approved": False, "issues": []}


_CORPUS = {"mtime": None, "map": {}}


def corpus_issue_map():
    """The corpus list (config/corpus_issues.json) by id, re-read when the file changes (v0.18.0)."""
    p = os.path.join(ROOT, "config", "corpus_issues.json")
    try:
        mt = os.path.getmtime(p)
    except OSError:
        return {}
    if _CORPUS["mtime"] != mt:
        try:
            _CORPUS["map"] = {i["id"]: i for i in json.load(open(p, encoding="utf-8")).get("issues", [])}
        except Exception:
            _CORPUS["map"] = {}
        _CORPUS["mtime"] = mt
    return _CORPUS["map"]


def issue_by_id(iid):
    for i in cfg()["issues"]:
        if i["id"] == iid:
            return i
    i = corpus_issue_map().get(iid)
    if i:
        return dict({"genre": "", "format": "", "ia_identifier": ""}, **{k: (v if v is not None else "") for k, v in i.items()})
    return None


def automation_html(a):
    """How the automation made a record and how sure it is (the corpus issues; s13, v0.18.0)."""
    asm = a.get("assembly")
    fl = a.get("flags") or []
    if not asm and not fl:
        return ""
    conf = a.get("confidence")
    bits = []
    if asm:
        bits.append(esc(asm) if asm.startswith("made by") else f"assembled by the {esc(asm)}")
    if conf is not None:
        bits.append(f"the model's lowest confidence on its boxes {float(conf):.2f}")
    head = ("<b style='color:var(--warn)'>needs a look</b> · " if a.get("needs_look") else "") + " · ".join(bits)
    items = "".join(f"<li>{esc(f)}</li>" for f in fl[:30]) + (f"<li class='muted'>… {len(fl) - 30} more</li>" if len(fl) > 30 else "")
    return ("<div class='fine' style='margin:6px 0 10px;padding:8px 10px;border:1px solid var(--grid2);border-radius:8px'>"
            f"<div>{head or 'notes from the automation'}</div>" + (f"<ul style='margin:6px 0 0 18px'>{items}</ul>" if fl else "") + "</div>")


def automation_cells(a):
    """Three table cells for a record: how it was assembled, the model's confidence, its flags (v0.18.0)."""
    asm = a.get("assembly") or ""
    short = ("model" if asm.startswith("made by the model") else
             "rules + model" if asm.startswith(("rules, checked", "rules, with")) else ("rules" if asm else ""))
    if "(changed)" in asm:
        short += " (changed)"
    elif "applied" in asm:
        short += " (applied)"
    elif "disagrees" in asm:
        short += " (disagrees)"
    elif "set aside" in asm:
        short += " (set aside)"
    elif asm.endswith("agrees"):
        short += " (agrees)"
    conf = a.get("confidence")
    n_fl = len(a.get("flags") or []) if not isinstance(a.get("flags"), str) else len(json.loads(a.get("flags") or "[]"))
    look = a.get("needs_look")
    return (f"<td class='fine'>{esc(short)}</td><td class='num'>{'' if conf is None else f'{float(conf):.2f}'}</td>"
            f"<td class='num'>{('<b style=color:var(--warn)>⚑ ' if look else '') + (str(n_fl) if n_fl else '') + ('</b>' if look else '')}</td>")


def pages_of(iid):
    d = os.path.join(DATA, "pages", iid)
    if not os.path.isdir(d):
        return []
    # the pilot's working pages are PNG; the corpus downloader (s01c) writes JPEG
    return sorted(f for f in os.listdir(d) if f.startswith("page_") and f.endswith((".png", ".jpg")))


def stages_of(iid):
    out = []
    if os.path.exists(os.path.join(DATA, "raw", iid, "ia_text.txt")):
        out.append("ia")
    d = os.path.join(DATA, "text", iid)
    if os.path.isdir(d):
        out += [x for x in os.listdir(d) if os.path.isdir(os.path.join(d, x))]
    return [s for s in STAGE_ORDER if s in out] + sorted(set(out) - set(STAGE_ORDER))


_ia_cache = {}
def page_text(iid, stage, n):
    """Text of page n (1-based) at a stage; '' if missing."""
    p = os.path.join(DATA, "text", iid, stage, f"page_{n:04d}.txt")
    if os.path.exists(p):
        return open(p, encoding="utf-8", errors="replace").read()
    if stage == "ia":
        # fallback when s01b has not written per-page IA text yet
        if iid not in _ia_cache:
            rp = os.path.join(DATA, "raw", iid, "ia_text.txt")
            _ia_cache[iid] = (open(rp, encoding="utf-8", errors="replace")
                              .read().split("\x0c") if os.path.exists(rp) else [])
        pages = _ia_cache[iid]
        if len(pages) == 1:
            return ("[The Internet Archive text for this issue has no page "
                    "boundaries; run pipeline/s01b_ia_pages.py to split it "
                    "by pages.]" if n > 1 else pages[0])
        return pages[n - 1] if 0 < n <= len(pages) else ""
    return ""


def layout_of(iid, n):
    p = os.path.join(DATA, "layout", iid, f"page_{n:04d}.json")
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else None


def stage_input(stage):
    """Which stage a stage was computed FROM (for change highlighting)."""
    if stage.startswith("rules_"):
        return stage[len("rules_"):]
    if stage.startswith("llm_"):
        parts = stage.split("_", 2)          # llm, backend, src
        return "rules_" + parts[2] if len(parts) == 3 else None
    return None


STAGE_ENGINE = {"ia": "ABBYY OCR (Internet Archive)",
                "routeA": "Surya layout + recognition",
                "routeB": "vision LLM"}


def stage_page_meta(iid, stage):
    """Per-page meta (latency, model, cost) written by s03/s05: page name -> record."""
    p = os.path.join(DATA, "text", iid, stage, "meta.jsonl")
    out = {}
    if os.path.exists(p):
        for line in open(p, encoding="utf-8"):
            try:
                r = json.loads(line)
                out[r.get("page", "")] = r
            except Exception:
                pass
    return out


def issue_rates(iid):
    """Seconds per page for each stage of this issue, from timings.jsonl."""
    rates = {}
    for r in timings():
        if r.get("issue") != iid or not r.get("pages"):
            continue
        st, spp = r.get("stage"), r["seconds"] / r["pages"]
        key = None
        if st == "s02_layout_ocr":
            key = "routeA"
        elif st == "s03_vlm_ocr":
            key = "routeB"
        elif st == "s04_rules":
            key = f"rules_{r.get('src', 'ia')}"
        elif st == "s05_llm_clean":
            key = f"llm_{r.get('backend', '?')}_{r.get('src', '?')}"
        if key:
            rates[key] = spp
    return rates


def timings():
    p = os.path.join(DATA, "timings.jsonl")
    if not os.path.exists(p):
        return []
    out = []
    for line in open(p, encoding="utf-8"):
        try:
            out.append(json.loads(line))
        except Exception:
            pass
    return out


def articles_of(iid):
    p = os.path.join(DATA, "articles", iid, "articles.json")
    if not os.path.exists(p):
        return None
    with open(p, "rb") as f:
        raw = f.read()
    doc = json.loads(raw)
    # Digest the exact bytes used to render this form, not a later reread.
    doc["_assembly_sha256"] = hashlib.sha256(raw).hexdigest()
    return doc


def articles_index():
    p = os.path.join(DATA, "articles", "index.json")
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else []


def article_by_id(aid):
    m = re.match(r"(.+)_(?:a|u)\d+$", aid)
    if not m:
        return None, None
    d = effective_doc(m.group(1))
    if d:
        for a in d["articles"]:
            if a["article_id"] == aid:
                return a, d
    return None, None


CHAPTER_HEAD_RE = re.compile(r"^\s*(?:CHAPTER|Chapter|CHAP\.|PART|Part)\s+[IVXLC\d]+\b|^\s*[IVXL]{1,6}\.?\s*$|^\s*\d{1,2}\.?\s*$|"
                             r"^\s*(?:[IVXL]{1,6}|\d{1,2})\.\s+[A-Z][^\n]{2,60}$")

STATUS_CHIP = {
    "auto": "<span class='chip stA'>automatic</span>",
    "modified": "<span class='chip stM'>modified</span>",
    "verified": "<span class='chip stV'>verified</span>",
}

# workbench javascript (plain string; __TOKENS__ substituted per page)
WB_JS = r"""
var ISSUE="__ISSUE__", AID="__AID__", BASELINE="__BASELINE__", CAN=__CAN__, FIRSTPG=__FIRSTPG__;
var SEL=[];
function leftPage(){
  var wl=document.querySelector('.wbleft');
  if(!wl)return null;
  var top=wl.getBoundingClientRect().top,best=null;
  document.querySelectorAll('.wbleft .scanwrap').forEach(function(el){
    var r=el.getBoundingClientRect();
    if(best===null&&r.bottom>top+4){best={pg:el.id.replace('pg',''),d:top-r.top};}
  });
  return best;
}
function saveScroll(){
  try{
    var wl=document.querySelector('.wbleft'),wr=document.querySelector('.wbright');
    var lp=leftPage();
    sessionStorage.setItem('pulpwb:'+location.pathname,JSON.stringify({
      w:window.scrollY,l:wl?wl.scrollTop:0,r:wr?wr.scrollTop:0,pg:lp?lp.pg:null,d:lp?lp.d:0}));
  }catch(e){}
}
function post(params,to){params.issue=ISSUE;params.article_id=AID;params.assembly_sha256=BASELINE;
  saveScroll();
  fetch('/annotate',{method:'POST',
    headers:{'Content-Type':'application/x-www-form-urlencoded'},
    body:new URLSearchParams(params)}).then(function(r){
      if(r.status===403||(r.redirected&&/\/login/.test(r.url))){
        alert('Not saved: your login has ended or your account cannot annotate. Log in again and repeat the action.');
        location.href='/login';return;}
      if(r.status===409||r.status===503){return r.text().then(function(t){alert(t);});}
      if(!r.ok){alert('Not saved: the server answered '+r.status+'. Try again; if it repeats, leave feedback.');return;}
      if(to)location.href=to;else location.reload();
    }).catch(function(){alert('Not saved: the site could not be reached. Check the connection and try again.');});}
document.addEventListener('submit',function(){saveScroll();},true);
document.addEventListener('click',function(e){
  var t=e.target;
  while(t&&t!==document&&!(t.tagName==='BUTTON'&&t.classList.contains('mb')))t=t.parentNode;
  if(!t||t===document)return;
  e.preventDefault();
  var p=JSON.parse(t.getAttribute('data-p')||'{}');
  if(t.hasAttribute('data-sel')){
    var sel=t.previousElementSibling;
    if(!sel||sel.tagName!=='SELECT'||!sel.value)return;
    p[t.getAttribute('data-sel')]=sel.value;
  }
  post(p,p.back);
});
function fillTo(sel){
  if(sel.options.length>1||typeof TO_OPTS==='undefined')return;
  TO_OPTS.forEach(function(o){var e=document.createElement('option');e.value=o[0];e.textContent=o[1];sel.appendChild(e);});
}
document.addEventListener('mousedown',function(e){
  if(e.target&&e.target.tagName==='SELECT'&&e.target.classList.contains('todd'))fillTo(e.target);
},true);
document.addEventListener('focus',function(e){
  if(e.target&&e.target.tagName==='SELECT'&&e.target.classList.contains('todd'))fillTo(e.target);
},true);
document.addEventListener('touchstart',function(e){
  if(e.target&&e.target.tagName==='SELECT'&&e.target.classList.contains('todd'))fillTo(e.target);
},{passive:true,capture:true});
function selKey(k){
  document.querySelectorAll('.hl').forEach(function(e){e.classList.remove('hl');});
  document.querySelectorAll('[data-key="'+k+'"]').forEach(function(e){
    e.classList.add('hl');
    if(e.classList.contains('card')||e.classList.contains('othercard'))
      e.scrollIntoView({behavior:'smooth',block:'center'});
  });
  var g=document.querySelector('g[data-key="'+k+'"]');
  if(g){
    var wrap=g.closest('.scanwrap');
    if(wrap){scrollLeftTo(wrap.id.replace('pg',''));}
    g.classList.add('flash');
    setTimeout(function(){g.classList.remove('flash');},1600);
  }
}
function updSelbar(){
  var b=document.getElementById('selbar');
  if(!b)return;
  if(SEL.length){
    document.getElementById('sb_n').textContent=SEL.length;
    b.style.display='block';
  }else{b.style.display='none';}
  var n2=document.getElementById('ip_addsel_n');
  if(n2)n2.textContent=SEL.length;
  var row=document.getElementById('ip_addsel_row');
  if(row)row.style.display=SEL.length>1?'block':'none';
}
function toggleSel(g){
  var k=g.getAttribute('data-key');
  var i=SEL.indexOf(k);
  if(i>=0){SEL.splice(i,1);g.classList.remove('selbox');}
  else{SEL.push(k);g.classList.add('selbox');}
  updSelbar();
}
function addSelected(){
  if(SEL.length)post({act:'moveto_many',frags:SEL.join(','),to_id:AID});
}
function newFromSelected(){
  if(SEL.length)post({act:'new_from',frags:SEL.join(','),type:'story'});
}
function clearSel(){
  SEL=[];
  document.querySelectorAll('.selbox').forEach(function(e){e.classList.remove('selbox');});
  updSelbar();
}
function pickedKeys(){
  return [].map.call(document.querySelectorAll('.pick:checked'),function(c){return c.getAttribute('data-key');});
}
function updCardbar(){
  var b=document.getElementById('cardbar');
  if(!b)return;
  var n=pickedKeys().length;
  document.getElementById('cb_n').textContent=n;
  b.style.display=n?'block':'none';
}
document.addEventListener('click',function(ev){
  var t=ev.target.closest('[data-selkey]');
  if(!t)return;
  if(t.getAttribute('data-member')==='0'){
    if(CAN)toggleSel(t);
    showIncl(t);return;
  }
  selKey(t.getAttribute('data-selkey'));
});
function scrollLeftTo(pg){
  var el=document.getElementById('pg'+pg);
  var wl=document.querySelector('.wbleft');
  if(el&&wl){wl.scrollTop+=el.getBoundingClientRect().top-wl.getBoundingClientRect().top;}
}
function pgjump(){
  scrollLeftTo(document.getElementById('pgjump').value);
  return false;
}
window.addEventListener('load',function(){
  var saved=null;
  try{saved=JSON.parse(sessionStorage.getItem('pulpwb:'+location.pathname));}catch(e){}
  if(saved){
    var wl=document.querySelector('.wbleft'),wr=document.querySelector('.wbright');
    if(wl){
      var el=saved.pg?document.getElementById('pg'+saved.pg):null;
      if(el){wl.scrollTop=0;wl.scrollTop=el.getBoundingClientRect().top-wl.getBoundingClientRect().top+(saved.d||0);}
      else{wl.scrollTop=saved.l||0;}
    }
    if(wr)wr.scrollTop=saved.r||0;
    window.scrollTo(0,saved.w||0);
    setTimeout(function(){
      var el2=saved.pg?document.getElementById('pg'+saved.pg):null;
      if(el2&&wl){wl.scrollTop=0;wl.scrollTop=el2.getBoundingClientRect().top-wl.getBoundingClientRect().top+(saved.d||0);}
    },300);
  }else if(typeof FIRSTPG!=='undefined'&&FIRSTPG){scrollLeftTo(FIRSTPG);}
  var selq=new URLSearchParams(location.search).get('sel');
  if(selq){setTimeout(function(){selKey(selq);},60);}
  var cl=document.getElementById('ip_close');
  if(cl)cl.onclick=function(){document.getElementById('inclpanel').style.display='none';return false;};
  var sb=document.getElementById('sb_add');
  if(sb)sb.onclick=addSelected;
  var sn=document.getElementById('sb_new');
  if(sn)sn.onclick=newFromSelected;
  var sc=document.getElementById('sb_clear');
  if(sc)sc.onclick=clearSel;
  var lastPick=null;
  var allPicks=[].slice.call(document.querySelectorAll('.pick'));
  allPicks.forEach(function(c){
    c.addEventListener('click',function(e){
      e.stopPropagation();
      if(e.shiftKey&&lastPick&&lastPick!==c){
        var a=allPicks.indexOf(lastPick),b=allPicks.indexOf(c);
        if(a>b){var t=a;a=b;b=t;}
        for(var i=a;i<=b;i++)allPicks[i].checked=true;
      }
      lastPick=c;updCardbar();
    });
    c.addEventListener('change',updCardbar);
  });
  // a card's role chip: tick every card of that role (Shift: on the same scan page only)
  document.querySelectorAll('.card .rolechip').forEach(function(ch){
    ch.style.cursor='pointer';ch.title='tick every card with this role (Shift: on this page only)';
    ch.addEventListener('click',function(e){
      e.stopPropagation();
      var card=ch.closest('.card'),role=ch.textContent.trim();
      var pg=(card.querySelector('.ch .muted')||{textContent:''}).textContent.replace(/·.*$/,'').trim();
      var any=false;
      document.querySelectorAll('.card').forEach(function(cd){
        var rc=cd.querySelector('.rolechip'),pk=cd.querySelector('.pick');
        if(!pk||!rc||rc.textContent.trim()!==role)return;
        if(e.shiftKey){var pg2=(cd.querySelector('.ch .muted')||{textContent:''}).textContent.replace(/·.*$/,'').trim();if(pg2!==pg)return;}
        pk.checked=true;any=true;
      });
      if(any)updCardbar();
    });
  });
  var hover=null;
  document.querySelectorAll('.card').forEach(function(cd){cd.addEventListener('mouseenter',function(){hover=cd;});cd.addEventListener('mouseleave',function(){if(hover===cd)hover=null;});});
  var KEYROLES={'0':'','1':'title','2':'subtitle','3':'author','4':'chapter_number','5':'chapter_title','6':'section','7':'teaser','8':'synopsis','9':'note'};
  document.addEventListener('keydown',function(e){
    if(!CAN)return;
    var tg=e.target;if(tg&&(tg.tagName==='INPUT'||tg.tagName==='TEXTAREA'||tg.tagName==='SELECT'||tg.isContentEditable))return;
    if(e.key==='Escape'){document.querySelectorAll('.pick:checked').forEach(function(c){c.checked=false;});updCardbar();return;}
    if(e.key===' '&&hover){var pk=hover.querySelector('.pick');if(pk){pk.checked=!pk.checked;lastPick=pk;updCardbar();e.preventDefault();}return;}
    if(e.key in KEYROLES&&!e.ctrlKey&&!e.metaKey&&!e.altKey){
      var k=pickedKeys();
      if(k.length){post({act:'role_many',frags:k.join(','),role:KEYROLES[e.key]});}
      else if(hover){var key=hover.getAttribute('data-key');if(key)post({act:'role',frag:key,role:KEYROLES[e.key]});}
    }
  });
  document.querySelectorAll('#cardbar .cbr').forEach(function(b){b.onclick=function(){var k=pickedKeys();if(k.length)post({act:'role_many',frags:k.join(','),role:b.getAttribute('data-role')});};});
  var cn=document.getElementById('cb_new');
  if(cn)cn.onclick=function(){var k=pickedKeys();if(k.length)post({act:'new_from',frags:k.join(','),type:'story'});};
  var co=document.getElementById('cb_out');
  if(co)co.onclick=function(){var k=pickedKeys();if(k.length)post({act:'remove_frags',frags:k.join(',')});};
  var cc=document.getElementById('cb_clear');
  if(cc)cc.onclick=function(){document.querySelectorAll('.pick:checked').forEach(function(c){c.checked=false;});updCardbar();};
});
function showIncl(g){
  var p=document.getElementById('inclpanel');
  if(!p)return;
  document.getElementById('ip_id').textContent=g.getAttribute('data-boxid')||'';
  document.getElementById('ip_info').textContent=g.getAttribute('data-info')||'';
  document.getElementById('ip_snip').textContent=g.getAttribute('data-snip')||'(no text)';
  var add=document.getElementById('ip_add');
  if(add){add.onclick=function(){post({act:'moveto',frag:g.getAttribute('data-key'),to_id:AID});};}
  var asel=document.getElementById('ip_addsel');
  if(asel){asel.onclick=addSelected;}
  var rng=document.getElementById('ip_range');
  if(rng){
    var pgof=(g.closest('.scanwrap')||{id:'pg0'}).id.replace('pg','');
    var inp=document.getElementById('ip_thru');
    if(inp&&!inp.value)inp.value=pgof;
    rng.onclick=function(){
      post({act:'moveto_range',frag:g.getAttribute('data-key'),
            to_id:AID,thru:document.getElementById('ip_thru').value});
    };
  }
  var ow=document.getElementById('ip_openowner');
  var link=g.getAttribute('data-ownerlink');
  if(ow){if(link){ow.style.display='';ow.href=link;}else{ow.style.display='none';}}
  p.style.display='block';
  updSelbar();
}
if(CAN){
  var cards=document.getElementById('cards');
  if(cards){
    var dragging=null;
    cards.querySelectorAll('.pick').forEach(function(ck){
      ck.addEventListener('mousedown',function(e){e.stopPropagation();});
    });
    cards.querySelectorAll('.card').forEach(function(c){
      c.addEventListener('dragstart',function(){dragging=c;c.classList.add('dragging');});
      c.addEventListener('dragend',function(){c.classList.remove('dragging');dragging=null;});
      c.addEventListener('dragover',function(e){
        e.preventDefault();
        if(!dragging||dragging===c)return;
        var r=c.getBoundingClientRect();
        if(e.clientY < r.top + r.height/2) cards.insertBefore(dragging,c);
        else cards.insertBefore(dragging,c.nextSibling);
      });
    });
    cards.addEventListener('drop',function(e){
      e.preventDefault();
      var order=[].map.call(cards.querySelectorAll('.card'),function(c){
        return c.getAttribute('data-key');}).join(',');
      post({act:'order_js',order:order});
    });
    cards.addEventListener('dragover',function(e){e.preventDefault();});
  }
  function fillPos(sel){
    var n=parseInt(sel.getAttribute('data-n')||'0');
    if(sel.options.length>=n)return;
    var cur=parseInt(sel.getAttribute('data-pos')||'1');
    sel.innerHTML='';
    for(var i=1;i<=n;i++){var o=document.createElement('option');o.value=i;o.textContent=i;
      if(i===cur)o.selected=true;sel.appendChild(o);}
  }
  document.querySelectorAll('.posdd').forEach(function(sel){
    sel.addEventListener('mousedown',function(e){e.stopPropagation();fillPos(sel);});
    sel.addEventListener('touchstart',function(){fillPos(sel);},{passive:true});
    sel.addEventListener('focus',function(){fillPos(sel);});
    sel.addEventListener('change',function(){
      var cc=document.getElementById('cards');
      var keys=[].map.call(cc.querySelectorAll('.card'),function(c){
        return c.getAttribute('data-key');});
      var k=sel.getAttribute('data-key');
      var from=keys.indexOf(k);
      if(from<0)return;
      keys.splice(from,1);
      var to=Math.min(Math.max(parseInt(sel.value)-1,0),keys.length);
      keys.splice(to,0,k);
      post({act:'order_js',order:keys.join(',')});
    });
  });
  document.querySelectorAll('.cardtext').forEach(function(el){
    el.addEventListener('dblclick',function(){
      if(el.querySelector('textarea'))return;
      var orig=el.textContent;
      el.innerHTML='';
      var ta=document.createElement('textarea');ta.className='editbox';ta.value=orig;
      var sv=document.createElement('button');sv.textContent='save correction';
      var ca=document.createElement('button');ca.textContent='cancel';
      ca.style.marginLeft='8px';
      sv.onclick=function(){post({act:'fragtext',frag:el.getAttribute('data-key'),text:ta.value});};
      ca.onclick=function(){el.textContent=orig;};
      el.appendChild(ta);el.appendChild(sv);el.appendChild(ca);
    });
  });
}
"""


# ---------------- auth ----------------

def secret():
    if not os.path.exists(SECRET_FILE):
        os.makedirs(os.path.dirname(SECRET_FILE), exist_ok=True)
        with open(SECRET_FILE, "w") as f:
            f.write(pysecrets.token_hex(32))
        os.chmod(SECRET_FILE, 0o600)
    return open(SECRET_FILE).read().strip()


def site_password():
    try:
        return open(PASS_FILE).read().strip()
    except Exception:
        return None  # no file -> site open


USERS_LOCK = threading.Lock()

# Page-strip previews: the full scans are ~2-5 MB each and an issue has
# 116-164 pages, so the workbench serves a small cached JPEG per page
# instead (the per-page viewer keeps the full-resolution scan).
THUMB_PX = 900
THUMB_LOCK = threading.Lock()


def users():
    """Named accounts, or None when no users file exists (guest-only mode)."""
    try:
        return json.load(open(USERS_FILE, encoding="utf-8"))
    except Exception:
        return None


def save_users(u):
    with open(USERS_FILE, "w", encoding="utf-8") as f:
        json.dump(u, f, ensure_ascii=False, indent=1)
    try:
        os.chmod(USERS_FILE, 0o600)
    except Exception:
        pass


def account_status(rec):
    return rec.get("status", "active")   # older accounts lack the field


def is_admin(username):
    u = (users() or {}).get(username or "")
    return bool(u) and u.get("role") == "admin" \
        and account_status(u) == "active"


def check_user(username, password):
    """True only for an ACTIVE account with the right password."""
    u = (users() or {}).get(username)
    if not u or account_status(u) != "active":
        return False
    h = hashlib.sha256((u["salt"] + password).encode()).hexdigest()
    return hmac.compare_digest(h, u["pw"])


def is_pending(username):
    u = (users() or {}).get(username)
    return bool(u) and account_status(u) == "pending"


def display_name(username):
    u = (users() or {}).get(username)
    return (u or {}).get("name") or username


def make_token(user):
    exp = str(int(time.time()) + COOKIE_DAYS * 86400)
    payload = f"{user}|{exp}"
    sig = hmac.new(secret().encode(), payload.encode(),
                   hashlib.sha256).hexdigest()
    return f"{payload}|{sig}"


def token_user(tok):
    """Return the username ('guest' included) for a valid cookie, else None."""
    try:
        user, exp, sig = tok.split("|")
        good = hmac.new(secret().encode(), f"{user}|{exp}".encode(),
                        hashlib.sha256).hexdigest()
        if hmac.compare_digest(sig, good) and int(exp) > time.time():
            return user
    except Exception:
        pass
    return None


# ---------------- annotations: append-only event log ----------------

def ann_events(iid):
    p = os.path.join(ANNDIR, f"{iid}.jsonl")
    out = []
    if os.path.exists(p):
        for line in open(p, encoding="utf-8"):
            try:
                out.append(json.loads(line))
            except Exception:
                pass
    return out


ARCHDIR = os.path.join(DATA, "assembly_archive")


def archived_ann_events():
    """Every human action made on an assembly that was later replaced
    (scripts/switch_assembly.py moves the logs to
    data/assembly_archive/<stamp>/annotations/). Each event carries
    _archive = the stamp. The article ids in these events name records of
    the archived assembly, not the live one, so they are shown on the
    boards as work done, never linked to a live record."""
    out = []
    if not os.path.isdir(ARCHDIR):
        return out
    for stamp in sorted(os.listdir(ARCHDIR)):
        d = os.path.join(ARCHDIR, stamp, "annotations")
        if not os.path.isdir(d):
            continue
        for f in sorted(os.listdir(d)):
            if not f.endswith(".jsonl") or f.startswith("._"):
                continue
            for line in open(os.path.join(d, f), encoding="utf-8"):
                try:
                    e = json.loads(line)
                except Exception:
                    continue
                e["_archive"] = stamp
                out.append(e)
    return out


def all_ann_events():
    """Live events (every issue) plus the archived ones, oldest first."""
    out = []
    if os.path.isdir(ANNDIR):
        for f in os.listdir(ANNDIR):
            if f.endswith(".jsonl") and not f.startswith("._"):
                for line in open(os.path.join(ANNDIR, f), encoding="utf-8"):
                    try:
                        out.append(json.loads(line))
                    except Exception:
                        pass
    out += archived_ann_events()
    out.sort(key=lambda e: e.get("ts", ""))
    return out


LOGINS = os.path.join(DATA, "logins.jsonl")


def log_login(user):
    """One line per successful login (feedback of 2026-09-04: 'User log should show
    log in time as well'); shown on the activity page."""
    try:
        os.makedirs(DATA, exist_ok=True)
        with open(LOGINS, "a", encoding="utf-8") as f:
            f.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "user": user, "action": "login"}) + "\n")
    except Exception:
        pass


def login_events():
    out = []
    if os.path.exists(LOGINS):
        for line in open(LOGINS, encoding="utf-8"):
            try:
                out.append(json.loads(line))
            except Exception:
                pass
    return out


def ann_append(iid, user, action, payload):
    os.makedirs(ANNDIR, exist_ok=True)
    with open(os.path.join(ANNDIR, f"{iid}.jsonl"), "a",
              encoding="utf-8") as f:
        f.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%S"),
                            "user": user, "issue": iid, "action": action,
                            **payload}, ensure_ascii=False) + "\n")


_regions_cache = {}
def page_regions(iid, pno):
    key = (iid, pno)
    if key not in _regions_cache:
        p = os.path.join(DATA, "layout", iid, f"page_{pno:04d}.json")
        try:
            regs = json.load(open(p, encoding="utf-8"))["regions"]
        except Exception:
            regs = []
        _regions_cache[key] = sorted(regs, key=lambda r: r.get("order", 0))
    return _regions_cache[key]


def fragkey(fr):
    if fr.get("mid") is not None:           # manually added text segment
        return f"m:{fr['mid']}"
    return f"{fr['page']}:{'-'.join(str(x) for x in fr['region_ids'])}"


def frag_text(iid, fr, overrides=None):
    """A fragment's OCR text; a human per-segment correction wins."""
    if overrides:
        o = overrides.get(fragkey(fr))
        if o is not None:
            return o
    if fr.get("mid") is not None:           # manual segment: text lives in
        return ""                           # overrides only
    regs = page_regions(iid, fr["page"])
    parts = []
    for ridx in fr["region_ids"]:
        if 0 <= ridx < len(regs):
            parts.append(regs[ridx].get("text") or "")
    return "\n".join(parts)


def assemble_text(iid, fragments, overrides=None):
    texts = [frag_text(iid, fr, overrides) for fr in fragments]
    try:
        import sys as _sys
        _p = os.path.join(ROOT, "pipeline")
        if _p not in _sys.path:
            _sys.path.insert(0, _p)
        from s07_articles import clean_text, join_boxes
        return clean_text(join_boxes(texts))     # one paragraph per box; a split paragraph rejoined (v0.16.0)
    except Exception:
        return "\n".join(texts)


def effective_doc(iid):
    """Machine articles + replayed human annotations -> what the site shows.

    The machine output is never modified; every human action is one JSONL
    event with its user and time, replayed here in order.
    """
    doc = articles_of(iid)
    if not doc:
        return None
    arts = []
    for a in doc["articles"]:
        # region-level granularity: every layout box is its own unit, so
        # every box gets its own id, card, and controls on the workbench.
        # The machine sometimes lists the same region twice in one
        # article (overlapping fragments) — keep only the first copy.
        expl = []
        seen_regions = set()
        for f in a["fragments"]:
            for r in f["region_ids"]:
                rk = f"{f['page']}:{r}"
                if rk in seen_regions:
                    continue
                seen_regions.add(rk)
                expl.append({"page": f["page"], "region_ids": [r]})
        arts.append({**a, "fragments": expl,
                     "status": "auto", "verified_by": None,
                     "verified_at": None, "modified_by": [],
                     "text_override": None, "last_mod": ""})
    byid = {a["article_id"]: a for a in arts}
    user_furniture = []
    overrides = {}
    # roles the machine assigned (assembly v2: title, subtitle, author, teaser, chapter, caption,
    # heading); human role events replayed below override them. The workbench's names: a chapter
    # region is chapter_number when it is the numbered line, else chapter_title; a heading inside
    # the piece (a letter's title in The Eyrie) is a section
    roles = {}
    for a in arts:
        for k, role in (a.get("roles") or {}).items():
            if role in ("title", "subtitle", "author", "teaser", "caption", "note", "synopsis"):
                roles[k] = role
            elif role == "chapter":
                try:
                    pno, r = k.split(":")
                    regs = page_regions(iid, int(pno))
                    txt = (regs[int(r)].get("text") or "") if 0 <= int(r) < len(regs) else ""
                except Exception:
                    txt = ""
                roles[k] = "chapter_number" if CHAPTER_HEAD_RE.match(txt.strip().split("\n")[0] if txt.strip() else "") else "chapter_title"
            elif role == "heading":
                roles[k] = "section"
    n_manual = 0
    uns = []
    for u in doc.get("unsorted", []):
        segs = u.get("segments") or u.get("region_ids") or []
        if u.get("page") is not None:
            for r in segs:
                uns.append({"page": u["page"], "region_ids": [r]})
    mach_furn = []
    for u in doc.get("furniture", []):
        segs = u.get("segments") or ([u["idx"]] if u.get("idx") is not None else [])     # s07 units / s08 regions
        if u.get("page") is not None:
            for r in segs:
                mach_furn.append({"page": u["page"], "region_ids": [r], "why": u.get("why")})
    n_user = 0

    def synth(k):
        """A fragment for a bare region key (page:r) — lets annotators pull
        in page furniture or regions the machine never assigned."""
        try:
            pno, r = k.split(":")
            pno, r = int(pno), int(r)
        except Exception:
            return None
        regs = page_regions(iid, pno)
        if 0 <= r < len(regs):
            return {"page": pno, "region_ids": [r]}
        return None

    def findfrag(k):
        for a in arts:
            for fr in a["fragments"]:
                if fragkey(fr) == k:
                    return a, fr
        for fr in uns:                      # claiming an unsorted segment
            if fragkey(fr) == k:
                return "unsorted", fr
        return None, None

    _rp_cache = {}

    def readpos(fr):
        """(page, position in the page's reading order) — where a
        fragment sits on the physical page; manual segments sort last."""
        if fr.get("mid") is not None:
            return (10 ** 9, 10 ** 9)
        p = fr["page"]
        if p not in _rp_cache:
            regs = page_regions(iid, p)
            order = sorted(range(len(regs)),
                           key=lambda r: regs[r].get("order", r))
            _rp_cache[p] = {r: i for i, r in enumerate(order)}
        r0 = fr["region_ids"][0] if fr["region_ids"] else 0
        return (p, _rp_cache[p].get(r0, 10 ** 9))

    def insert_pos(frags, fr):
        rp = readpos(fr)
        for i, f2 in enumerate(frags):
            if readpos(f2) > rp:
                return i
        return len(frags)

    def touch(a, ev):
        if ev["user"] not in a["modified_by"]:
            a["modified_by"].append(ev["user"])
        a["last_mod"] = ev["ts"]

    for ev in ann_events(iid):
        act = ev.get("action")
        aid = ev.get("article_id")
        a = byid.get(aid)
        if act == "set_meta" and a:
            for k in ("title", "author", "type", "ad_class", "advertiser", "excerpt_of", "n_items", "department",
                      "part_label", "part_n", "part_total", "illustrator"):
                if k in ev:
                    if k in ("part_label", "part_n", "part_total"):
                        ser = a.get("serial") or {"part_label": None, "part_n": None, "part_total": None, "source": "annotator"}
                        v = ev[k]
                        if k != "part_label":
                            try:
                                v = int(v) if str(v).strip() else None
                            except ValueError:
                                v = None
                        ser[k] = v or None
                        ser["source"] = "annotator"
                        a["serial"] = ser if any(ser.get(x) for x in ("part_label", "part_n", "part_total")) else None
                    else:
                        a[k] = ev[k] or None
            if a.get("type") == "serial_part":
                # the old dropdown item: an instalment is a story with serial fields (decision of 2026-09-04)
                a["type"] = "story"
                a["serial"] = a.get("serial") or {"part_label": None, "part_n": None, "part_total": None, "source": "annotator"}
            if "contains_excerpt" in ev:
                a["contains_excerpt"] = bool(ev["contains_excerpt"])
            touch(a, ev)
        elif act == "new_article":
            # several boxes into one new record at once (a story the machine never started, or
            # boxes taken out of a record and kept aside as one loose record)
            n_user += 1
            na = {"article_id": f"{iid}_u{n_user:03d}", "type": ev.get("type") or "story",
                  "title": ev.get("title") or None, "author": None, "pages": [],
                  "fragments": [], "text": "", "status": "auto",
                  "verified_by": None, "verified_at": None,
                  "modified_by": [], "text_override": None, "last_mod": "",
                  "flags": (["loose boxes taken out of " + ev["from_id"]] if ev.get("from_id") else [])}
            for k in ev.get("frags") or []:
                fr = None
                for a2 in arts:
                    hits = [f2 for f2 in a2["fragments"] if fragkey(f2) == k]
                    if hits:
                        for f2 in hits:
                            a2["fragments"].remove(f2)
                        fr = hits[0]
                        touch(a2, ev)
                for f2 in [f2 for f2 in uns if fragkey(f2) == k]:
                    uns.remove(f2)
                    if fr is None:
                        fr = f2
                if fr is None:
                    fr = synth(k)
                if fr is not None:
                    na["fragments"].insert(insert_pos(na["fragments"], fr), fr)
            arts.append(na)
            byid[na["article_id"]] = na
            touch(na, ev)
        elif act == "set_text" and a:
            a["text_override"] = ev.get("text", "")
            touch(a, ev)
        elif act == "set_frag_order" and a:
            want = ev.get("order", [])
            cur = {fragkey(fr): fr for fr in a["fragments"]}
            newlist = [cur[k] for k in want if k in cur]
            newlist += [fr for fr in a["fragments"]
                        if fragkey(fr) not in want]
            a["fragments"] = newlist
            touch(a, ev)
        elif act == "move_frag":
            # A human claim is definitive: remove EVERY copy of this
            # region everywhere (the machine sometimes assigned one box
            # to two records), then place one copy at its reading-order
            # position in the target.
            k = ev.get("frag", "")
            tgt = byid.get(ev.get("to_id", ""))
            if ev.get("to_id") != "new" and not tgt:
                # the target record is gone (a refresh joined or dropped it): the box stays where it is
                # rather than becoming a loose record of its own (v0.16.0)
                src, _fr = findfrag(k)
                if src not in (None, "unsorted"):
                    touch(src, ev)
                continue
            fr = None
            for a2 in arts:
                hits = [f2 for f2 in a2["fragments"] if fragkey(f2) == k]
                if hits:
                    for f2 in hits:
                        a2["fragments"].remove(f2)
                    fr = hits[0]
                    if a2["article_id"] != ev.get("to_id"):
                        touch(a2, ev)
            for f2 in [f2 for f2 in uns if fragkey(f2) == k]:
                uns.remove(f2)
                if fr is None:
                    fr = f2
            if fr is None:
                fr = synth(k)               # furniture / unassigned box
                if fr is None:
                    continue
            if ev.get("to_id") == "new" or not tgt:
                n_user += 1
                na = {"article_id": f"{iid}_u{n_user:03d}", "type": "story",
                      "title": None, "author": None, "pages": [],
                      "fragments": [fr], "text": "", "status": "auto",
                      "verified_by": None, "verified_at": None,
                      "modified_by": [], "text_override": None,
                      "last_mod": ""}
                arts.append(na)
                byid[na["article_id"]] = na
                touch(na, ev)
            else:
                tgt["fragments"].insert(insert_pos(tgt["fragments"], fr), fr)
                touch(tgt, ev)
        elif act == "frag_furniture":
            src, fr = findfrag(ev.get("frag", ""))
            if not fr and synth(ev.get("frag", "")):
                fr, src = synth(ev.get("frag", "")), None
            if fr:
                if src == "unsorted":
                    uns.remove(fr)
                elif src is not None:
                    src["fragments"].remove(fr)
                    touch(src, ev)
                user_furniture.append({"frag": ev.get("frag"),
                                       "by": ev["user"], "ts": ev["ts"], "why": ev.get("why") or ""})
        elif act == "edit_frag_text":
            k = ev.get("frag", "")
            overrides[k] = ev.get("text", "")
            a2, _fr = findfrag(k)
            if a2 and a2 != "unsorted":
                touch(a2, ev)
        elif act == "set_role":
            k = ev.get("frag", "")
            role = ev.get("role", "")
            a2, fr2 = findfrag(k)
            if not fr2 or a2 == "unsorted":
                continue
            old_role = roles.get(k)
            if role:
                roles[k] = role
            else:
                roles.pop(k, None)
            fields = {x for x in (role, old_role) if x in ("title", "subtitle", "author", "teaser")}
            if fields:
                # the field holds the words of EVERY box with that role, in reading order (Sujin's note of
                # 2026-09-03: a title set in two boxes was overwritten by the box pressed last)
                for fld in fields:
                    parts = []
                    seen_norm = set()
                    for fr3 in sorted(a2["fragments"], key=readpos):
                        if roles.get(fragkey(fr3)) == fld:
                            t3 = " ".join(frag_text(iid, fr3, overrides).split())
                            n3 = re.sub(r"[^a-z0-9 ]+", " ", t3.lower()).strip()
                            if n3 in seen_norm:
                                continue                      # the title set twice (display and text sizes): once
                            seen_norm.add(n3)
                            parts.append(t3)
                    val = " ".join(x for x in parts if x)
                    if fld == "author":
                        # the field holds the name; the segments keep "By" / "Conducted by"
                        val = re.sub(r"^\s*(?:conducted |edited |compiled |arranged )?by[\s:.]+", "", val, flags=re.I).strip()
                        val = re.sub(r"\s+(?:conducted |edited |compiled |arranged )?by[\s:.]+", " ", val, flags=re.I).strip()
                    a2[fld] = val or None
            touch(a2, ev)
        elif act == "add_manual" and a:
            n_manual += 1
            fr = {"page": 0, "region_ids": [], "mid": n_manual}
            overrides[fragkey(fr)] = ev.get("text", "")
            a["fragments"].append(fr)
            touch(a, ev)
        elif act == "merge" and a:
            tgt = byid.get(ev.get("into_id", ""))
            if tgt and tgt is not a:
                tgt["fragments"].extend(a["fragments"])
                a["fragments"] = []
                touch(a, ev)
                touch(tgt, ev)
        elif act == "verify" and a:
            a["verified_by"] = ev["user"]
            a["verified_at"] = ev["ts"]
        elif act == "unverify" and a:
            a["verified_by"] = None
            a["verified_at"] = None

    out = []
    for a in arts:
        if not a["fragments"] and not a["text_override"]:
            continue  # emptied by moves/merges
        a["pages"] = sorted({fr["page"] for fr in a["fragments"]
                             if fr["page"]}) or a["pages"]
        # segments marked title/subtitle/author live in those fields, not in
        # the running text
        body_frs = [fr for fr in a["fragments"]
                    if roles.get(fragkey(fr)) not in
                    ("title", "subtitle", "author", "teaser", "note", "synopsis")]
        a["text"] = (a["text_override"] if a["text_override"] is not None
                     else assemble_text(iid, body_frs, overrides))
        if a["verified_at"] and a["verified_at"] >= a["last_mod"]:
            a["status"] = "verified"
        elif a["modified_by"]:
            a["status"] = "modified"
        out.append(a)
    return {**doc, "articles": out, "unsorted": uns,
            "machine_furniture": mach_furn,
            "frag_overrides": overrides, "frag_roles": roles,
            "user_furniture": user_furniture}


def issue_frag_map(iid, doc):
    """EVERY layout region of every page gets a short unique id like 12A
    (page 12, first box in reading order) — page numbers and running heads
    included — plus its current classification: which article owns it, or
    furniture / unsorted / unassigned."""
    art_of = {}
    for a in doc["articles"]:
        for fr in a["fragments"]:
            k = fragkey(fr)
            if k not in art_of:     # machine double-assignments: first wins
                art_of[k] = (a["article_id"], a.get("title"))
    ufurn = {u.get("frag"): (u.get("why") or "") for u in doc.get("user_furniture", [])}
    mfurn = {fragkey(fr): (fr.get("why") or "") for fr in doc.get("machine_furniture", [])}
    unsrt = {fragkey(fr) for fr in doc.get("unsorted", [])}

    per_page, ids = {}, {}
    laydir = os.path.join(DATA, "layout", iid)
    pfiles = (sorted(f for f in os.listdir(laydir)
                     if f.startswith("page_") and f.endswith(".json"))
              if os.path.isdir(laydir) else [])
    for pf in pfiles:
        pno = int(pf[5:9])
        regs = page_regions(iid, pno)
        order = sorted(range(len(regs)),
                       key=lambda r: regs[r].get("order", r))
        lst = []
        for i, r in enumerate(order):
            key = f"{pno}:{r}"
            rid = f"{pno}{chr(65 + i) if i < 26 else 'Z' + str(i)}"
            owner, title, kind = None, None, "unassigned"
            if key in art_of:
                owner, title = art_of[key]
                kind = "article"
            elif key in ufurn or key in mfurn:
                kind = "furniture"
                why = ufurn.get(key) if key in ufurn else mfurn.get(key)
                if why and "picture" in why or (why and "illustration" in why):
                    title = "text in picture"
                else:
                    title = ("marked not story text" if key in ufurn
                             else ("page furniture" + (f" ({why})" if why else "")))
            elif key in unsrt:
                kind = "unsorted"
                title = "unsorted"
            lst.append({"key": key, "id": rid, "owner": owner,
                        "title": title, "kind": kind, "region_ids": [r],
                        "page": pno, "label": regs[r].get("label", "")})
            ids[key] = rid
        per_page[pno] = lst
    return per_page, ids


# ---------------- html helpers ----------------

CENTER_BAR = '<div class="dhec-bar"><div><a href="https://www.digihumeng.org/">Digital Humanities Engineering Center ↗</a></div></div>'

CSS = """
.dhec-bar{background:#852c32;color:#fff}
.dhec-bar>div{max-width:1200px;margin:0 auto;padding:0 20px}
.dhec-bar a,.dhec-bar a:visited,.dhec-bar a:hover{display:inline-flex;align-items:center;min-height:36px;color:#fff;text-decoration:none;font:600 14px/1.4 system-ui,-apple-system,"Segoe UI",sans-serif}
.dhec-bar a:hover,.dhec-bar a:focus-visible{text-decoration:underline;text-underline-offset:3px}
.dhec-bar a:focus-visible{outline:2px solid #fff;outline-offset:-2px}
@media(max-width:600px){.dhec-bar a,.dhec-bar a:visited,.dhec-bar a:hover{font-size:13px}}
@media print{.dhec-bar{display:none}}
:root{color-scheme:light;
  --page:#f7f7f4;--surface:#fdfdfc;--surface2:#f1f1ec;--ink:#101010;--ink2:#4e4d49;--muted:#8a8880;
  --grid:#e2e1da;--grid2:#cfcec6;--accent:#4a3aa7;--accent2:#2a78d6;--warn:#eb6834;--green:#1baf7a;--green2:#178f64;
  --purple2:#8a5cc7;--border:rgba(16,16,16,.10);--okbg:rgba(27,175,122,.14);--warnbg:rgba(235,104,52,.14);--accbg:rgba(74,58,167,.10);
  --shadow:0 4px 18px rgba(0,0,0,.18)}
@media (prefers-color-scheme:dark){:root{color-scheme:dark;
  --page:#0d0d0e;--surface:#19191b;--surface2:#202023;--ink:#f5f5f2;--ink2:#c3c2ba;--muted:#8a8880;
  --grid:#2b2b2e;--grid2:#3a3a3e;--accent:#9085e9;--accent2:#3987e5;--warn:#d95926;--green:#1baf7a;--green2:#2fc98f;
  --purple2:#a98be0;--border:rgba(245,245,242,.12);--okbg:rgba(27,175,122,.18);--warnbg:rgba(235,104,52,.18);--accbg:rgba(144,133,233,.16);
  --shadow:0 4px 18px rgba(0,0,0,.5)}}
*{box-sizing:border-box}
body{margin:0;background:var(--page);color:var(--ink);font:15px/1.55 system-ui,-apple-system,"Segoe UI",sans-serif}
a{color:var(--accent2)}
.wrap{max-width:1200px;margin:0 auto;padding:22px 20px 60px}
.sitemark{display:flex;align-items:baseline;gap:10px;flex-wrap:wrap}
.sitemark .tag{font-size:11px;font-weight:800;letter-spacing:.08em;color:var(--accent);border:1.5px solid var(--accent);border-radius:99px;padding:2px 10px;text-decoration:none;white-space:nowrap}
.sitemark .sub{color:var(--ink2);font-size:13.5px}
.sitemark .sub a{color:var(--ink);text-decoration:none;font-weight:600}
.sitemark .home{margin-left:auto;color:var(--ink2);text-decoration:none;font-size:12.5px;font-weight:600;border:1px solid var(--border);border-radius:99px;padding:3px 11px;white-space:nowrap}
.sitemark .home:hover{background:var(--surface);color:var(--ink);border-color:var(--accent)}
nav.top{display:flex;gap:2px;flex-wrap:wrap;align-items:center;margin:14px 0 0;padding:4px 0 6px}
nav.top+nav.top{margin-top:0;border-bottom:1px solid var(--grid);padding-bottom:10px;margin-bottom:8px}
nav.top .navgrp{font-size:10.5px;font-weight:800;letter-spacing:.08em;color:var(--muted);margin-right:6px;min-width:64px}
nav.top a{color:var(--ink2);text-decoration:none;font-size:13.5px;font-weight:600;padding:4px 9px;border-radius:8px}
nav.top a:hover{background:var(--surface);color:var(--ink)}
nav.top a.on{color:var(--accent);background:var(--accbg)}
h1{font-size:25px;line-height:1.25;margin:10px 0 6px}
h2{font-size:19px;margin:26px 0 8px}
h3{font-size:15.5px;margin:14px 0 6px}
p{margin:8px 0}
.lede{font-size:15.5px}
.muted{color:var(--ink2)}
.fine{font-size:12.5px;color:var(--muted)}
details.howto{background:var(--surface);border:1px solid var(--border);border-left:3px solid var(--accent2);border-radius:0 10px 10px 0;padding:8px 14px;margin:10px 0 14px;font-size:13.5px;color:var(--ink2)}
details.howto summary{cursor:pointer;font-weight:700;font-size:12px;letter-spacing:.05em;color:var(--accent2)}
details.howto[open] summary{margin-bottom:6px}
.howto{background:var(--surface);border:1px solid var(--border);border-left:3px solid var(--accent2);border-radius:0 10px 10px 0;padding:8px 14px;margin:10px 0 14px;font-size:13.5px;color:var(--ink2)}
.howto .t{font-weight:700;font-size:12px;letter-spacing:.05em;color:var(--accent2);margin-bottom:4px}
.doctrine{border-left:3px solid var(--accent);padding:8px 14px;margin:16px 0;color:var(--ink);font-size:15px;background:var(--surface);border-radius:0 10px 10px 0}
.card{background:var(--surface);border:1px solid var(--border);border-radius:12px;padding:0;margin:0 0 10px}
.card.pad{padding:14px 18px;margin:12px 0}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:12px}
@media (max-width:680px){.grid2{grid-template-columns:1fr}}
.stats{display:flex;gap:22px;flex-wrap:wrap;margin:12px 0 4px}
.stat{font-size:24px;font-variant-numeric:tabular-nums;font-weight:400;color:var(--ink)}
.stat span{font-size:12px;color:var(--ink2);display:block;font-variant-numeric:normal}
.stat.zero{color:var(--muted)}
.stagestrip{display:grid;grid-template-columns:repeat(5,1fr);gap:8px;margin:14px 0}
@media (max-width:680px){.stagestrip{grid-template-columns:1fr 1fr}}
.stage{border:1px solid var(--border);background:var(--surface);border-radius:10px;padding:10px 12px;font-size:12.5px;color:var(--ink2)}
.stage span.t{display:block;color:var(--ink);font-size:13px;margin-bottom:3px}
.empty{border:1.5px dashed var(--grid2);border-radius:12px;padding:16px 18px;color:var(--ink2);margin:14px 0;font-size:14px}
table{border-collapse:collapse;width:100%;font-size:13.5px;margin:10px 0}
th{text-align:left;color:var(--ink2);font-size:12px;letter-spacing:.04em;font-weight:400;border-bottom:1px solid var(--grid);padding:6px 10px 6px 0;vertical-align:bottom}
td{border-bottom:1px solid var(--grid);padding:7px 10px 7px 0;vertical-align:top}
th.num,td.num{text-align:right;font-variant-numeric:tabular-nums}
.num{text-align:right;font-variant-numeric:tabular-nums}
tr:hover td{background:var(--surface)}
.tick{font:11px system-ui;fill:var(--muted)}
.dlabel{font:12px system-ui;fill:var(--ink2)}
.yeargrid{display:grid;grid-template-columns:repeat(auto-fill,minmax(96px,1fr));gap:8px;margin:14px 0}
.yeargrid a{display:block;text-align:center;padding:9px 4px;background:var(--surface);border:1px solid var(--grid);border-radius:8px;text-decoration:none;color:var(--ink)}
.yeargrid a span{display:block;font-size:11px;color:var(--muted)}
.yeargrid a:hover{border-color:var(--accent)}
.yeargrid a.done{border-color:var(--green)}
.phase{display:flex;gap:12px;align-items:baseline;padding:9px 0;border-bottom:1px solid var(--grid);font-size:14px}
.st,.chip{font-size:10.5px;font-weight:800;letter-spacing:.06em;border-radius:99px;padding:2px 9px;border:1.5px solid;white-space:nowrap;display:inline-block}
.st.done,.stV{color:var(--green2);border-color:var(--green2);background:var(--okbg)}
.st.now,.stM{color:var(--warn);border-color:var(--warn);background:var(--warnbg)}
.st.next,.stA{color:var(--muted);border-color:var(--muted)}
.btn,button.go,.selbar .go,.inclpanel .go{display:inline-block;background:var(--accent);color:var(--surface);text-decoration:none;font-weight:700;font-size:13.5px;padding:8px 16px;border-radius:9px;border:0;cursor:pointer;font-family:inherit}
.btn.ghost{background:transparent;color:var(--accent);border:1.5px solid var(--accent)}
input[type=text],input[type=password],input[type=number],select,textarea{font-family:inherit;font-size:14px;padding:6px 9px;border-radius:8px;border:1px solid var(--grid2);background:var(--page);color:var(--ink)}
button{font-family:inherit;font-size:13px;padding:5px 11px;border-radius:8px;border:1px solid var(--grid2);background:var(--surface);color:var(--ink);cursor:pointer}
button:hover{border-color:var(--accent)}
input.pw{font-size:15px;padding:8px 10px}
code{font-family:ui-monospace,Menlo,Consolas,monospace;font-size:12.5px;background:var(--surface2);padding:0 4px;border-radius:4px}
pre{white-space:pre-wrap;font-family:Georgia,'Times New Roman',serif;font-size:14.5px;line-height:1.5;background:var(--surface);border:1px solid var(--border);border-radius:10px;padding:12px 14px;margin:0;max-height:640px;overflow-y:auto}
blockquote.proto{border-left:3px solid var(--accent);background:var(--surface);border-radius:0 10px 10px 0;margin:10px 0;padding:8px 14px;font-size:14.5px;line-height:1.55}
.method-toc a{margin-right:14px}
.footer{margin-top:44px;font-size:12.5px;color:var(--muted);border-top:1px solid var(--grid);padding-top:12px}
.fb{margin-top:34px;border-top:1px solid var(--grid);padding-top:12px;font-size:13.5px;color:var(--ink2)}
.fb input[type=text]{width:200px}.fb textarea{width:100%;height:60px}
.flash{background:var(--okbg);border:1px solid var(--green);border-radius:8px;padding:6px 10px;margin:0 0 8px;font-size:14px}
.readtext{max-width:760px;font-size:16px;line-height:1.7}
.readtext p{margin:0 0 1em}
.land{max-width:640px;margin:7vh auto 0;padding:0}
.land h1{font-size:26px}
.land p{font-size:15.5px;line-height:1.6}
.land .card{padding:22px 26px}
.d_ins{background:var(--okbg)}
.d_del{background:var(--warnbg);text-decoration:line-through}
.pgnav a{margin-right:10px}
.stages a{display:inline-block;margin:0 6px 6px 0;font-size:13px;padding:3px 9px;border:1px solid var(--grid2);border-radius:8px;text-decoration:none;color:var(--ink2)}
.stages a.on{background:var(--ink);color:var(--page);border-color:var(--ink)}
.viewer{display:flex;gap:18px;align-items:flex-start}
.scan{position:relative;flex:0 0 36%}
.scan img{width:100%;display:block;border:1px solid var(--grid2);border-radius:6px}
.scan svg{position:absolute;left:0;top:0;width:100%;height:100%}
.textpane{flex:1;min-width:0}
.panelgrid{flex:1;min-width:0;display:grid;grid-template-columns:repeat(auto-fit,minmax(330px,1fr));gap:12px;align-items:start}
.panel{border:1px solid var(--border);background:var(--surface);border-radius:10px;overflow:hidden}
.panel .ph{background:var(--surface2);border-bottom:1px solid var(--grid);padding:6px 10px;font-size:12.5px;line-height:1.5}
.panel .ph .nm{color:var(--accent);letter-spacing:.4px;font-weight:600}
.panel .ph .facts{color:var(--ink2)}
.panel pre{border:0;border-radius:0}
.mini{display:inline}
.mini button,.mb{font-size:11.5px;padding:1px 7px;border:1px solid var(--grid2);border-radius:6px;background:var(--surface);color:var(--ink);cursor:pointer;font-family:inherit}
.mini button:hover,.mb:hover{border-color:var(--accent);color:var(--accent)}
.mini select{font-size:11.5px;padding:1px 4px;border:1px solid var(--grid2);border-radius:6px;font-family:inherit;background:var(--surface);color:var(--ink)}
.annform input[type=text]{font-size:14px;padding:3px 6px}
.annform select,.annform button{font-size:13px;padding:3px 8px}
.annform textarea{width:100%;height:280px;font-size:13.5px}
.fragsnip{color:var(--ink2);font-size:12.5px}
.wb{display:flex;gap:16px;align-items:flex-start}
.wbleft{flex:0 0 42%;max-height:88vh;overflow-y:auto;padding-right:4px}
.wbright{flex:1;min-width:0;max-height:88vh;overflow-y:auto;padding-right:4px}
.scanwrap{position:relative;margin:0 0 14px}
.scanwrap img{width:100%;display:block;border:1px solid var(--grid2);border-radius:6px}
.scanwrap svg{position:absolute;left:0;top:0;width:100%;height:100%}
.scanwrap .pgcap{font-size:12px;color:var(--muted);margin:2px 0 0}
.card[draggable=true]{cursor:grab}
.card.dragging{opacity:.45}
.card.hl,.othercard.hl{outline:3px solid var(--accent)}
.card .ch{background:var(--surface2);border-bottom:1px solid var(--grid);border-radius:12px 12px 0 0;padding:4px 8px;font-size:12px;display:flex;gap:8px;align-items:center;flex-wrap:wrap}
.idchip{display:inline-block;background:var(--ink);color:var(--page);font-size:11.5px;padding:0 7px;letter-spacing:.6px;cursor:pointer;border-radius:5px}
.idchip.other{background:var(--muted)}
.cardtext{padding:8px 10px;font-size:13.5px;line-height:1.5;white-space:pre-wrap;max-height:170px;overflow-y:auto;font-family:Georgia,'Times New Roman',serif}
.cardtext.edited{background:var(--surface2)}
.othercard{opacity:.8;border-style:dashed;margin:0 0 10px}
.fbox rect{cursor:pointer}
.fbox rect.bx{fill:transparent;stroke:var(--accent2);stroke-width:4}
.fbox.gT rect.bx{stroke:var(--accent);stroke-width:5;fill:rgba(74,58,167,.12)}
.fbox.gA rect.bx{stroke:var(--green2);stroke-width:5;fill:rgba(23,143,100,.12)}
.fbox.gC rect.bx{stroke:var(--purple2);stroke-width:5;fill:rgba(138,92,199,.12)}
.fbox.gZ rect.bx{stroke:var(--warn);stroke-width:5;fill:rgba(235,104,52,.12)}
.fbox.gB rect.bx{stroke:var(--accent2);stroke-width:4;fill:rgba(42,120,214,.05)}
.fbox.gO rect.bx{stroke:var(--muted);stroke-width:3;stroke-dasharray:14,10}
.fbox.gF rect.bx{stroke:var(--grid2);stroke-width:2;stroke-dasharray:4,7}
.fbox.gU rect.bx{stroke:#eda100;stroke-width:3;stroke-dasharray:8,8}
.fbox rect.lab{fill:var(--accent2);stroke:none}
.fbox.gB rect.lab{fill:var(--accent2)}
.fbox.gT rect.lab{fill:var(--accent)}
.fbox.gA rect.lab{fill:var(--green2)}
.fbox.gC rect.lab{fill:var(--purple2)}
.fbox.gZ rect.lab{fill:var(--warn)}
.fbox.gO rect.lab{fill:var(--muted)}
.fbox.gF rect.lab{fill:var(--grid2)}
.fbox.gU rect.lab{fill:#eda100}
.fbox text.labt{fill:var(--page)}
.fbox.gF text.labt{fill:var(--ink)}
.editbox{width:100%;height:150px;font-size:13px;border:1px solid var(--accent);padding:6px}
.posdd{font-size:11.5px;border:1px solid var(--grid2);border-radius:6px;font-family:inherit;padding:0 2px;background:var(--surface);color:var(--ink)}
.todd{font-size:11.5px;padding:1px 4px}
.rolechip{display:inline-block;background:var(--green2);color:var(--surface);font-size:10.5px;padding:0 7px;letter-spacing:.4px;border-radius:99px}
.rolechip.t{background:var(--accent)}
.rolechip.z{background:var(--warn)}
.rolechip.c{background:var(--purple2)}
.subtitleline{font-size:16px;color:var(--ink2);margin:-6px 0 10px}
.secbar{font-size:11px;font-weight:800;letter-spacing:.08em;color:var(--surface);padding:5px 12px;margin:16px 0 10px;border-radius:8px}
.secbar:first-child{margin-top:0}
.secbar.secT{background:var(--accent)}
.secbar.secA{background:var(--green2)}
.secbar.secB{background:var(--accent2)}
.secbar.secZ{background:var(--warn)}
.card.rT{border-left:5px solid var(--accent)}
.card.rA{border-left:5px solid var(--green2)}
.card.rZ{border-left:5px solid var(--warn)}
.card.rC{border-left:5px solid var(--purple2)}
.card.rB{border-left:5px solid var(--accent2)}
.rgrp{display:inline-block;margin-left:8px;padding-left:6px;border-left:1px solid var(--grid)}
.mini.cur{display:inline-block;font-size:11px;padding:1px 7px;background:var(--ink);color:var(--page);margin-right:3px;border-radius:6px}
.sechint{font-size:12.5px;color:var(--ink2);border:1px dashed var(--grid2);border-radius:10px;background:var(--surface);padding:8px 10px;margin:0 0 10px}
.pgjump{font-size:13px;margin:0 0 10px;background:var(--surface);border:1px solid var(--border);border-radius:10px;padding:6px 10px}
.pgjump input{width:64px;font-size:13px;padding:1px 4px}
.pgjump button{font-size:12.5px}
.pgjump a{margin-right:7px}
.inclpanel{position:fixed;bottom:18px;right:22px;width:380px;background:var(--surface);border:2px solid var(--accent);border-radius:12px;box-shadow:var(--shadow);z-index:50}
.inclpanel .cardtext{max-height:130px}
.selbar{position:fixed;bottom:18px;left:50%;transform:translateX(-50%);background:var(--ink);color:var(--page);padding:9px 16px;border-radius:12px;box-shadow:var(--shadow);z-index:60;font-size:14px}
.selbar button{cursor:pointer}
.selbar.cardbar{bottom:auto;top:8px;max-width:min(96vw,1100px);text-align:center}
.selbar.cardbar .cbr{background:var(--page);color:var(--ink);border:0;border-radius:7px;padding:4px 8px;margin:2px 1px;font-family:inherit;font-size:13px}
.selbar.cardbar .cbr sup{font-size:9px;opacity:.7;margin-left:2px}
g.selbox rect{stroke:var(--warn) !important;stroke-width:9 !important;fill:rgba(235,104,52,.28) !important}
g.flash rect{stroke:var(--warn) !important;stroke-width:10 !important}
.boxlabel{font-size:11px;fill:var(--accent)}
"""


def _excerpt_of_text(v, display=False):
    """excerpt_of is a dict {title, author} from the machine or a plain title typed by hand."""
    if not v:
        return ""
    if isinstance(v, dict):
        t = v.get("title") or ""
        a = v.get("author") or ""
        if display and a:
            a = EX.display_author(a)
        return t + (f" by {a}" if a else "")
    return str(v)


def esc(s):
    return html.escape(str(s), quote=True)


NAV_EXPLORE = [("/overview", "Overview"), ("/authors", "Authors"), ("/magazines", "Magazines"), ("/issues", "Issues"),
               ("/stories", "Stories"), ("/pairs", "Pairs"), ("/reuse", "Reuse"), ("/collection", "Collection"),
               ("/corpus", "Corpus"), ("/datasheet", "Datasheet"), ("/method", "Method"), ("/people", "People")]
NAV_WORKROOM = [("/guide", "Guide"), ("/articles", "Workbench"), ("/verify/sample", "Verification"), ("/review/corpus", "Corpus review"), ("/review/inspect", "Inspection"), ("/review/model", "Model check"), ("/reuse/validate", "Paraphrase review"),
                ("/reuse/cases", "Cases"), ("/reuse/progress", "Progress"), ("/run", "Corpus run"), ("/log", "Build log"), ("/assembly", "Assembly"),
                ("/timing", "Timing"), ("/activity", "Activity"), ("/feedback", "Feedback")]


def nav_on(path, href):
    """The link that is 'on' for a path: the longest href the path begins with."""
    if href == "/reuse":
        return path == "/reuse" or path.startswith("/reuse/cluster")
    if href == "/reuse/corpus":
        return path == "/reuse" or path.startswith("/reuse/")  and not path.startswith(("/reuse/validate", "/reuse/cases", "/reuse/progress"))
    if href == "/articles":
        return path.startswith("/articles") or path.startswith("/article/") or path.startswith("/issue/")
    if href == "/stories":
        return path.startswith("/stories") or path.startswith("/story/") or path.startswith("/record")
    if href == "/review/corpus":                           # the two earlier reviews are views of it (v0.31.0)
        return path.startswith(("/review/corpus", "/review/nonmagazine", "/review/fiction"))
    if href == "/authors":
        return path.startswith("/author")
    if href == "/magazines":
        return path.startswith("/magazine")
    if href == "/pairs":
        return path.startswith("/pair")
    return path == href or path.startswith(href + "/") or path.startswith(href + "?")


def _corpus_reuse_exists():
    """The Reuse tab opens the corpus rehearsal when its files are on this server (29 October 2026), the pilot otherwise."""
    try:
        return os.path.isfile(os.path.join(DATA, "reuse", "corpus_dryrun", "tokens", "meta.json"))
    except Exception:
        return False


def page(title, body, member=True, path="/", admin=False, user_name="", flash=""):
    """The page frame: the sitemark (a tag pill, the site's name, the People link),
    two nav rows (Explore, Workroom) with the current page marked, the
    body, the feedback box, the footer. Design of 2026-09-05, after the
    centre's causal-inference site."""
    def row(label, links):
        return ("<nav class='top'><span class='navgrp'>" + label + "</span>"
                + "".join(f"<a href='{h}'{' class=on' if nav_on(path, h) else ''}>{esc(t)}</a>" for h, t in links)
                + "</nav>")
    work = list(NAV_WORKROOM) + ([("/users", "Users")] if admin else []) + [("/logout", "Log out")]
    explore = [("/reuse/corpus" if (h == "/reuse" and _corpus_reuse_exists()) else h, t) for h, t in NAV_EXPLORE]
    nav = (row("EXPLORE", explore) + row("WORKROOM", work)) if member else ""
    # 4 Nov 2026: before the passcode, a People pill beside the centre's pill in the sitemark
    pub = "" if member else "<a class='home' href='/people'>People</a> "
    fb = ("<div class='fb'><form method='POST' action='/feedback'>"
          f"<input type='hidden' name='path' value='{esc(path)}'>"
          + (f"<div class='flash'>{esc(flash)}</div>" if flash else "")
          + "<div class='muted'>Leave feedback on this page — it goes to the "
          "project log with a link back here; you stay on this page.</div>"
          f"<p>Name <input type='text' name='name' value='{esc(user_name)}'></p>"
          "<p><textarea name='comment' placeholder='What should change?'></textarea></p>"
          "<p><button>Send feedback</button></p></form></div>") if member else ""
    return f"""<!doctype html><html><head><meta charset='utf-8'>
<meta name='viewport' content='width=device-width,initial-scale=1'>
<title>{esc(title)} · Pulp Fiction Corpus</title><style>{CSS}</style></head>
<body>{CENTER_BAR}<div class='wrap'>
<div class='sitemark'><a class='tag' href='/'>PULP MAGAZINES · 1890–1955</a>
<span class='sub'><a href='/overview'>Pulp Fiction Corpus</a> · a text-reuse study on the Internet Archive's pulp collection</span>
{pub}</div>
{nav}
{body}{fb}
<div class='footer'>Pulp Fiction Corpus · Digital Humanities Engineering
Center, Kyungpook National University, with Columbia University ·
v{APP_VERSION} · texts shown verbatim with their OCR errors, anchored to the
scans · contact {PP.contact_html(CONTACT)}</div>
</div></body></html>"""


def access_page(title, inner):
    """The frame of the pages outside the member area (login, sign-up): the
    sitemark, one card, the footer."""
    return f"""<!doctype html><html><head><meta charset='utf-8'>
<meta name='viewport' content='width=device-width,initial-scale=1'>
<title>{esc(title)} · Pulp Fiction Corpus</title><style>{CSS}</style></head>
<body>{CENTER_BAR}<div class='wrap'>
<div class='sitemark'><a class='tag' href='/'>PULP MAGAZINES · 1890–1955</a>
<span class='sub'><a href='/'>Pulp Fiction Corpus</a> · a text-reuse study on the Internet Archive's pulp collection</span>
<a class='home' href='/people'>People</a></div>
<div class='land'><div class='card pad'>{inner}</div></div>
<div class='footer'>Pulp Fiction Corpus · Digital Humanities Engineering Center, Kyungpook National University,
with Columbia University · v{APP_VERSION} · contact {PP.contact_html(CONTACT)}</div>
</div></body></html>"""


def stats_html(items):
    """The big-number row: items = [(value, label), ...]; a zero value is greyed."""
    out = []
    for v, label in items:
        txt = f"{v:,}" if isinstance(v, int) else str(v)
        zero = " zero" if (isinstance(v, (int, float)) and not v) else ""
        out.append(f"<div class='stat{zero}'>{esc(txt)}<span>{esc(label)}</span></div>")
    return "<div class='stats'>" + "".join(out) + "</div>"


def howto(text):
    """The reading note of a page, folded by default (design of 2026-09-05)."""
    return f"<details class='howto'><summary>HOW TO READ THIS PAGE</summary><div>{text}</div></details>"


def diff_html(old, new):
    """Word-level diff of new against old, no bold tags."""
    a, b = old.split(), new.split()
    out = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b).get_opcodes():
        if tag == "equal":
            out.append(esc(" ".join(b[j1:j2])))
        elif tag == "insert":
            out.append(f"<span class='d_ins'>{esc(' '.join(b[j1:j2]))}</span>")
        elif tag == "delete":
            out.append(f"<span class='d_del'>{esc(' '.join(a[i1:i2]))}</span>")
        else:
            out.append(f"<span class='d_del'>{esc(' '.join(a[i1:i2]))}</span> "
                       f"<span class='d_ins'>{esc(' '.join(b[j1:j2]))}</span>")
    return " ".join(out)


def md_to_html(md):
    """Small markdown renderer for the method texts: headers, lists (with
    wrapped continuation lines), code blocks, block quotes, and paragraphs
    that may be hard-wrapped over several source lines."""
    out, in_code = [], False
    para, quote, items = [], [], []

    def inline(text):
        return re.sub(r"`([^`]+)`", r"<code>\1</code>", esc(text))

    def flush():
        if para:
            out.append(f"<p>{inline(' '.join(para))}</p>")
            para.clear()
        if quote:
            out.append(f"<blockquote class='proto'>{inline(' '.join(quote))}</blockquote>")
            quote.clear()
        if items:
            out.append("<ul>" + "".join(f"<li>{inline(i)}</li>" for i in items) + "</ul>")
            items.clear()
    for line in md.splitlines():
        if line.strip().startswith("```"):
            flush()
            out.append("</pre>" if in_code else "<pre>")
            in_code = not in_code
            continue
        if in_code:
            out.append(esc(line))
            continue
        if not line.strip():
            flush()
            continue
        if line.startswith("> "):
            if para or items:
                flush()
            quote.append(line[2:].strip())
            continue
        if re.match(r"\s*[-*] ", line):
            if para or quote:
                flush()
            items.append(line.strip()[2:])
            continue
        if items and line.startswith("  "):
            items[-1] += " " + line.strip()
            continue
        m = re.match(r"(#{1,3}) (.*)", line)
        if m:
            flush()
            lvl = min(len(m.group(1)), 3)
            out.append(f"<h{lvl}>{esc(m.group(2))}</h{lvl}>")
            continue
        if quote or items:
            flush()
        para.append(line.strip())
    flush()
    if in_code:
        out.append("</pre>")
    return "\n".join(out)


# ---------------- reuse pages (webapp/reuse_pages.py) ----------------
import sys as _sys
_sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import reuse_pages as RP  # noqa: E402
import explore_pages as EX  # noqa: E402
import review_pages as RV  # noqa: E402
import collection_pages as CP  # noqa: E402
import corpus_run_pages as CR  # noqa: E402      the corpus run, live (v0.17.0)
import model_review_pages as MR  # noqa: E402     the model check review (v0.19.0)
import verify_pages as VP  # noqa: E402           the verification sample (v0.22.0); the contents check, level 1 (v0.24.0)
import nonmagazine_review_pages as NM  # noqa: E402   the review of the non-magazine candidates (v0.25.0)
import fiction_review_pages as FR      # noqa: E402   which titles are not fiction magazines (v0.30.0, 30 November 2026)
import corpus_review_pages as CRV      # noqa: E402   the corpus review: kind and assembly in one page (v0.31.0, 30 November 2026)
import corpus_reuse_pages as CRP  # noqa: E402    text reuse over the whole corpus, the dry run (v0.23.0)
import people_pages as PP  # noqa: E402           the people page (v0.29.0)
import inspect_pages as IP      # noqa: E402         the inspection queue: reading the corpus item by item (v0.33.0, 27 December 2026)
RP.bind(globals())
EX.bind(globals())
RV.bind(globals())
CP.bind(globals())
CR.bind(globals())
MR.bind(globals())
def kind_decision(iid):
    """The latest kind or reason clicked for an item on /review/nonmagazine or the contents-check page (v0.27.0)."""
    d = NM.decisions().get(iid)
    return NM.DECISIONS.get(d["decision"], d["decision"]) if d else None


VP.bind(globals())
NM.bind(globals())
FR.bind(globals())
CRV.bind(globals())
CRP.bind(globals())
PP.bind(globals())
IP.bind(globals())


# ---------------- request handler ----------------

class H(BaseHTTPRequestHandler):
    server_version = "pulpsite"

    # --- plumbing ---
    def _send(self, code, body, ctype="text/html; charset=utf-8", cookie=None,
              cache=None):
        data = body if isinstance(body, bytes) else body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", cache or "no-store")
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()
        self.wfile.write(data)

    def _redirect(self, to, cookie=None):
        self.send_response(303)
        self.send_header("Location", to)
        self.send_header("Cache-Control", "no-store")
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()

    def _user(self):
        """Username for a named account, 'guest' for passcode access,
        None when not logged in. Site fully open (guest) with no password
        file and no users file."""
        c = self.headers.get("Cookie", "")
        m = re.search(r"pfauth=([^;]+)", c)
        if m:
            u = token_user(urllib.parse.unquote(m.group(1)))
            if u:
                return u
        if users() is None and site_password() is None:
            return "guest"
        return None

    def _member(self):
        self.user = self._user()
        return self.user is not None

    def _page(self, title, body, path="/"):
        u = getattr(self, "user", None)
        return page(title, body, member=True, path=path, admin=is_admin(u),
                    user_name=(display_name(u) if u and u != "guest" else ""),
                    flash=getattr(self, "flash", ""))

    def log_message(self, fmt, *args):
        pass  # quiet; serve script logs restarts

    def api(self, path, qs):
        """Read-only data access for automated debugging.

        Lets a trusted tool (Claude, during development sessions) read
        the pipeline's data tree and any issue's assembled state through
        the public site, without terminal pastes. Gated by a long random
        token kept OUTSIDE git (~/shared/khj/.pulp_api_token; env
        PULP_API_TOKEN_FILE). No token file on disk = the whole API is
        off. Strictly read-only, data/ tree only.

            /api/<token>/ls?path=annotations      list a data folder
            /api/<token>/get?path=annotations/x   read one file
            /api/<token>/doc/<issue-id>           assembled state as JSON
            /api/<token>/health                   the disks under the data
                                                  (free space, where the
                                                  project really lives),
                                                  the newest annotation,
                                                  the site version (v0.16.1,
                                                  after the full disk of
                                                  2026-09-06)
        """
        try:
            want = open(API_TOKEN_FILE).read().strip()
        except Exception:
            want = ""
        if not want:
            return self._send(404, "api disabled", "text/plain")
        parts = path.split("/", 3)          # '', 'api', token, rest
        if len(parts) < 4 or not hmac.compare_digest(parts[2], want):
            return self._send(403, "bad token", "text/plain")
        rest = parts[3]

        def safe(sub):
            p = os.path.normpath(os.path.join(DATA, sub.strip("/")))
            ok = p == DATA or p.startswith(DATA + os.sep)
            return p if ok else None

        if rest == "health":
            # the disks, so that a full disk is seen from here and not from a failed paste
            import shutil
            def disk(pth):
                try:
                    u = shutil.disk_usage(pth)
                    return {"path": pth, "real": os.path.realpath(pth), "total_gb": round(u.total / 1e9, 1),
                            "free_gb": round(u.free / 1e9, 2), "used_pct": round(100 * u.used / u.total, 1)}
                except Exception as exc:
                    return {"path": pth, "error": str(exc)}
            newest = ""
            try:
                for n in os.listdir(ANNDIR):
                    pth = os.path.join(ANNDIR, n)
                    if n.endswith(".jsonl") and os.path.getsize(pth):
                        with open(pth, "rb") as f:
                            f.seek(max(0, os.path.getsize(pth) - 4000))
                            last = [l for l in f.read().decode("utf-8", "ignore").splitlines() if l.strip()][-1]
                        ts = json.loads(last).get("ts", "")
                        newest = max(newest, ts)
            except Exception:
                pass
            out = {"version": APP_VERSION, "time": time.strftime("%Y-%m-%dT%H:%M:%S"),
                   "data": disk(DATA), "pages": disk(os.path.join(DATA, "pages")),
                   "root": disk("/"), "tmp": disk(os.environ.get("TMPDIR") or "/tmp"),
                   "newest_annotation": newest,
                   "annotation_logs": {n: os.path.getsize(os.path.join(ANNDIR, n))
                                       for n in sorted(os.listdir(ANNDIR)) if n.endswith(".jsonl")} if os.path.isdir(ANNDIR) else {}}
            return self._send(200, json.dumps(out, ensure_ascii=False, indent=1), "application/json")
        if rest == "ls":
            d = safe(qs.get("path", [""])[0])
            if not d or not os.path.isdir(d):
                return self._send(404, "no such folder", "text/plain")
            out = [{"name": n, "dir": os.path.isdir(os.path.join(d, n)),
                    "bytes": (os.path.getsize(os.path.join(d, n))
                              if os.path.isfile(os.path.join(d, n))
                              else None)}
                   for n in sorted(os.listdir(d))]
            return self._send(200, json.dumps(out, ensure_ascii=False),
                              "application/json")
        if rest == "get":
            p = safe(qs.get("path", [""])[0])
            if not p or not os.path.isfile(p):
                return self._send(404, "no such file", "text/plain")
            if os.path.getsize(p) > 64_000_000:
                return self._send(413, "file too large for the api",
                                  "text/plain")
            ctype = ("image/png" if p.endswith(".png") else
                     "image/jpeg" if p.endswith(".jpg") else
                     "application/json" if p.endswith(".json") else
                     "application/gzip" if p.endswith(".gz") else
                     "text/plain; charset=utf-8")
            return self._send(200, open(p, "rb").read(), ctype)
        m = re.fullmatch(r"doc/([\w\-]+)", rest)
        if m:
            iid = m.group(1)
            doc = effective_doc(iid)
            if not doc:
                return self._send(404, "no such issue", "text/plain")
            pp, _ids = issue_frag_map(iid, doc)
            out = {
                "issue": iid,
                "articles": [{
                    "article_id": a["article_id"], "type": a.get("type"),
                    "title": a.get("title"), "author": a.get("author"),
                    "pages": a.get("pages"), "status": a.get("status"),
                    "modified_by": a.get("modified_by"),
                    "fragments": [fragkey(fr) for fr in a["fragments"]],
                } for a in doc["articles"]],
                "unsorted": [fragkey(fr) for fr in doc.get("unsorted", [])],
                "machine_furniture": [fragkey(fr) for fr in
                                      doc.get("machine_furniture", [])],
                "frag_roles": doc.get("frag_roles", {}),
                "boxes": {str(p): [{"key": e["key"], "id": e["id"],
                                    "kind": e["kind"],
                                    "owner": e.get("owner")}
                                   for e in lst]
                          for p, lst in sorted(pp.items())},
            }
            return self._send(200, json.dumps(out, ensure_ascii=False),
                              "application/json")
        m = re.fullmatch(r"(index|authors|magazines|stories|pairs)", rest)
        if m:
            text = EX.raw_json(m.group(1), None, qs)
            return self._send(200, text, "application/json")
        m = re.fullmatch(r"(story|author|issue|magazine)/([\w\-]+)", rest)
        if m:
            text = EX.raw_json(m.group(1), m.group(2))
            if text is None:
                return self._send(404, "no such record", "text/plain")
            return self._send(200, text, "application/json")
        m = re.fullmatch(r"pair/([\w\-]+)/([\w\-]+)", rest)
        if m:
            text = EX.raw_json("pair", (m.group(1), m.group(2)))
            return self._send(200, text, "application/json")
        m = re.fullmatch(r"locate/([\w\-]+)", rest)
        if m:
            # where a passage sits in the article as it stands now: the
            # region key the workbench highlights, the page, and context
            sid = m.group(1)
            im = re.match(r"(.+)_(?:a|u)\d+$", sid)
            passage = qs.get("text", [""])[0]
            loc = RP.locate_in_article(im.group(1), sid, passage) if im and passage else None
            return self._send(200, json.dumps({"story_id": sid, "passage": passage, "located": loc},
                                              ensure_ascii=False), "application/json")
        return self._send(404, "unknown api call", "text/plain")

    def _raw(self, kind, arg, as_json, qs=None):
        if as_json:
            text = EX.raw_json(kind, arg, qs)
            if text is None:
                return self._send(404, "no such record", "text/plain")
            return self._send(200, text, "application/json")
        return self._send(200, EX.raw_page(kind, arg, render=self._page, qs=qs))

    def _thumb(self, iid, nn):
        """Small JPEG preview of one page scan, for the workbench page strip.

        Built from the full PNG on first request and cached under
        data/thumbs/, so later requests are just a file read. If Pillow is
        missing or the conversion fails, the full PNG is served instead
        (correct, only heavier)."""
        src = os.path.join(DATA, "pages", iid, f"page_{nn}.png")
        if not os.path.exists(src):
            src = os.path.join(DATA, "pages", iid, f"page_{nn}.jpg")       # corpus issues (s01c)
        if not os.path.exists(src):
            return self._send(404, "no image", "text/plain")
        cache = "private, max-age=86400"
        tp = os.path.join(DATA, "thumbs", iid, f"page_{nn}.jpg")
        if not os.path.exists(tp):
            try:
                with THUMB_LOCK:
                    if not os.path.exists(tp):
                        from PIL import Image
                        os.makedirs(os.path.dirname(tp), exist_ok=True)
                        im = Image.open(src)
                        if im.mode != "RGB":
                            im = im.convert("RGB")
                        if im.height > THUMB_PX:
                            w = max(1, round(im.width * THUMB_PX / im.height))
                            im = im.resize((w, THUMB_PX))
                        im.save(tp + ".part", "JPEG", quality=78)
                        os.replace(tp + ".part", tp)
            except Exception:
                return self._send(200, open(src, "rb").read(), "image/png",
                                  cache=cache)
        return self._send(200, open(tp, "rb").read(), "image/jpeg",
                          cache=cache)

    # --- routes ---
    def do_GET(self):
        path = urllib.parse.urlparse(self.path).path
        qs = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        self.flash = {"sent": "Thank you — your feedback is saved (see the feedback page to edit it).",
                      "saved": "Saved."}.get(qs.get("fb", [""])[0], "")
        if path == "/healthz":
            return self._send(200, "ok", "text/plain")
        if path.startswith("/api/"):
            return self.api(path, qs)
        if path == "/":
            return self._send(200, self.landing())
        if path == "/login":
            return self._send(200, self.login_page(""))
        if path == "/signup":
            return self._send(200, self.signup_page("", {}))
        if path == "/logout":
            return self._redirect("/", cookie="pfauth=; Max-Age=0; Path=/")
        if path == "/people":     # public: the co-principal investigators (v0.29.0)
            if self._member():
                return self._send(200, self._page("People", PP.people_html(), path="/people"))
            return self._send(200, page("People", PP.people_html(), member=False, path="/people"))
        if not self._member():
            return self._redirect("/login")
        if path == "/users":
            if not is_admin(self.user):
                return self._send(403, self._page(
                    "Admins only", "<h1>Admins only</h1><p class='muted'>"
                    "The user-management page is for administrator "
                    "accounts.</p>"))
            return self._send(200, self.users_page(""))
        if path == "/activity":
            return self._send(200, self.activity_page())
        if path == "/issues":
            return self._send(200, EX.issues_page(qs, render=self._page))
        if path == "/workroom/issues":
            return self._send(200, self.issues_page())
        if path == "/articles":
            return self._send(200, self.articles_page(qs))
        m = re.fullmatch(r"/article/([\w\-]+)", path)
        if m:
            return self._send(200, self.article_page(m.group(1)))
        m = re.fullmatch(r"/issue/([\w\-]+)", path)
        if m:
            return self._send(200, self.issue_page(m.group(1)))
        m = re.fullmatch(r"/issue/([\w\-]+)/p/(\d+)", path)
        if m:
            return self._send(200, self.viewer(m.group(1), int(m.group(2)), qs))
        m = re.fullmatch(r"/img/([\w\-]+)/page_(\d{4})\.png", path)
        if m:
            p = os.path.join(DATA, "pages", m.group(1), f"page_{m.group(2)}.png")
            if os.path.exists(p):
                return self._send(200, open(p, "rb").read(), "image/png",
                                  cache="private, max-age=86400")
            p = os.path.join(DATA, "pages", m.group(1), f"page_{m.group(2)}.jpg")   # corpus issues (s01c) at the same URL
            if os.path.exists(p):
                return self._send(200, open(p, "rb").read(), "image/jpeg",
                                  cache="private, max-age=86400")
            return self._send(404, "no image", "text/plain")
        m = re.fullmatch(r"/thumb/([\w\-]+)/page_(\d{4})\.jpg", path)
        if m:
            return self._thumb(m.group(1), m.group(2))
        m = re.fullmatch(r"/dl/([\w\-]+)/([\w\-]+)", path)
        if m:
            iid, stage = m.groups()
            n = len(pages_of(iid)) or 500
            text = "\n\n".join(page_text(iid, stage, i) for i in range(1, n + 1)).strip()
            return self._send(200, text, "text/plain; charset=utf-8")
        if path == "/overview":
            return self._send(200, EX.overview(qs, render=self._page))
        if path == "/collection":
            return self._send(200, CP.collection_page(qs, render=self._page))
        if path == "/corpus":
            return self._send(200, CP.corpus_page(qs, render=self._page))
        if path == "/datasheet":
            return self._send(200, CP.datasheet_page(qs, render=self._page))
        if path == "/authors":
            return self._send(200, EX.authors_page(qs, render=self._page))
        if path == "/magazines":
            return self._send(200, EX.magazines_page(qs, render=self._page))
        if path == "/stories":
            return self._send(200, EX.stories_page(qs, render=self._page))
        if path == "/pairs":
            return self._send(200, EX.pairs_page(qs, render=self._page))
        m = re.fullmatch(r"/author/([\w\-]+)", path)
        if m:
            return self._send(200, EX.author_page(m.group(1), render=self._page, qs=qs))
        m = re.fullmatch(r"/magazine/([\w\-]+)", path)
        if m:
            return self._send(200, EX.magazine_page(m.group(1), render=self._page, qs=qs))
        m = re.fullmatch(r"/story/([\w\-]+)", path)
        if m:
            return self._send(200, EX.story_page(m.group(1), render=self._page))
        m = re.fullmatch(r"/pair/([\w\-]+)/([\w\-]+)", path)
        if m:
            return self._send(200, EX.pair_page(m.group(1), m.group(2), render=self._page, user=self.user))
        m = re.fullmatch(r"/raw/(story|author|issue|magazine)/([\w\-]+?)(\.json)?", path)
        if m:
            return self._raw(m.group(1), m.group(2), bool(m.group(3)))
        m = re.fullmatch(r"/raw/pair/([\w\-]+)/([\w\-]+?)(\.json)?", path)
        if m:
            return self._raw("pair", (m.group(1), m.group(2)), bool(m.group(3)))
        m = re.fullmatch(r"/raw/(index|authors|magazines|stories|pairs)(\.json)?", path)
        if m:
            return self._raw(m.group(1), None, bool(m.group(2)), qs)
        if path == "/raw/file":
            p = EX.raw_file_path(qs.get("path", [""])[0])
            if not p:
                return self._send(404, page("Not found", "<h1>No such data file</h1>"))
            ctype = ("application/json" if p.endswith(".json") else "application/gzip" if p.endswith(".gz")
                     else "image/png" if p.endswith(".png") else "text/plain; charset=utf-8")
            return self._send(200, open(p, "rb").read(), ctype)
        if path == "/reuse":
            return self._send(200, RP.overview(render=self._page))
        if path == "/reuse/clusters":
            return self._send(200, RP.clusters_page(qs, render=self._page))
        if path == "/reuse/corpus":
            return self._send(200, CRP.overview(render=self._page))
        if path == "/reuse/corpus/clusters":
            return self._send(200, CRP.clusters_page(qs, render=self._page))
        if path == "/reuse/corpus/pairs":
            return self._send(200, CRP.pairs_page(qs, render=self._page))
        if path == "/reuse/corpus/duplicates":
            return self._send(200, CRP.duplicates_page(qs, render=self._page))
        m = re.fullmatch(r"/reuse/corpus/cluster/(exact|para)/(\d+)/(\d+)", path)
        if m:
            return self._send(200, CRP.cluster_page(m.group(1), int(m.group(2)), int(m.group(3)), render=self._page, user=self.user))
        if path == "/assembly":
            return self._send(200, RP.assembly_page(qs, render=self._page))
        if path == "/reuse/progress":
            return self._send(200, RP.progress_page(render=self._page))
        if path == "/run":
            return self._send(200, CR.run_page(qs, render=self._page))
        if path == "/log":
            return self._send(200, CR.log_page(qs, render=self._page))
        if path == "/reuse/validate":
            return self._send(200, RV.validate_page(qs, self.user, render=self._page))
        if path == "/review/model":
            return self._send(200, MR.review_page(qs, self.user, render=self._page))
        if path == "/verify/sample":
            return self._send(200, VP.sample_page(qs, self.user, render=self._page))
        m = re.fullmatch(r"/verify/contents/([\w\-]+)", path)
        if m:
            try:
                return self._send(200, VP.contents_page(m.group(1), qs, self.user, render=self._page))
            except Exception as e:                   # one issue's odd analysis must not take the site down (21 Oct 2026)
                return self._send(500, self._page("Contents check", "<h1>The contents check could not be shown</h1><p class='muted'>"
                                                  + esc(f"{type(e).__name__}: {e}") + " — leave feedback with this issue's name.</p>"))
        if path == "/review/nonmagazine":
            return self._send(200, NM.review_page(qs, self.user, render=self._page))
        if path == "/review/fiction":                        # since v0.31.0 the corpus review holds it
            t = (qs.get("title") or [""])[0]
            return self._redirect("/review/corpus" + ("?" + urllib.parse.urlencode({"title": t}) if t else ""))
        if path == "/review/corpus":
            return self._send(200, CRV.review_page(qs, self.user, render=self._page))
        if path == "/review/inspect":                        # the inspection queue (v0.33.0): a reading changes nothing in the corpus
            return self._send(200, IP.queue_page(qs, self.user, render=self._page))
        if path == "/review/inspect/summary":
            return self._send(200, IP.summary_page(qs, self.user, render=self._page))
        if path == "/review/inspect/resume":                 # the issue, record and scan where the reader last was
            return self._redirect(IP.resume_url(self.user))
        if path == "/review/inspect/next":                   # the first item the reader has not marked as read
            return self._redirect(IP.next_unread_url(self.user))
        if path == "/review/inspect/export.json":
            body = IP.export_json(self.user)
            return self._send(200, body, "application/json; charset=utf-8") if body else self._send(403, "leads only", "text/plain")
        m = re.fullmatch(r"/review/inspect/page/([\w\-]+)/(\d+)\.json", path)
        if m:
            d = IP.page_json(m.group(1), int(m.group(2)), qs)
            return self._send(200, json.dumps(d, ensure_ascii=False), "application/json; charset=utf-8") if d else self._send(404, "{}", "application/json")
        m = re.fullmatch(r"/review/inspect/(\d+)", path)
        if m:
            try:
                return self._send(200, IP.item_page(int(m.group(1)), qs, self.user, render=self._page))
            except Exception as e:                   # one item's odd data must not take the site down
                return self._send(500, self._page("Inspection", "<h1>The item could not be shown</h1><p class='muted'>"
                                                  + esc(f"{type(e).__name__}: {e}") + " — leave feedback with the item's number.</p>"))
        if path == "/reuse/cases":
            return self._send(200, RV.cases_page(qs, self.user, render=self._page))
        m = re.fullmatch(r"/reuse/cluster/(\w+)/(exact|para)/(\d+)/(\d+)", path)
        if m:
            return self._send(200, RP.cluster_page(m.group(1), m.group(2), int(m.group(3)),
                                                   int(m.group(4)), render=self._page, user=self.user))
        if path == "/guide":
            return self._send(200, self.guide_page())
        if path == "/method":
            return self._send(200, self.method_page())
        if path == "/timing":
            return self._send(200, self.timing_page())
        if path == "/feedback":
            return self._send(200, self.feedback_page())
        return self._send(404, page("Not found", "<h1>Not found</h1>"), )

    def do_POST(self):
        path = urllib.parse.urlparse(self.path).path
        if path == "/review/inspect/api":                    # the inspection pages save here (v0.33.0): drafts, completed readings, the reader's position
            try:
                ln = int(self.headers.get("Content-Length", 0))
            except ValueError:
                ln = 0
            if ln > IP.MAX_BODY:                             # refused whole and said so; the body is read off the line and thrown away, never cut and kept
                left = min(ln, 64_000_000)
                while left > 0:
                    chunk = self.rfile.read(min(65536, left))
                    if not chunk:
                        break
                    left -= len(chunk)
                self.close_connection = True
                code, answer = 413, {"ok": False, "too_long": True, "size": ln, "limit": IP.MAX_BODY,
                                     "error": f"This reading is {ln:,} bytes long; the server takes up to {IP.MAX_BODY:,} in one saving. Nothing was saved and nothing was cut."}
            else:
                code, answer = IP.handle_api(self._user(), self.rfile.read(ln) if ln > 0 else b"")
            return self._send(code, json.dumps(answer, ensure_ascii=False), "application/json; charset=utf-8")
        ln = int(self.headers.get("Content-Length", 0))
        form = urllib.parse.parse_qs(self.rfile.read(ln).decode("utf-8"))
        get = lambda k, default="": (form.get(k, [default])[0].strip() if k in form else default)
        if path == "/login":
            uname, pword = get("username"), get("password")
            if uname and check_user(uname, pword):
                tok = make_token(uname)
                log_login(uname)
                return self._redirect("/overview",
                    cookie=f"pfauth={urllib.parse.quote(tok)}; "
                           f"Max-Age={COOKIE_DAYS*86400}; Path=/; HttpOnly")
            pw = site_password()
            if (not uname and pw is not None
                    and hmac.compare_digest(get("passcode"), pw)):
                tok = make_token("guest")
                log_login("guest")
                return self._redirect("/overview",
                    cookie=f"pfauth={urllib.parse.quote(tok)}; "
                           f"Max-Age={COOKIE_DAYS*86400}; Path=/; HttpOnly")
            if uname and is_pending(uname):
                return self._send(200, self.login_page(
                    "That account is still waiting for approval."))
            time.sleep(1.0)
            return self._send(200, self.login_page(
                "That login is not right."))
        if path == "/signup":
            return self.do_signup(get)
        if not self._member():
            return self._redirect("/login")
        if path == "/users":
            if not is_admin(self.user):
                return self._send(403, "admins only", "text/plain")
            return self.do_users_action(get)
        if path == "/feedback":
            back = get("path")[:300] or "/"
            if not get("comment"):
                return self._redirect(back)
            ts = time.strftime("%Y-%m-%dT%H:%M:%S")
            os.makedirs(DATA, exist_ok=True)
            with FEEDBACK_LOCK, open(FEEDBACK, "a", encoding="utf-8") as f:
                f.write(json.dumps({
                    "id": feedback_id(ts, self.user),
                    "ts": ts, "path": back,
                    "name": get("name")[:80] or display_name(self.user),
                    "user": self.user, "done": False, "history": [],
                    "comment": get("comment")[:4000]}, ensure_ascii=False) + "\n")
            sep = "&" if "?" in back else "?"
            return self._redirect(f"{back}{sep}fb=sent")
        if path == "/feedback/edit":
            fid, text = get("id"), get("comment")[:4000]
            ok = feedback_update(fid, self.user, is_admin(self.user), comment=text)
            return self._redirect("/feedback?fb=saved" if ok else "/feedback")
        if path == "/feedback/done":
            if is_admin(self.user):
                feedback_update(get("id"), self.user, True, done=(get("done") == "1"))
            return self._redirect("/feedback?fb=saved")
        if path == "/review/model":
            if self.user == "guest":
                return self._send(403, self._page("No", howto(
                    "Judging needs a named account, so the log shows who did it.")
                    + "<h1>Guests cannot judge</h1>"))
            MR.append_judgment(self.user, get)
            return self._redirect("/review/model")
        if path == "/review/corpus":                         # the corpus review: a kind, an assembly mark, a reading (30 Nov 2026)
            if self.user == "guest":
                return self._send(403, self._page("No", howto("Deciding needs a named account, so the log shows who did it.") + "<h1>Guests cannot decide</h1>"))
            back = CRV.handle_post(self.user, get)
            return self._redirect(back if back.startswith("/review/corpus") else "/review/corpus")
        if path == "/review/fiction":                        # which titles are not fiction magazines (30 Nov 2026)
            if self.user == "guest":
                return self._send(403, self._page("No", howto("Deciding needs a named account, so the log shows who did it.") + "<h1>Guests cannot decide</h1>"))
            back = FR.handle_post(self.user, get)
            return self._redirect(back if back.startswith("/review/fiction") else "/review/fiction")
        if path == "/review/nonmagazine":                    # a decision on a non-magazine candidate (19 Oct 2026)
            if self.user == "guest":
                return self._send(403, self._page("No", howto("Deciding needs a named account, so the log shows who did it.") + "<h1>Guests cannot decide</h1>"))
            back = NM.handle_post(self.user, get)
            return self._redirect(back if back.startswith("/review/nonmagazine") else "/review/nonmagazine")
        if path == "/verify/contents":                       # the contents check of one sampled issue (level 1; 19 Oct 2026)
            if self.user == "guest":
                return self._send(403, self._page("No", howto(
                    "Checking needs a named account, so the log shows who did it.")
                    + "<h1>Guests cannot check</h1>"))
            if get("kind_decision"):                         # v0.27.0: "this item is not a magazine issue", from the check page
                NM.append_decision(self.user, get("issue"), get("kind_decision"), get("kind_note") or "from the contents check")
                return self._redirect("/verify/contents/" + urllib.parse.quote(get("issue")))
            rec = VP.append_check(self.user, get)
            return self._redirect("/verify/sample?checked=" + urllib.parse.quote(rec["issue"]) if rec else "/verify/sample")
        if path in ("/reuse/validate", "/reuse/case"):
            if self.user == "guest":
                return self._send(403, self._page("No", howto(
                    "Judging and marking need a named account, so the log shows who did it.")
                    + "<h1>Guests cannot judge</h1>"))
            if path == "/reuse/validate":
                RV.append_judgment(self.user, get("set_id"), get("item"), get("judgment"), get("note"), get("set") or "pilot")
                return self._redirect(f"/reuse/validate?after={urllib.parse.quote(get('item'))}" + (f"&set={urllib.parse.quote(get('set'))}" if get("set") and get("set") != "pilot" else ""))
            return self._redirect(RV.do_case(get, self.user))
        if path == "/annotate":
            if self.user == "guest":
                return self._send(403, self._page("No", howto(
                    "Annotation needs a named account, so the record shows "
                    "who verified or changed each article. Ask Heejin for "
                    "an account, then log in with it.") +
                    "<h1>Guests cannot annotate</h1>"))
            return self.do_annotate(get)
        return self._send(404, "no", "text/plain")

    def do_signup(self, get):
        uname = get("username").lower()
        name = get("name")
        note = get("note")[:300]
        pw, pw2 = get("password"), get("password2")
        vals = {"username": uname, "name": name, "note": note}
        if not re.fullmatch(r"[a-z0-9_]{2,24}", uname) or uname in (
                "guest", "admin", "root"):
            return self._send(200, self.signup_page(
                "Username: 2-24 characters, letters/digits/underscore "
                "only.", vals))
        if not name:
            return self._send(200, self.signup_page(
                "Please give your name.", vals))
        if len(pw) < 6:
            return self._send(200, self.signup_page(
                "Password: at least 6 characters.", vals))
        if pw != pw2:
            return self._send(200, self.signup_page(
                "The two passwords differ.", vals))
        with USERS_LOCK:
            u = users() or {}
            if uname in u:
                return self._send(200, self.signup_page(
                    "That username is taken.", vals))
            if sum(1 for r in u.values()
                   if account_status(r) == "pending") >= 100:
                return self._send(200, self.signup_page(
                    "Too many open requests right now — write to "
                    + CONTACT + " instead.", vals))
            salt = pysecrets.token_hex(8)
            u[uname] = {"name": name[:80], "salt": salt,
                        "pw": hashlib.sha256((salt + pw).encode()).hexdigest(),
                        "status": "pending", "note": note,
                        "created_at": time.strftime("%Y-%m-%dT%H:%M:%S")}
            save_users(u)
        return self._send(200, self.signup_page(
            "Request received. The administrator will approve your "
            "account; you can log in once that has happened.", {}, ok=True))

    def do_users_action(self, get):
        uname = get("username")
        act = get("act")
        with USERS_LOCK:
            u = users() or {}
            rec = u.get(uname)
            if not rec:
                return self._redirect("/users")
            if act == "approve" and account_status(rec) == "pending":
                rec["status"] = "active"
                rec["approved_by"] = self.user
                rec["approved_at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
            elif act == "remove" and uname != self.user:
                del u[uname]
            elif act == "make_admin" and account_status(rec) == "active":
                rec["role"] = "admin"
            save_users(u)
        return self._redirect("/users")

    def signup_page(self, msg, vals, ok=False):
        m = (f"<p class='{'muted' if ok else ''}' "
             f"style='{'color:var(--green2)' if ok else 'color:var(--accent)'}'>"
             f"{esc(msg)}</p>" if msg else "")
        form = "" if ok else f"""
<form method='POST' action='/signup'>
<p><input class='pw' type='text' name='username' placeholder='username'
value='{esc(vals.get('username', ''))}'></p>
<p><input class='pw' type='text' name='name' placeholder='your name'
value='{esc(vals.get('name', ''))}' size='30'></p>
<p><input class='pw' type='text' name='note' size='30'
placeholder='who you are / affiliation (shown to the admin)'
value='{esc(vals.get('note', ''))}'></p>
<p><input class='pw' type='password' name='password'
placeholder='password (min 6)'>
<input class='pw' type='password' name='password2'
placeholder='password again'></p>
<p><button class='go'>Request account</button></p></form>"""
        inner = f"""<h1 style='margin-top:0'>Request an annotator account</h1>
<p>Accounts let you correct and verify articles; every action is recorded
under your name. New accounts start as requests and work after the
administrator approves them.</p>
{m}{form}
<p class='muted'><a href='/login'>back to login</a> · questions:
{CONTACT}</p>"""
        return access_page("Sign up", inner)

    def users_page(self, msg):
        u = users() or {}
        rows = ""
        for uname in sorted(u, key=lambda x: (account_status(u[x]) != "pending",
                                              x)):
            rec = u[uname]
            st = account_status(rec)
            chip = ("<span class='chip stM'>pending</span>" if st == "pending"
                    else ("<span class='chip stV'>admin</span>"
                          if rec.get("role") == "admin"
                          else "<span class='chip stA'>annotator</span>"))
            acts = ""
            if st == "pending":
                acts += (f"<form class='mini' method='POST' action='/users'>"
                         f"<input type='hidden' name='username' "
                         f"value='{esc(uname)}'>"
                         f"<input type='hidden' name='act' value='approve'>"
                         f"<button>Approve</button></form> ")
            elif rec.get("role") != "admin":
                acts += (f"<form class='mini' method='POST' action='/users'>"
                         f"<input type='hidden' name='username' "
                         f"value='{esc(uname)}'>"
                         f"<input type='hidden' name='act' value='make_admin'>"
                         f"<button>Make admin</button></form> ")
            if uname != self.user:
                acts += (f"<form class='mini' method='POST' action='/users'>"
                         f"<input type='hidden' name='username' "
                         f"value='{esc(uname)}'>"
                         f"<input type='hidden' name='act' value='remove'>"
                         f"<button>Remove</button></form>")
            approved = (f"approved by {esc(display_name(rec['approved_by']))}"
                        if rec.get("approved_by") else "")
            rows += (f"<tr><td>{esc(uname)}</td><td>{esc(rec.get('name', ''))}"
                     f"</td><td>{chip}</td>"
                     f"<td class='muted'>{esc(rec.get('note') or '')}</td>"
                     f"<td class='muted'>{esc(rec.get('created_at') or '')} "
                     f"{approved}</td><td>{acts}</td></tr>")
        npend = sum(1 for r in u.values() if account_status(r) == "pending")
        body = (howto(
            "Every account on the site. Requests from the sign-up page "
            "appear here as pending and cannot log in until approved. "
            "Approving records your name and the time. Removing an account "
            "does not remove the annotations it already made — those stay "
            "in the log under its name.")
            + f"<h1>Users ({len(u)} · {npend} pending)</h1>"
            + ("<table><tr><th>Username</th><th>Name</th><th>Role</th>"
               "<th>Note</th><th>History</th><th>Actions</th></tr>"
               + rows + "</table>" if rows else
               "<div class='empty'>No accounts yet.</div>"))
        return self._page("Users", body, path="/users")

    def do_annotate(self, get):
        iid = get("issue")
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", iid or ""):
            return self._send(400, "Invalid issue.", "text/plain")
        # Lock before reading the baseline and keep it through every append.
        # The maintenance check is inside the lock, so in-flight writers finish
        # before an upgrade can replace their baseline.
        with article_write_lock(ROOT, iid):
            if upgrade_active(ROOT):
                return self._send(503, "Not saved: the corpus is being upgraded. Please reload this page after the upgrade and try again.", "text/plain")
            baseline = assembly_sha256(ROOT, iid)
            if not baseline or get("assembly_sha256") != baseline:
                return self._send(409, "Not saved: this article assembly changed since the page was opened. Please reload the page, review the current article, and repeat your correction.", "text/plain")
            return self._do_annotate_locked(get)

    def _do_annotate_locked(self, get):
        iid = get("issue")
        aid = get("article_id")
        act = get("act")
        back = get("back") or f"/article/{aid}"
        doc = effective_doc(iid)
        if not doc:
            return self._send(404, "no issue", "text/plain")
        art = next((a for a in doc["articles"]
                    if a["article_id"] == aid), None)
        if act == "meta" and art:
            ann_append(iid, self.user, "set_meta",
                       {"article_id": aid, "title": get("title"),
                        "author": get("author"), "type": get("type")})
        elif act == "facts" and art:
            # the record's facts beyond title/author/type: advertisement class and advertiser,
            # the work a house announcement quotes (assembly v2.1 fields, correctable by hand)
            payload = {"article_id": aid, "type": get("type") or art.get("type")}
            for k in ("ad_class", "advertiser", "excerpt_of", "department", "part_label", "part_n", "part_total", "illustrator"):
                if get(k, None) is not None:
                    payload[k] = get(k)
            if get("ad_class", None) is not None:
                payload["contains_excerpt"] = bool(get("contains_excerpt"))
            ann_append(iid, self.user, "set_meta", payload)
        elif act == "new_from" and get("frags"):
            # a new record from the chosen boxes (a story the machine never started)
            frags = [k.strip() for k in get("frags").split(",") if k.strip()]
            ann_append(iid, self.user, "new_article",
                       {"article_id": aid, "frags": frags, "type": get("type") or "story",
                        "title": get("title") or None})
            doc2 = effective_doc(iid)
            newest = max((a["article_id"] for a in doc2["articles"] if "_u" in a["article_id"]),
                         key=lambda x: int(x.rsplit("_u", 1)[-1]), default=None)
            back = f"/article/{newest}" if newest else back
        elif act == "remove_frags" and art and get("frags"):
            # take the chosen boxes out of this record and keep them aside as one loose record
            frags = [k.strip() for k in get("frags").split(",") if k.strip()]
            ann_append(iid, self.user, "new_article",
                       {"article_id": aid, "frags": frags, "type": "other",
                        "title": f"loose boxes from {aid}", "from_id": aid})
        elif act == "attach_pages" and art and get("from_page"):
            # every box on pages N..M (page furniture left out; boxes already here skipped)
            per_page, _ids = issue_frag_map(iid, doc)
            try:
                p0 = int(get("from_page"))
                p1 = int(get("to_page") or p0)
            except ValueError:
                p0 = p1 = None
            if p0 is not None:
                p1 = max(p0, min(p1, p0 + 30))
                for pno in sorted(p for p in per_page if p0 <= p <= p1):
                    for e in per_page[pno]:
                        if e["kind"] == "furniture":
                            continue
                        if e["kind"] == "article" and e["owner"] == aid:
                            continue
                        ann_append(iid, self.user, "move_frag",
                                   {"article_id": aid, "frag": e["key"],
                                    "to_id": aid})
        elif act == "text" and art:
            ann_append(iid, self.user, "set_text",
                       {"article_id": aid, "text": get("text")})
        elif act in ("up", "down") and art:
            order = [fragkey(fr) for fr in art["fragments"]]
            k = get("frag")
            if k in order:
                i = order.index(k)
                j = i - 1 if act == "up" else i + 1
                if 0 <= j < len(order):
                    order[i], order[j] = order[j], order[i]
                    ann_append(iid, self.user, "set_frag_order",
                               {"article_id": aid, "order": order})
        elif act == "detach" and art:
            ann_append(iid, self.user, "move_frag",
                       {"article_id": aid, "frag": get("frag"),
                        "to_id": "new"})
        elif act == "moveto" and get("to_id") and get("frag"):
            # source is wherever the fragment currently lives (an article
            # or the unsorted list); replay finds it by key
            ann_append(iid, self.user, "move_frag",
                       {"article_id": aid, "frag": get("frag"),
                        "to_id": get("to_id")})
        elif act == "moveto_many" and get("to_id") and get("frags"):
            # several boxes chosen on the scans, claimed in one confirm
            for k in get("frags").split(","):
                k = k.strip()
                if k:
                    ann_append(iid, self.user, "move_frag",
                               {"article_id": aid, "frag": k,
                                "to_id": get("to_id")})
        elif act == "moveto_range" and get("to_id") and get("frag"):
            # claim a box and everything after it, through page N
            # (reading order; page furniture is left out; capped at 30
            # pages so a slip of the finger stays repairable)
            start_key, to_id = get("frag"), get("to_id")
            per_page, _ids = issue_frag_map(iid, doc)
            try:
                start_page = int(start_key.split(":")[0])
            except ValueError:
                start_page = None
            if start_page is not None:
                try:
                    thru = int(get("thru") or start_page)
                except ValueError:
                    thru = start_page
                thru = max(start_page, min(thru, start_page + 30))
                begun = False
                for pno in sorted(p for p in per_page
                                  if start_page <= p <= thru):
                    for e in per_page[pno]:
                        if e["key"] == start_key:
                            begun = True
                        if not begun:
                            continue
                        if e["kind"] == "furniture":
                            continue
                        if e["kind"] == "article" and e["owner"] == to_id:
                            continue
                        ann_append(iid, self.user, "move_frag",
                                   {"article_id": aid, "frag": e["key"],
                                    "to_id": to_id})
        elif act == "order_js" and art and get("order"):
            order = [k for k in get("order").split(",") if k]
            ann_append(iid, self.user, "set_frag_order",
                       {"article_id": aid, "order": order})
        elif act == "fragtext" and get("frag"):
            ann_append(iid, self.user, "edit_frag_text",
                       {"article_id": aid, "frag": get("frag"),
                        "text": get("text")})
        elif act == "role" and get("frag"):
            ann_append(iid, self.user, "set_role",
                       {"article_id": aid, "frag": get("frag"),
                        "role": get("role")})
        elif act == "role_many" and get("frags"):
            # one role for several chosen segments at once (Sujin's note of 2026-09-03)
            for k in get("frags").split(","):
                k = k.strip()
                if k:
                    ann_append(iid, self.user, "set_role",
                               {"article_id": aid, "frag": k, "role": get("role")})
        elif act == "add_manual" and art and get("text"):
            ann_append(iid, self.user, "add_manual",
                       {"article_id": aid, "text": get("text")})
        elif act == "furniture" and art:
            ann_append(iid, self.user, "frag_furniture",
                       {"article_id": aid, "frag": get("frag"), "why": get("why")})
        elif act == "merge" and art and get("into_id"):
            ann_append(iid, self.user, "merge",
                       {"article_id": aid, "into_id": get("into_id")})
            back = f"/article/{get('into_id')}"
        elif act == "verify" and art:
            ann_append(iid, self.user, "verify", {"article_id": aid})
        elif act == "unverify" and art:
            ann_append(iid, self.user, "unverify", {"article_id": aid})
        return self._redirect(back)

    # --- pages ---
    def landing(self):
        c = cfg()
        n = len(c.get("issues", []))
        gated = site_password() is not None
        note = "" if gated else ("<p class='muted'>(No passcode is set right now, "
                                 "so member pages are open.)</p>")
        # the public counters read the explorer's database and the survey directly
        try:
            con = EX.db()
            n_issues = EX._val(con, "SELECT COUNT(*) FROM issues WHERE complete=1 AND kind='magazine'") or 0
            n_rec = EX._val(con, "SELECT COUNT(*) FROM records") or 0
            n_story = EX._val(con, "SELECT COUNT(*) FROM records WHERE type='story'") or 0
            n_words = EX._val(con, "SELECT COALESCE(SUM(n_words),0) FROM records WHERE type='story'") or 0
            n_ver = EX._val(con, "SELECT COUNT(*) FROM records WHERE status='verified'") or 0
            fr = EX.survey_frame(con)
            n_frame = fr.get("fiction") or 0
            strip = EX.year_strip_html(con)
        except Exception:
            n_issues = n_rec = n_story = n_words = n_ver = n_frame = 0
            strip = ""
        try:
            n_sel = (CR.progress() or {}).get("issues") or CR.corpus_list()["n"]
        except Exception:
            n_sel = 0
        if n_issues:
            # 5 Nov 2026: the corpus itself, not the approved list or the files processed — the magazine issues
            lede_run = (f"{n_issues:,} magazine issues, selected from the Internet Archive's pulp magazine collection, have been "
                        "downloaded, read page by page and cut into their printed pieces by a computer pipeline; a small team "
                        "checks and repairs the result.")
        else:
            lede_run = (f"{n} pilot issue{'s' if n != 1 else ''} are processed end to end: a computer pipeline reads "
                        "the scanned pages and cuts each issue into its printed pieces, and a small team checks and "
                        "repairs the result.")
        stats = stats_html([(n_frame, "fiction-magazine items in the archive"), (n_issues, "magazine issues read"),
                            (n_rec, "records"), (n_story, "stories"), (n_words, "words of story text"), (n_ver, "records verified")])
        body = f"""<div class='wrap'>
<div class='sitemark'><span class='tag'>PULP MAGAZINES · 1890–1955</span>
<span class='sub'>Pulp Fiction Corpus</span>
<a class='home' href='/people'>People</a></div>
<h1>Pulp Fiction Corpus</h1>
<p class='lede'>A research corpus in preparation: American pulp fiction magazines of 1890 to 1955, rebuilt from
the Internet Archive's scans into clean, page-anchored text for a registered study of how often stories repeat
one another. {lede_run} Every story, poem, article and advertisement is its own record, traceable to the place on
the scan where it was printed.</p>
<div class='grid2'>
<div class='card pad'><h3>What the site shows</h3><p>The corpus in layers: an overview of charts, lists of
authors, magazines, issues, stories and story pairs, a page for each of them, and the printed page on the scan with
the record behind it. Every number on the site can be followed down to the data it came from. The method page
quotes the Registered Report protocol step by step and says what the pipeline does for each step.</p></div>
<div class='card pad'><h3>What the team does here</h3><p>Behind the passcode is the team's workroom. The records the
pipeline made are read against the scans and corrected where they are wrong; every correction is kept in a log
beside the machine's draft, which is never edited in place. The reuse the detectors propose is judged by hand. Every
step of the corpus, from selection and reading to reconstruction and verification, is written down in the build log,
so that the corpus can be rebuilt and every figure on the site can be checked.</p></div>
</div>
<h2>The record so far</h2>
{stats}
{strip}
<p class='fine'>These counters read the working record directly and grow as issues are processed; the strip shows the era year by year.</p>
{PP.cards_html()}
<div class='card pad' style='margin-top:12px'><h3>Enter</h3><p><a class='btn' href='/login'>Enter the site</a></p>
<p class='fine'>With the shared passcode, or a named account (new accounts are approved by the project lead). To request access, write to {PP.contact_html(CONTACT)}.
Digital Humanities Engineering Center, Kyungpook National University, <a href='https://www.digihumeng.org'>www.digihumeng.org</a>, with the Narrative Intelligence Lab, Columbia University.</p>{note}</div>
<div class='footer'>Pulp Fiction Corpus · Digital Humanities Engineering Center, Kyungpook National University, with Columbia University · v{APP_VERSION}</div>
</div>"""
        return f"""<!doctype html><html><head><meta charset='utf-8'>
<meta name='viewport' content='width=device-width,initial-scale=1'>
<title>Pulp Fiction Corpus</title><style>{CSS}</style></head>
<body>{CENTER_BAR}{body}</body></html>"""

    def login_page(self, msg):
        m = f"<p class='muted'>{esc(msg)}</p>" if msg else ""
        acct = ""
        if users() is not None:
            acct = """<h2 style='border:0'>Annotator account</h2>
<form method='POST' action='/login'>
<p><input class='pw' type='text' name='username' placeholder='username'
autofocus> <input class='pw' type='password' name='password'
placeholder='password'> <button class='go'>Log in</button></p></form>
<p class='muted'>Named accounts can verify and correct articles; every
action is recorded under your name. No account yet?
<a href='/signup'>Request one</a>.</p>"""
        inner = f"""<h1 style='margin-top:0'>Collaborator access</h1>{m}
{acct}
<h2 style='border:0'>Guest (read only)</h2>
<form method='POST' action='/login'>
<p><input class='pw' type='password' name='passcode'
placeholder='shared passcode'> <button class='go'>Enter</button></p></form>
<p class='muted'>Accounts and the passcode: {CONTACT}. Once you are in,
the guide page in the top menu explains what everything is and what to
click first.</p>"""
        return access_page("Access", inner)

    def issues_page(self):
        c = cfg()
        rows = []
        n_dl = 0
        for i in c["issues"]:
            iid = i["id"]
            np = len(pages_of(iid))
            n_dl += 1 if np else 0
            sts = stages_of(iid)
            stage_cells = ", ".join(STAGE_LABEL.get(s, s) for s in sts) or "—"
            link = f"<a href='/issue/{iid}'>{esc(i['magazine'])} · {esc(i['cover_date'])}</a>"
            gold = "✓" if i.get("gold") else ""
            rows.append(f"<tr><td>{link}</td><td>{esc(i['genre'])}</td>"
                        f"<td class='num'>{np or '—'}</td><td>{gold}</td>"
                        f"<td class='muted'>{esc(stage_cells)}</td></tr>")
        approved = c.get("approved")
        state = ("" if approved else
                 "<div class='empty'>The 10-issue list is still marked "
                 "proposed (approved=false in config/pilot_issues.json). "
                 "Nothing has been downloaded from the Internet Archive yet — "
                 "the table below shows the plan, with zero pages "
                 "everywhere.</div>")
        body = (howto(
            "One row per pilot issue. Pages = working page images downloaded. "
            "The gold column marks issues with human-proofread text for "
            "accuracy measurement. Click an issue to see its pages, every "
            "processing stage, and downloads.")
            + f"<h1>Pilot issues ({n_dl} of {len(c['issues'])} downloaded)</h1>"
            + "<p class='muted'>This is the workroom's list of the pilot's ten issues with their processing stages. "
              "The explorer's issue list, built for the whole corpus, is <a href='/issues'>issues</a>; every step "
              "against the archive's collection is on <a href='/reuse/progress'>progress</a>.</p>"
            + state
            + "<table><tr><th>Issue</th><th>Genre</th><th>Pages</th>"
              "<th>Gold</th><th>Stages present</th></tr>"
            + "".join(rows) + "</table>")
        return self._page("Pilot issues (workroom)", body, path="/workroom/issues")

    def issue_page(self, iid):
        info = issue_by_id(iid)
        if not info:
            return self._page("Unknown", "<h1>Unknown issue</h1>")
        pngs = pages_of(iid)
        sts = stages_of(iid)
        t = [r for r in timings() if r.get("issue") == iid]
        trows = "".join(
            f"<tr><td>{esc(r['stage'])}</td><td class='num'>{r.get('pages') or ''}</td>"
            f"<td class='num'>{r['seconds']}</td>"
            f"<td class='num'>{round(r['seconds']/r['pages'],2) if r.get('pages') else ''}</td>"
            f"<td class='muted'>{esc(r.get('error',''))}</td></tr>"
            for r in t)
        dls = " · ".join(f"<a href='/dl/{iid}/{s}'>{esc(STAGE_LABEL.get(s,s))}</a>"
                         for s in sts)
        grid = " ".join(f"<a href='/issue/{iid}/p/{n}'>{n}</a>"
                        for n in range(1, len(pngs) + 1))
        empty = ("" if pngs else
                 "<div class='empty'>0 pages on disk for this issue — stage 1 "
                 "(download) has not run for it yet.</div>")
        pilot = any(i.get("id") == iid for i in cfg().get("issues", []))
        body = (howto(
            "This is one pilot issue. The page grid opens the side-by-side "
            "viewer (scan next to text, stage by stage). The timing table is "
            "the measured wall-clock of every pipeline stage on this issue — "
            "these numbers, times the size of the full archive, are how we "
            "decide the full-corpus method." if pilot else
            "This is one issue of the corpus run (the Phase 0–1 selection). The page grid opens the "
            "side-by-side viewer (scan next to text, stage by stage). The records table says how each record "
            "was assembled (the rules engine, then the language model's check), the model's lowest confidence "
            "on its boxes and its flags; ⚑ marks a record that needs a look. A correction made on a record's "
            "page is kept and replayed whenever the records are made again. The run's pace is on the "
            "Corpus run page.")
            + f"<h1>{esc(info['magazine'])} — {esc(info['cover_date'])}</h1>"
            + f"<p class='muted'>Internet Archive item {esc(info['ia_identifier'])} · "
              f"genre {esc(info['genre'])} · format {esc(info['format'])}"
            + (f" · gold: {esc(info['gold'].get('note',''))}" if info.get("gold") else "")
            + "</p>" + empty
            + (f"<h2>Pages ({len(pngs)})</h2><p class='pgnav'>{grid}</p>" if pngs else "")
            + self.issue_articles_html(iid)
            + (f"<h2>Downloads (full text per stage)</h2><p>{dls}</p>" if sts else "")
            + ("<h2>Timing so far</h2><table><tr><th>Stage</th><th>Pages</th>"
               "<th>Seconds</th><th>Sec/page</th><th>Note</th></tr>"
               + trows + "</table>" if t else
               ("<div class='empty'>No timing rows for this issue yet.</div>" if pilot else
                "<p class='muted'>The corpus run records its times per issue in data/corpus/events.jsonl; "
                "its pace is on the <a href='/run'>Corpus run</a> page.</p>"))
            + EX.issue_extra_html(iid))
        return self._page(info["magazine"], body, path=f"/issue/{iid}")

    def issue_articles_html(self, iid):
        doc = effective_doc(iid)
        if not doc:
            return ("<h2>Articles</h2><div class='empty'>Not yet assembled "
                    "— the article stage (s07) has not run for this issue."
                    "</div>")
        rows = "".join(
            f"<tr><td><a href='/article/{a['article_id']}'>"
            f"{esc(a.get('title') or '(untitled)')}</a></td>"
            f"<td>{esc(EX.display_author(a.get('author') or ''))}</td>"
            f"<td>{esc(a.get('type') or '')}</td>"
            f"<td>{STATUS_CHIP.get(a.get('status'), '')}</td>"
            + automation_cells(a) +
            f"<td class='num'>{a['pages'][0] if a['pages'] else '?'}–"
            f"{a['pages'][-1] if a['pages'] else '?'}</td></tr>"
            for a in doc["articles"])
        nv = sum(1 for a in doc["articles"] if a.get("status") == "verified")
        extra = (f"<p class='muted'>{nv} of {len(doc['articles'])} verified · "
                 f"{len(doc.get('furniture', []))} page-furniture units from "
                 f"the machine + {len(doc.get('user_furniture', []))} marked "
                 f"by annotators · {len(doc.get('unsorted', []))} segments "
                 f"unsorted, kept for review</p>")
        pub = doc.get("published") or {}
        how = (f"<p class='fine'>Assembled automatically: the rules engine (s08)"
               + (", then checked box by box by the language model (s12), which kept or changed each record" if pub.get("source") == "llm" else
                  ", then checked box by box by the language model (s12); what the model would change is applied, flagged or set "
                  "aside kind by kind, as decided after the model check review (6 October): advertising it finds inside a "
                  "record is moved out; its joins and splits are made but stay flagged; a box it would add or move out as "
                  "page furniture is listed in the flags; the kinds it mostly gets wrong are set aside" if pub.get("source") == "rules+model" else
                  " (not yet checked by the language model)")
               + f"; on this site since {esc(pub.get('ts', '')[:16].replace('T', ' '))}. The confidence is the model's lowest on the "
               "record's boxes; ⚑ marks a record the model disagrees with, left a decision open on, or was unsure of — the ones to "
               "look at first.</p>") if pub else ""
        return (f"<h2>Articles in this issue ({len(doc['articles'])})</h2>" + how +
                "<table><tr><th>Title as printed</th><th>Author</th>"
                "<th>Type</th><th>Status</th><th>Assembly</th><th>Confidence</th><th>Flags</th><th>Pages</th></tr>"
                + rows + "</table>" + extra)

    def viewer(self, iid, n, qs):
        info = issue_by_id(iid)
        if not info:
            return self._page("Unknown", "<h1>Unknown issue</h1>")
        pngs = pages_of(iid)
        sts = stages_of(iid)
        pagefile = f"page_{n:04d}.txt"
        rates = issue_rates(iid)

        # which method panels are shown: ?show=a,b,c (default: all available)
        show_param = qs.get("show", [""])[0]
        shown = [s for s in show_param.split(",") if s in sts] or list(sts)
        diff_stage = qs.get("diff", [""])[0]   # one panel may show its changes

        def url(show_list, dstage):
            q = []
            if show_list != sts:
                q.append("show=" + ",".join(show_list))
            if dstage:
                q.append("diff=" + dstage)
            return f"/issue/{iid}/p/{n}" + ("?" + "&".join(q) if q else "")

        # toggle row: click a method to show/hide its panel
        toggles = []
        for s in sts:
            if s in shown:
                new = [x for x in shown if x != s] or [s]
                cls = "on"
            else:
                new = [x for x in sts if x in shown or x == s]
                cls = ""
            toggles.append(f"<a class='{cls}' href='{url(new, diff_stage)}'>"
                           f"{esc(STAGE_LABEL.get(s, s))}</a>")
        toggle_row = ("".join(toggles)
                      or "<span class='muted'>no text stages yet — only the "
                         "scan is on disk</span>")

        # method panels, side by side
        panels = []
        for s in shown:
            text = page_text(iid, s, n)
            meta = stage_page_meta(iid, s).get(pagefile, {})
            model = meta.get("model") or STAGE_ENGINE.get(s) or (
                "deterministic rules" if s.startswith("rules_") else s)
            secs = meta.get("latency_s") or rates.get(s)
            facts = [esc(str(model))]
            if secs:
                facts.append(f"{round(secs, 2)} s/page")
            if meta.get("usd") is not None:
                facts.append(f"${meta['usd']:.4f}/page")
            if meta.get("accepted") is False:
                facts.append("guard: correction rejected, rules text kept")
            src = stage_input(s)
            dlink = ""
            if src and src in sts:
                if diff_stage == s:
                    dlink = (f" · <a href='{url(shown, '')}'>plain</a>")
                else:
                    dlink = (f" · <a href='{url(shown, s)}'>changes vs "
                             f"{esc(STAGE_LABEL.get(src, src))}</a>")
            if diff_stage == s and src:
                body_html = f"<pre>{diff_html(page_text(iid, src, n), text)}</pre>"
            elif text:
                body_html = f"<pre>{esc(text)}</pre>"
            else:
                body_html = ("<div class='empty' style='border:0'>This stage "
                             "has not run for this page yet.</div>")
            panels.append(
                f"<div class='panel'><div class='ph'>"
                f"<span class='nm'>{esc(STAGE_LABEL.get(s, s))}</span><br>"
                f"<span class='facts'>{' · '.join(facts)}{dlink}</span></div>"
                f"{body_html}</div>")
        grid = ("<div class='panelgrid'>" + "".join(panels) + "</div>"
                if panels else
                "<div class='panelgrid'><div class='empty'>No text stages have "
                "run yet for this issue. After stage s02 the first method "
                "panel appears here; each later stage adds its own panel with "
                "its time and model.</div></div>")

        # scan + layout overlay (route A coordinates)
        lay = layout_of(iid, n)
        svg = ""
        laynote = ""
        if lay and lay.get("width"):
            boxes = []
            for rg in lay["regions"]:
                x0, y0, x1, y1 = rg["bbox"]
                boxes.append(
                    f"<rect x='{x0}' y='{y0}' width='{x1-x0}' height='{y1-y0}' "
                    f"fill='none' stroke='var(--accent)' stroke-opacity='0.55' "
                    f"stroke-width='3'/>"
                    f"<text x='{x0+4}' y='{max(y0-6,12)}' class='boxlabel'>"
                    f"{esc(rg['label'])}</text>")
            svg = (f"<svg viewBox='0 0 {lay['width']} {lay['height']}' "
                   f"preserveAspectRatio='none'>{''.join(boxes)}</svg>")
        else:
            laynote = ("<p class='muted' style='font-size:12.5px'>No layout "
                       "regions for this page yet — the boxes appear after "
                       "stage s02 (layout detection) has run.</p>")
        img = (f"<img src='/img/{iid}/page_{n:04d}.png' alt='page scan'>"
               if 0 < n <= len(pngs) else
               "<div class='empty'>No scan image for this page.</div>")

        nav = (f"<span class='pgnav'>"
               + (f"<a href='/issue/{iid}/p/{n-1}'>&larr; page {n-1}</a>" if n > 1 else "")
               + f" page {n} of {len(pngs) or '?'} "
               + (f"<a href='/issue/{iid}/p/{n+1}'>page {n+1} &rarr;</a>" if n < len(pngs) else "")
               + "</span>")
        body = (howto(
            "Left: the scan, with the layout regions our detector found drawn "
            "on it once stage s02 has run. Right: one panel per cleaning "
            "method, side by side, each labeled with the model used, its "
            "measured seconds per page, and its cost per page where money is "
            "involved — so methods can be compared directly for quality "
            "against computing power. Click a method name above to show or "
            "hide its panel; inside a panel, 'changes' marks what that method "
            "changed against its input: <span class='d_ins'>added</span>, "
            "<span class='d_del'>removed</span>. Text is verbatim — errors "
            "are shown, not hidden.")
            + f"<h1><a href='/issue/{iid}'>{esc(info['magazine'])} "
              f"{esc(info['cover_date'])}</a> · page {n}</h1>"
            + f"<p class='stages'>{toggle_row}</p>"
            + f"<p>{nav}</p>"
            + f"<div class='viewer'><div class='scan'>{img}{svg}{laynote}</div>"
            + grid + "</div>")
        return self._page(f"{info['magazine']} p{n}", body,
                    path=f"/issue/{iid}/p/{n}")

    def articles_page(self, qs):
        """Every record of every issue on the site — the pilot's and the corpus run's — from the explorer database
        (v0.18.0: the corpus is too large to read issue by issue at every visit), paged, with how each was assembled,
        the model's confidence and its flags; "needs a look" lists the records the automation is least sure of first.
        Statuses are as of the last refresh (scripts/site_refresh.py, every few minutes), the pilot's live."""
        g = lambda k: (qs.get(k, [""])[0] or "").strip()      # noqa: E731
        q, typ, stat, look, mag = g("q").lower(), g("type"), g("status"), g("look"), g("mag")
        con = EX.db()
        conds, args = [], []
        if q:
            conds.append("(LOWER(title) LIKE ? OR LOWER(author) LIKE ? OR id LIKE ?)")
            args += [f"%{q}%", f"%{q}%", f"%{q}%"]
        if typ:
            conds.append("type=?")
            args.append(typ)
        if stat:
            conds.append("status=?")
            args.append(stat)
        if look == "1":
            conds.append("needs_look=1")
        if mag:
            conds.append("(mag_slug=? OR magazine=?)")
            args += [mag, mag]
        where = (" WHERE " + " AND ".join(conds)) if conds else ""
        try:
            total_all = EX._val(con, "SELECT COUNT(*) FROM records") or 0
            total = EX._val(con, f"SELECT COUNT(*) FROM records{where}", args) or 0
            n_look = EX._val(con, "SELECT COUNT(*) FROM records WHERE needs_look=1") or 0
            n_ver = EX._val(con, "SELECT COUNT(*) FROM records WHERE status='verified'") or 0
            types = [r["type"] for r in EX._rows(con, "SELECT DISTINCT type FROM records ORDER BY type") if r["type"]]
        except Exception:                                   # a database from before v0.18.0 (no needs_look column yet)
            return self._page("Articles", "<h1>Articles</h1><div class='empty'>The explorer database is being rebuilt with the "
                                          "corpus; this page returns within minutes.</div>", path="/articles")
        pager, lim, off = EX._pager(qs, total, "/articles")
        order = ("needs_look DESC, " if look == "1" else "") + (
            "CASE type WHEN 'story' THEN 0 WHEN 'serial_part' THEN 0 WHEN 'poem' THEN 1 WHEN 'feature' THEN 2 WHEN 'letters' THEN 3 "
            "WHEN 'other' THEN 4 WHEN 'toc' THEN 5 WHEN 'house' THEN 6 WHEN 'ad' THEN 7 ELSE 4 END, "
            "CASE status WHEN 'verified' THEN 0 WHEN 'modified' THEN 1 ELSE 2 END, year, issue, first_page")
        rows = EX._rows(con, f"SELECT id, issue, magazine, cover_date, type, title, author, status, pages, n_words, confidence, assembly, "
                             f"needs_look, flags FROM records{where} ORDER BY {order} LIMIT ? OFFSET ?", args + [lim, off])
        live = {}
        pilot = {i["id"] for i in cfg()["issues"]}
        for iid in {r["issue"] for r in rows if r["issue"] in pilot}:
            d = effective_doc(iid)
            for a in (d or {}).get("articles", []):
                live[a["article_id"]] = a.get("status")
        built = EX.meta_value(con, "built") or ""

        def sel(name, opts, cur):
            return (f"<select name='{name}' style='font-size:14px;padding:4px'>"
                    + "".join(f"<option value='{esc(v)}' {'selected' if v == cur else ''}>{esc(t)}</option>" for v, t in opts) + "</select>")
        form = ("<form method='GET' action='/articles' style='margin:0 0 14px'>"
                f"<input type='text' name='q' value='{esc(q)}' placeholder='title, author or id' "
                "style='font-size:14px;padding:4px;border:1px solid var(--grid2)'> "
                + sel("type", [("", "all types")] + [(t, t) for t in types], typ) + " "
                + sel("status", [("", "all statuses"), ("auto", "auto"), ("modified", "modified"), ("verified", "verified")], stat) + " "
                + sel("look", [("", "every record"), ("1", "needs a look (the automation unsure)")], look)
                + (f"<input type='hidden' name='mag' value='{esc(mag)}'>" if mag else "")
                + " <button style='font-size:14px;padding:4px 10px'>Find</button></form>")
        trows = ""
        for r in rows:
            pgs = EX._j(r["pages"], []) or []
            st = live.get(r["id"], r["status"])
            trows += (f"<tr><td><a href='/article/{esc(r['id'])}'>{esc(r['title'] or '(untitled)')}</a></td>"
                      f"<td>{esc(EX.display_author(r['author'] or ''))}</td><td>{esc(r['type'] or '')}</td>"
                      f"<td>{STATUS_CHIP.get(st, '')}</td>" + automation_cells(dict(r)) +
                      f"<td><a href='/issue/{esc(r['issue'])}'>{esc(r['magazine'] or r['issue'])} {esc(r['cover_date'] or '')}</a></td>"
                      f"<td class='num'>{pgs[0] if pgs else ''}–{pgs[-1] if pgs else ''}</td><td class='num'>{r['n_words'] or ''}</td></tr>")
        body = (howto(
            "Every separately printed unit — stories, serial instalments, poems, features, letters pages, advertisements — of every "
            "issue on the site: the ten pilot issues and the corpus run's issues as they are assembled. Each row says how the "
            "automation made the record (the rules engine, and whether the language model has checked it: it agrees; its "
            "changes of a kind people found it right on are applied; or it disagrees and the flags say what it would change), the "
            "model's lowest confidence on its boxes, and its flags; ⚑ marks the records the automation is least sure of. Choose "
            "'needs a look' to see those first. Click a title to view it on the scans — and, with an annotator account, to fix and "
            "verify it; every correction is kept and replayed, and the corrections are what the rules and the model are improved from.")
            + f"<h1>Articles ({total:,} of {total_all:,} · {n_ver:,} verified · {n_look:,} need a look)</h1>"
            + f"<p class='fine'>As of the last refresh of the site's database, {esc(built)} (every few minutes while the corpus runs).</p>"
            + form + pager
            + ("<table><tr><th>Title as printed</th><th>Author</th><th>Type</th><th>Status</th><th>Assembly</th><th>Confidence</th>"
               "<th>Flags</th><th>Issue</th><th>Pages</th><th>Words</th></tr>" + trows + "</table>" + pager if trows else
               "<div class='empty'>0 articles match.</div>"))
        return self._page("Articles", body, path="/articles")

    def article_page(self, aid):
        art, doc = article_by_id(aid)
        if not art:
            return self._page("Unknown", "<h1>Unknown article</h1>")
        iid = doc["issue"]
        baseline = doc.get("_assembly_sha256", "")
        info = issue_by_id(iid) or {}
        can = self.user != "guest"
        others = [a for a in doc["articles"] if a["article_id"] != aid]
        per_page, ids = issue_frag_map(iid, doc)
        overrides = doc.get("frag_overrides", {})
        roles = doc.get("frag_roles", {})
        ROLE_SEC = {"title": "T", "subtitle": "T", "author": "A", "teaser": "Z", "synopsis": "Z", "note": "Z"}
        CHAPTER_ROLES = ("chapter_number", "chapter_title", "section")
        PARATEXT_ROLES = ("teaser", "synopsis", "note")
        ROLE_GROUP = {"title": "T", "subtitle": "T", "author": "A", "teaser": "Z", "synopsis": "Z", "note": "Z", "caption": "Z",
                      "chapter_number": "C", "chapter_title": "C", "section": "C"}
        GROUP_COLOUR = {"T": "var(--accent)", "A": "var(--green2)", "C": "var(--purple2)", "Z": "var(--warn)", "B": "var(--accent2)",
                        "other": "var(--muted)", "furniture": "var(--grid2)", "unsorted": "#eda100"}
        AD_CLASSES = ("house_next_issue", "house_self", "house_sibling", "house_form", "trade", "classified")
        TYPES = ("story", "poem", "feature", "letters", "ad", "house", "toc", "other")

        def artopt(o):
            """Readable dropdown label: short id, page range, title."""
            pgs = o.get("pages") or []
            pr = f"pp {pgs[0]}-{pgs[-1]}" if pgs else "no pages"
            t = " ".join((o.get("title") or "untitled").split())[:26]
            short = o["article_id"].rsplit("_", 1)[-1]
            return f"{short} · {pr} · {t}"

        def hidden(**kw):
            s = (f"<input type='hidden' name='issue' value='{iid}'>"
                 f"<input type='hidden' name='article_id' value='{aid}'>"
                 f"<input type='hidden' name='assembly_sha256' value='{baseline}'>")
            for k, v in kw.items():
                s += f"<input type='hidden' name='{k}' value='{esc(str(v))}'>"
            return s

        def mini(label, **kw):
            # one light button; the click handler in WB_JS posts the fields (v0.13.1: as forms
            # with five hidden inputs each, the buttons of a 1,095-segment record made 7 MB)
            return (f"<button class='mb' data-p=\"{esc(json.dumps(kw, ensure_ascii=False))}\">"
                    f"{label}</button> ")

        st = art.get("status", "auto")
        stline = STATUS_CHIP.get(st, "")
        order_ids = [a["article_id"] for a in doc["articles"]]
        nxt = None
        if aid in order_ids:
            k0 = order_ids.index(aid)
            ring = order_ids[k0 + 1:] + order_ids[:k0]
            nxt = next((x for x in ring
                        if next(a for a in doc["articles"]
                                if a["article_id"] == x)["status"] != "verified"),
                       None)
        if st == "verified":
            stline += (f" <span class='muted'>by "
                       f"{esc(display_name(art['verified_by']))} at "
                       f"{esc(art['verified_at'])}</span>")
            if can:
                stline += " " + mini("Remove verification", act="unverify")
        else:
            if art.get("modified_by"):
                stline += (" <span class='muted'>changed by "
                           + esc(", ".join(display_name(u)
                                           for u in art["modified_by"]))
                           + "</span>")
            if can:
                stline += " " + mini("Mark as verified", act="verify")
                if nxt:
                    stline += mini("Verify, then next unverified",
                                   act="verify", back=f"/article/{nxt}")

        metaform = ""
        cur_type = art.get("type") or "other"
        if cur_type == "serial_part":
            cur_type = "story"
        if can:
            topts = "".join(
                f"<option value='{t}' "
                f"{'selected' if t == cur_type else ''}>"
                f"{t}</option>"
                for t in TYPES)
            metaform = ("<form class='annform' method='POST' "
                        "action='/annotate' style='margin:8px 0'>"
                        + hidden(act="meta")
                        + f"<input type='text' name='title' size='40' "
                        f"value='{esc(art.get('title') or '')}' "
                        f"placeholder='title as printed'> "
                        f"<input type='text' name='author' size='24' "
                        f"value='{esc(art.get('author') or '')}' "
                        f"placeholder='author as printed'> "
                        f"<select name='type'>{topts}</select> "
                        f"<button>Save title / author / type</button></form>")
            # the facts panel is confirm-or-override (Sujin's note of 2026-09-03): the machine's readings stand
            # in the fields; a person changes only what is wrong. The excerpt flag is the machine's (set when
            # the text matches a story record); the quoted work is chosen from the corpus's story records.
            copts = "".join(
                f"<option value='{c}' {'selected' if c == (art.get('ad_class') or '') else ''}>{c or '(none)'}</option>"
                for c in ("",) + AD_CLASSES)
            ex_cur = _excerpt_of_text(art.get("excerpt_of"))
            story_opts = "".join(
                f"<option value='{esc(o.get('title') or '')}' {'selected' if (o.get('title') or '') == ex_cur.split(' by ')[0] else ''}>"
                f"{esc((o.get('title') or '?')[:50])}{(' — ' + esc(EX.display_author(o['author']))) if o.get('author') else ''}</option>"
                for o in doc["articles"] if o.get("type") in ("story", "serial_part") and o["article_id"] != aid)
            ser = art.get("serial") or {}
            is_story = cur_type in ("story", "poem", "feature", "letters")
            metaform += ("<details style='margin:0 0 8px'><summary class='muted' style='cursor:pointer'>"
                         "Record facts — the machine's readings; change only what is wrong</summary>"
                         "<form class='annform' method='POST' action='/annotate' style='margin:6px 0'>"
                         + hidden(act="facts")
                         + f"<input type='hidden' name='type' value='{esc(cur_type)}'>"
                         + (f"<label>department <input type='text' name='department' size='22' value='{esc(art.get('department') or '')}' "
                            f"placeholder='standing department, if any'></label> " if is_story else "")
                         + (f"<label>serial: part label <input type='text' name='part_label' size='12' value='{esc(ser.get('part_label') or '')}' placeholder='Part One'></label> "
                            f"<label>part no. <input type='text' name='part_n' size='2' value='{esc(ser.get('part_n') or '')}'></label> "
                            f"<label>of <input type='text' name='part_total' size='2' value='{esc(ser.get('part_total') or '')}'></label> "
                            if cur_type == "story" else "")
                         + (f"<label>illustrator <input type='text' name='illustrator' size='16' value='{esc(art.get('illustrator') or '')}'></label> " if is_story else "")
                         + (f"<label>class <select name='ad_class'>{copts}</select> <span class='muted'>(read from the text by rule)</span></label> "
                            f"<label>advertiser <input type='text' name='advertiser' size='22' "
                            f"value='{esc(art.get('advertiser') or '')}' placeholder='company or magazine'></label> "
                            f"<label>quotes the story <select name='excerpt_of'><option value=''>(none)</option>{story_opts}</select></label> "
                            f"<label><input type='checkbox' name='contains_excerpt' value='1' "
                            f"{'checked' if art.get('contains_excerpt') else ''}> contains a verbatim excerpt "
                            "<span class='muted'>(set by the machine when the text matches a story; kept out of the reuse inventory)</span></label> "
                            if cur_type in ("ad", "house", "other") else "")
                         + "<button>Save facts</button></form>"
                         + ("<p class='muted' style='font-size:12px;margin:2px 0'>Classes: house_next_issue = the magazine "
                            "announcing its next issue; house_self = subscriptions, back numbers, the magazine about itself; "
                            "house_sibling = the publisher's other magazines; house_form = the magazine's own ballot or coupon; "
                            "trade = an outside advertiser; classified = a block of small classified advertisements. "
                            "A record of type house is the publisher's own matter; ad is an outside advertiser's.</p>"
                            if cur_type in ("ad", "house", "other") else "")
                         + "</details>")

        # LEFT: every page of the ISSUE (lazy-loaded), so missing segments
        # anywhere can be found and pulled in; opens at the story's first page
        allpages = sorted(per_page.keys())
        firstpg = art["pages"][0] if art["pages"] else (
            allpages[0] if allpages else 1)
        left = ""
        for pno in allpages:
            lay = layout_of(iid, pno) or {}
            W = lay.get("width") or 1000
            H = lay.get("height") or 1400
            regs = page_regions(iid, pno)
            boxes = ""
            for e in per_page.get(pno, []):
                mine = e["kind"] == "article" and e["owner"] == aid
                # one colour per group, the same on the box, its label and the card's id chip (v0.16.0, Heejin's
                # notes of 2026-09-06): title/subtitle, author, chapter info, paratext, body; other records, furniture,
                # unsorted in their own greys and amber. The colours live in the stylesheet, by the group class on
                # the <g> (v0.16.1): a colour token written into an SVG attribute (fill='var(--accent)') is read by
                # Chrome but not by every browser — on Heejin's the boxes lost their outlines and the labels went
                # black ("Color code of labels in the layout is gone", 2026-09-06)
                if mine:
                    role = roles.get(e["key"], "")
                    grp = ROLE_GROUP.get(role, "B")
                elif e["kind"] == "article":
                    grp = "O"
                elif e["kind"] == "furniture":
                    grp = "F"
                else:
                    grp = "U"
                inner, lx, ly, rx = "", None, None, None
                for r in e["region_ids"]:
                    if r < len(regs):
                        x0, y0, x1, y1 = regs[r]["bbox"]
                        inner += (f"<rect class='bx' x='{x0}' y='{y0}' "
                                  f"width='{x1-x0}' height='{y1-y0}'/>")
                        if lx is None:
                            lx, ly, rx = x0, y0, x1
                if lx is not None:
                    # the label stands in the page margin beside the box, never on the text (Heejin, 2026-09-06):
                    # the left margin for a box in the left half of the page, the right margin otherwise
                    fs = max(22, int(H * 0.018))
                    w = int(fs * 0.62 * len(e["id"])) + 12
                    left_half = (lx + rx) / 2 < W / 2 or (rx - lx) > 0.6 * W
                    bx = (lx - w - 4) if left_half else (rx + 4)
                    bx = max(0, min(bx, W - w))
                    by = max(ly - 2, 0)
                    inner += (f"<rect class='lab' x='{bx}' y='{by}' width='{w}' height='{fs+6}' rx='4'/>"
                              f"<text class='labt' x='{bx+6}' y='{by+fs}' "
                              f"font-size='{fs}'>{e['id']}</text>")
                r0 = e["region_ids"][0] if e["region_ids"] else -1
                snip = ((regs[r0].get("text") or "")[:110]
                        if 0 <= r0 < len(regs) else "")
                if mine:
                    binfo, ownerlink = "this article", ""
                elif e["kind"] == "article":
                    binfo = ("belongs to: "
                             + (e.get("title") or e["owner"] or "?")[:40])
                    ownerlink = f"/article/{e['owner']}"
                elif e["kind"] == "furniture":
                    binfo, ownerlink = (e.get("title")
                                        or "page furniture"), ""
                elif e["kind"] == "unsorted":
                    binfo, ownerlink = "unsorted", ""
                else:
                    binfo, ownerlink = "not assigned by the machine", ""
                boxes += (f"<g class='fbox g{grp}' data-key='{e['key']}' "
                          f"data-selkey='{e['key']}' "
                          f"data-member='{1 if mine else 0}' "
                          f"data-boxid='{e['id']}' "
                          f"data-info='{esc(binfo)} · {esc(e.get('label') or '')}' "
                          f"data-ownerlink='{ownerlink}' "
                          f"data-snip='{esc(snip)}'>{inner}</g>")
            inart = pno in art["pages"]
            left += (f"<div class='scanwrap' id='pg{pno}'>"
                     f"<img src='/thumb/{iid}/page_{pno:04d}.jpg' "
                     f"loading='lazy' decoding='async' alt='page {pno}'>"
                     f"<svg viewBox='0 0 {W} {H}' "
                     f"preserveAspectRatio='none'>{boxes}</svg>"
                     f"<div class='pgcap'>page {pno}"
                     + (" · A PAGE OF THIS ARTICLE" if inart else "")
                     + f" · <a href='/issue/{iid}/p/{pno}' target='_blank'>"
                     "full size</a></div></div>")
        if not allpages:
            left = "<div class='empty'>No scan pages in this issue.</div>"

        # RIGHT: cards in three color-coded sections
        body_keys = [fragkey(fr) for fr in art.get("fragments", [])
                     if roles.get(fragkey(fr)) not in
                     ("title", "subtitle", "author")]
        n_body = len(body_keys)
        sec = {"T": "", "A": "", "B": "", "Z": ""}
        n_manual_lbl = 0
        body_pos = 0
        for fr in art.get("fragments", []):
            k = fragkey(fr)
            manual = fr.get("mid") is not None
            if manual:
                n_manual_lbl += 1
                fid = f"M{n_manual_lbl}"
                lab = ""
            else:
                fid = ids.get(k, "?")
                regs0 = page_regions(iid, fr["page"])
                r0 = fr["region_ids"][0] if fr["region_ids"] else -1
                lab = (regs0[r0].get("label", "") if 0 <= r0 < len(regs0)
                       else "")
            txt = frag_text(iid, fr, overrides)
            role = roles.get(k, "")
            s_key = ROLE_SEC.get(role, "B")
            in_body = s_key == "B"
            if in_body:
                body_pos += 1
            corrected = (k in overrides) and not manual
            btns = ""
            if can:
                if in_body:
                    # one option in the HTML; the list of positions is built when the box is
                    # opened (v0.13.1: a 1,095-segment record carried 1.2 million options, 48 MB)
                    btns += (f"<select class='posdd' data-key='{k}' data-n='{n_body}' "
                             f"data-pos='{body_pos}' title='move to position'>"
                             f"<option value='{body_pos}' selected>{body_pos}</option>"
                             f"</select> ")
                # every role button is always there, the current one marked: a role is replaced in one
                # step (Sujin's note of 2026-09-03), and the groups follow Heejin's hierarchy of 2026-09-04
                def rb(label, r_):
                    if r_ == role:
                        return f"<span class='mini cur' title='the current role'>{label}</span> "
                    return mini(label, act="role", frag=k, role=r_)
                btns += ("<span class='rgrp'>" + rb("Title", "title") + rb("Subtitle", "subtitle") + rb("Author", "author") + "</span>"
                         "<span class='rgrp' title='Chapter info'>" + rb("Chapter no.", "chapter_number") + rb("Chapter title", "chapter_title")
                         + rb("Section", "section") + "</span>"
                         "<span class='rgrp' title='Paratext: editorial text about the story, never story text'>"
                         + rb("Teaser", "teaser") + rb("Synopsis", "synopsis") + rb("Note", "note") + "</span>"
                         + (mini("Body text", act="role", frag=k, role="") if role else ""))
                btns += ("<span class='rgrp'>" + mini("Not story text", act="furniture", frag=k)
                         + mini("Text in picture", act="furniture", frag=k, why="text in picture")
                         + mini("Detach", act="detach", frag=k) + "</span>")
                if others:
                    # the list of records is written once (TO_OPTS) and copied into the box when
                    # it is opened (v0.13.1: sixty options on every one of a thousand cards)
                    btns += ("<span class='mini' title='send this one segment to another article: "
                             "pick the article, then press move to'>"
                             "<span class='muted'>this segment belongs in:</span> "
                             f"<select class='todd' name='to_id'><option value=''>…</option></select>"
                             f"<button class='mb' data-sel='to_id' data-p=\"{esc(json.dumps({'act': 'moveto', 'frag': k}))}\">"
                             "Move to</button></span>")
            rc = ("<span class='rolechip"
                  + (" t" if role in ("title", "subtitle") else "")
                  + (" z" if role in PARATEXT_ROLES else "")
                  + (" c" if role in CHAPTER_ROLES else "")
                  + f"'>{esc(role.replace('_', ' '))}</span>") if role else ""
            card_cls = ("rC" if role in CHAPTER_ROLES else s_key)
            chip_colour = GROUP_COLOUR[ROLE_GROUP.get(role, "B")]
            drag = " draggable=true" if (can and in_body) else ""
            pick = (f"<input type='checkbox' class='pick' data-key='{k}' title='choose this segment "
                    f"(then: move the chosen segments to a new record, or take them out)'> " if (can and not manual) else "")
            sec[s_key] += (
                f"<div class='card r{card_cls}' data-key='{k}'{drag}>"
                f"<div class='ch'>{pick}"
                f"<span class='idchip' data-selkey='{k}' style='background:{chip_colour}'>{fid}</span>{rc}"
                f"<span class='muted'>"
                + ("added by annotator" if manual else f"page {fr['page']}")
                + (f" · {esc(lab)}" if lab else "")
                + f"{' · corrected' if corrected else ''}</span>"
                f"<span style='margin-left:auto'>{btns}</span></div>"
                f"<div class='cardtext{' edited' if corrected else ''}' "
                f"data-key='{k}'>{esc(txt)}</div></div>")

        addmanual = ""
        if can:
            addmanual = ("<details><summary class='muted' "
                         "style='cursor:pointer;margin:2px 0 12px'>add a "
                         "text segment by hand (for words the scan reading "
                         "missed)</summary>"
                         "<form class='annform' method='POST' "
                         "action='/annotate'>" + hidden(act="add_manual")
                         + "<textarea name='text' placeholder='the missing "
                         "text, exactly as printed'></textarea>"
                         "<p><button>Add segment</button></p></form>"
                         "</details>")

        hintT = ("<div class='sechint'>none yet — press 'Title' or "
                 "'Subtitle' on a body segment below</div>")
        hintA = ("<div class='sechint'>none yet — press 'Author' on the "
                 "by-line segment below</div>")
        hintZ = ("<div class='sechint'>none — the teaser (the blurb), the synopsis (the recap on a later "
                 "instalment) and notes (credits, 'Illustrated by', a tail line) are editorial text about the "
                 "story, kept as metadata, never story text</div>")
        level1 = ("Article — on the contents page" if art.get("toc") or art.get("title_source") == "contents"
                  else ("Contents page" if art.get("type") == "toc" else "Non-article — not on the contents page"))
        sections = (
            f"<div class='muted' style='font-size:12px;margin:0 0 6px'>{level1} · type {esc(cur_type)}"
            + (f" · department {esc(art['department'])}" if art.get("department") else "") + "</div>"
            "<div class='secbar secT'>Title and subtitle</div>"
            + (sec["T"] or hintT)
            + "<div class='secbar secA'>Author</div>"
            + (sec["A"] or hintA)
            + "<div class='secbar secZ'>Paratext — teaser · synopsis · note</div>"
            + (sec["Z"] or hintZ)
            + f"<div class='secbar secB'>Body text · {n_body} segments in "
            f"reading order (chapter info in purple)</div>"
            + "<div id='cards'>" + sec["B"] + "</div>"
            + addmanual
            + "<script>var TO_OPTS=" + json.dumps([[o["article_id"], artopt(o)] for o in others], ensure_ascii=False)
            .replace("</", "<\\/") + ";</script>")

        # every other box on the same pages, whatever its classification
        oth = ""
        for pno in art["pages"]:
            for e in per_page.get(pno, []):
                if e["kind"] == "article" and e["owner"] == aid:
                    continue
                fr = {"page": e["page"], "region_ids": e["region_ids"]}
                txt = frag_text(iid, fr, overrides)[:180]
                if e["kind"] == "article":
                    owner = ("belongs to <a href='/article/" + e["owner"]
                             + "'>" + esc((e.get("title")
                                           or e["owner"])[:36]) + "</a>")
                elif e["kind"] == "furniture":
                    owner = esc(e.get("title") or "page furniture")
                elif e["kind"] == "unsorted":
                    owner = "unsorted"
                else:
                    owner = "not assigned by the machine"
                lab = esc(e.get("label") or "")
                add = (mini("Add to this article", act="moveto",
                            frag=e["key"], to_id=aid) if can else "")
                oth += (f"<div class='othercard card' data-key='{e['key']}'>"
                        f"<div class='ch'><span class='idchip other' "
                        f"data-selkey='{e['key']}'>{e['id']}</span>"
                        f"<span class='muted'>{owner} · {lab}</span>"
                        f"<span style='margin-left:auto'>{add}</span></div>"
                        f"<div class='cardtext'>{esc(txt) or '(no text)'}"
                        f"</div></div>")

        mergeform = ""
        if can and others:
            opts = "".join(
                f"<option value='{o['article_id']}'>"
                f"{esc(artopt(o))}</option>" for o in others)
            pullopts = opts
            mergeform = (
                "<span class='muted'>pull a whole other article INTO this "
                "one (its segments join the end of this body text):</span> "
                "<form class='mini' method='POST' action='/annotate'>"
                f"<input type='hidden' name='issue' value='{iid}'>"
                f"<input type='hidden' name='assembly_sha256' value='{baseline}'>"
                f"<input type='hidden' name='act' value='merge'>"
                f"<input type='hidden' name='into_id' value='{aid}'>"
                f"<select name='article_id'>{pullopts}</select>"
                f"<button>Pull it into this article</button></form>"
                "<br><span class='muted'>or send THIS whole article into "
                "another one:</span> "
                "<form class='mini' method='POST' action='/annotate'>"
                + hidden(act="merge")
                + f"<select name='into_id'>{opts}</select>"
                f"<button>Merge this article into it</button></form>")

        textblock = ("<details><summary class='muted' "
                     "style='cursor:pointer'>assembled reading text "
                     "(from the body segments above)</summary>"
                     "<pre style='max-height:none'>"
                     + esc(art.get("text") or "(no text)") + "</pre>"
                     "</details>")

        meta = (f"{esc(art.get('type') or '')} · "
                f"<a href='/issue/{iid}'>{esc(info.get('magazine', iid))} "
                f"{esc(info.get('cover_date', ''))}</a> · pages "
                f"{art['pages'][0] if art['pages'] else '?'}–"
                f"{art['pages'][-1] if art['pages'] else '?'} · "
                f"{len((art.get('text') or '').split())} words · assembled "
                f"by {esc(doc.get('backend', '?'))}")
        facts = []
        if art.get("ad_class"):
            facts.append(f"advertisement class <b>{esc(art['ad_class'])}</b>")
        if art.get("advertiser"):
            facts.append(f"advertiser {esc(art['advertiser'])}")
        if art.get("n_items"):
            facts.append(f"{art['n_items']} items")
        if art.get("announces"):
            facts.append("announces " + "; ".join(
                esc(x.get("title") or "?") + (f" by {esc(EX.display_author(x['author']))}" if x.get("author") else "")
                for x in art["announces"][:8]))
        if art.get("contains_excerpt"):
            facts.append("<b>contains a verbatim excerpt</b>"
                         + (f" of {esc(_excerpt_of_text(art.get('excerpt_of'), display=True))}" if art.get("excerpt_of") else "")
                         + " — left out of the reuse inventory")
        if art.get("chapters"):
            facts.append("chapters: " + "; ".join(
                (esc(c.get("number") or "") + (" " if c.get("number") and c.get("title") else "") + esc(c.get("title") or "")).strip()
                + (f" (p.{c['page']})" if c.get("page") else "") for c in art["chapters"][:40]))
        if art.get("flags"):
            facts.append("machine notes: " + "; ".join(esc(f) for f in art["flags"][:10]))
        facts_html = (f"<p class='muted' style='font-size:12.5px'>{' · '.join(facts)}</p>" if facts else "")
        guestnote = ("" if can else
                     "<p class='muted'>You are viewing as guest — log in "
                     "with an annotator account to correct or verify.</p>")
        artlinks = " ".join(
            f"<a href='#' onclick='scrollLeftTo({p});return false'>{p}</a>"
            for p in art["pages"][:20])
        attach = ""
        if can:
            attach = ("<form class='mini' method='POST' action='/annotate' style='display:inline' "
                      "title='every box on these pages joins this article (page furniture left out; at most 30 pages)'>"
                      + hidden(act="attach_pages")
                      + " · attach pages <input type='number' name='from_page' min='1' style='width:54px'> to "
                      "<input type='number' name='to_page' min='1' style='width:54px'> "
                      "<button>Attach</button></form>")
        pjump = (f"<div class='pgjump'>whole issue, {len(allpages)} pages · "
                 f"go to page <input id='pgjump' type='number' min='1' "
                 f"max='{allpages[-1] if allpages else 1}'> "
                 f"<button onclick='return pgjump()'>Go</button>" + attach
                 + (f" · this article: {artlinks}" if artlinks else "")
                 + "<br><span class='muted'>solid = this record: "
                 "<span style='color:var(--accent2);font-weight:700'>body text</span>, "
                 "<span style='color:var(--accent);font-weight:700'>title</span>, "
                 "<span style='color:var(--green2);font-weight:700'>author</span>, "
                 "<span style='color:var(--purple2);font-weight:700'>chapter info</span>, "
                 "<span style='color:var(--warn);font-weight:700'>paratext</span> — the same colours as the id chips on "
                 "the cards; the label stands in the margin beside its box · long dash = other records · "
                 "dotted = not story text / furniture · amber = unsorted or unassigned · click "
                 "any box not in this record to include it</span></div>")
        inclpanel = (
            "<div id='inclpanel' class='inclpanel' style='display:none'>"
            "<div class='ch'><span class='idchip other' id='ip_id'></span>"
            "<span class='muted' id='ip_info'></span>"
            "<span style='margin-left:auto'><a href='#' id='ip_close'>"
            "close</a></span></div>"
            "<div class='cardtext' id='ip_snip'></div>"
            "<div style='padding:7px 10px'>"
            + ("<button class='go' id='ip_add'>Add to this article</button> "
               if can else "")
            + "<a id='ip_openowner' href='#' style='display:none'>open its "
            "article</a>"
            + (("<div id='ip_addsel_row' style='display:none;margin-top:6px'>"
                "<button class='go' id='ip_addsel'>Add all "
                "<span id='ip_addsel_n'>0</span> chosen boxes</button>"
                "</div>"
                "<div style='margin-top:6px' class='muted'>"
                "or claim this box and everything after it, through page "
                "<input id='ip_thru' size='3' style='width:44px'> "
                "<button class='go' id='ip_range'>Claim range</button>"
                "<br>(reading order; page furniture is left out)"
                "</div>") if can else "")
            + "</div></div>"
            + ("<div id='selbar' class='selbar' style='display:none'>"
               "<span id='sb_n'>0</span> boxes chosen · "
               "<button class='go' id='sb_add'>Add them all to this "
               "article</button> "
               "<button class='go' id='sb_new'>Make a NEW record from them</button> "
               "<button id='sb_clear'>Clear choice</button></div>"
               "<div id='cardbar' class='selbar cardbar' style='display:none'>"
               "<span id='cb_n'>0</span> segments chosen — give them a role: "
               + "".join(f"<button class='cbr' data-role='{r}' title='key {k}'>{l}<sup>{k}</sup></button>" for k, r, l in
                         (("0", "", "Body text"), ("1", "title", "Title"), ("2", "subtitle", "Subtitle"), ("3", "author", "Author"), ("4", "chapter_number", "Ch. no."),
                          ("5", "chapter_title", "Ch. title"), ("6", "section", "Section"), ("7", "teaser", "Teaser"), ("8", "synopsis", "Synopsis"), ("9", "note", "Note")))
               + " · <button class='go' id='cb_new'>NEW record from them</button> "
               "<button class='go' id='cb_out'>Non-article (loose boxes)</button> "
               "<button id='cb_clear'>Clear (Esc)</button>"
               "<div class='fine' style='margin-top:4px'>Choose: tick the boxes; Shift-click a box to tick the range from the last tick; click a card's role chip to tick "
               "every card of that role (Shift: on that page only); Space ticks the card under the mouse. Keys 0–9 give the role to the chosen cards, or to the card under the mouse.</div></div>"
               if can else ""))
        script = ("<script>"
                  + WB_JS.replace("__ISSUE__", iid).replace("__AID__", aid)
                  .replace("__BASELINE__", doc.get("_assembly_sha256", ""))
                  .replace("__CAN__", "true" if can else "false")
                  .replace("__FIRSTPG__", str(firstpg))
                  + "</script>")
        body = (howto(
            "THIS PAGE IS THE REPAIR BENCH for one article. Left: every "
            "page of the whole issue, each box labeled (12A = page 12, "
            "first box in reading order). Solid boxes belong to THIS "
            "article; long dashes = another article's; dotted = page "
            "furniture; amber = not assigned to anything. Right: this "
            "article's segments in three sections — TITLE &amp; SUBTITLE "
            "(red), AUTHOR (green), BODY TEXT (black). "
            "TO PULL IN A MISSING PIECE: click its box on a scan — click "
            "several to choose several — then press 'add' on the dark bar "
            "that appears, or use 'claim range' in the corner panel to "
            "take everything through page N in one go. "
            "TO FIX THE ORDER: drag body cards, or use a card's position "
            "number menu. TO FIX WRONG TEXT: double-click the card's "
            "text. TO NAME THE ARTICLE: press title / subtitle / author "
            "on the segment that shows those words as printed (chapter "
            "no. / chapter title mark chapter headings without removing "
            "them from the text). A segment that is not story text at "
            "all: 'not story text'. A segment that belongs to a "
            "different story: 'this segment belongs in'. A whole record "
            "that is really a piece of this one: 'pull it into this "
            "article' at the bottom. A STORY THE MACHINE NEVER STARTED: "
            "click its boxes on the scans, then 'make a NEW record from "
            "them'. TO TAKE SEGMENTS OUT: tick their boxes on the cards, "
            "then 'take them out' (they wait as one loose record) or 'move "
            "them to a NEW record'. TO ATTACH WHOLE PAGES: 'attach pages N "
            "to M' at the top of the scans. 'section' marks a subheading "
            "inside a piece (a letter's title in a readers' column). The "
            "record's advertisement class and the work an announcement "
            "quotes are under 'record facts'. Clicking a segment's id "
            "shows its box on the scan. The page remembers where you were "
            "after every action. When everything is right, press 'mark as "
            "verified'. Every action is recorded under your name; the "
            "machine's output is never overwritten, so nothing you do "
            "can destroy anything. Full walkthrough: the guide page in "
            "the top menu.")
            + f"<h1>{esc(art.get('title') or '(untitled)')}</h1>"
            + (f"<p class='subtitleline'>{esc(art['subtitle'])}</p>"
               if art.get("subtitle") else "")
            + (f"<p>by {esc(EX.display_author(art['author']))}"
               + (f" <span class='muted' style='font-size:12px'>(stored as printed: {esc(art['author'])}"
                  + (f"; the page prints '{esc(art['author_as_printed'])}'" if art.get("author_as_printed") else "")
                  + (f"; from the {esc(art['author_source'])}" if art.get("author_source") else "") + ")</span>")
               + (f"<br><span class='muted' style='font-size:12.5px'>credit line: {esc(art['author_credit'])}</span>"
                  if art.get("author_credit") else "")
               + "</p>" if art.get("author") else "")
            + (f"<p class='muted' style='font-size:12.5px'>title from the {esc(art['title_source'])}"
               + (f"; the page prints '{esc(art['title_as_printed'])}'" if art.get("title_as_printed") else "") + "</p>"
               if art.get("title_source") else "")
            + f"<p class='muted'>{meta}</p>"
            + facts_html
            + f"<p>{stline}</p>" + automation_html(art) + guestnote + metaform
            + "<div class='wb'><div class='wbleft'>" + pjump + left + "</div>"
            + "<div class='wbright'>" + sections
            + (("<h2>On these pages, assigned elsewhere</h2>" + oth)
               if oth else "")
            + (f"<p>{mergeform}</p>" if mergeform else "")
            + textblock
            + "</div></div>" + inclpanel + script)
        return self._page(art.get("title") or aid, body,
                          path=f"/article/{aid}")


    def activity_page(self):
        events = all_ann_events()
        logins = login_events()
        events = events + logins                      # log-in times beside the actions (Heejin, 2026-09-04)
        events.sort(key=lambda e: e.get("ts", ""), reverse=True)
        n_arch = sum(1 for e in events if e.get("_archive"))
        n_login = len(logins)

        def art_cell(e):
            aid = esc(e.get("article_id", ""))
            if e.get("action") == "login":
                return "<span class='muted'>logged in</span>"
            if e.get("_archive"):
                return (f"{aid} <span class='muted' style='font-size:12px'>on the archived assembly "
                        f"({esc(e['_archive'])})</span>")
            return f"<a href='/article/{aid}'>{aid}</a>"
        rows = "".join(
            f"<tr{' style=' + chr(39) + 'background:var(--surface2)' + chr(39) if e.get('_archive') else (' style=' + chr(39) + 'background:var(--okbg)' + chr(39) if e.get('action') == 'login' else '')}>"
            f"<td class='muted'>{esc(e.get('ts', ''))}</td>"
            f"<td>{esc(display_name(e.get('user', '?')))}</td>"
            f"<td>{esc(e.get('action', ''))}</td>"
            f"<td>{art_cell(e)}</td>"
            f"<td class='muted'>{esc(str(e.get('frag') or e.get('into_id') or e.get('to_id') or ''))}</td></tr>"
            for e in events[:600])
        per_user = {}
        last_login = {}
        for e in events:
            u = e.get("user", "?")
            if e.get("action") == "login":
                last_login.setdefault(u, e.get("ts", ""))
                continue
            pu = per_user.setdefault(u, [0, 0])
            pu[1 if e.get("_archive") else 0] += 1
        who = "; ".join(f"{esc(display_name(u))} {a + b:,}" + (f" (of which {b:,} on the archived assembly)" if b else "")
                        + (f", last logged in {esc(last_login[u])}" if last_login.get(u) else "")
                        for u, (a, b) in sorted(per_user.items(), key=lambda t: -(t[1][0] + t[1][1])))
        body = (howto(
            "The complete annotation record, newest first: who verified or "
            "changed which article, when, and how. The machine output is "
            "never edited in place, so the original and every human action "
            "are both preserved. Rows on a shaded background were made on "
            "an assembly that has since been replaced (the switch of 2 "
            "September 2026 archived the model's assembly and every action "
            "on it; those actions remain the yardstick on the assembly page "
            "and are counted here as work done, but their article ids name "
            "records of the archived assembly, so they do not open on the "
            "workbench).")
            + f"<h1>Annotation activity ({len(events) - n_login:,} actions"
            + (f", of which {n_arch:,} on the archived assembly" if n_arch else "")
            + (f"; {n_login:,} log-ins, on the green rows, since 4 September 2026" if n_login else "") + ")</h1>"
            + (f"<p class='muted'>By annotator: {who}.</p>" if per_user else "")
            + ("<table><tr><th>When</th><th>Who</th><th>Action</th>"
               "<th>Article</th><th>Detail</th></tr>" + rows + "</table>"
               + (f"<p class='muted'>First {min(600, len(events))} of {len(events):,}.</p>" if len(events) > 600 else "")
               if events else
               "<div class='empty'>No annotations yet. Corrections and "
               "verifications made on article pages appear here.</div>"))
        return self._page("Activity", body, path="/activity")


    def guide_page(self):
        body = """<h1>Welcome — what this site is, and what to do here</h1>
<p>This site is where a small team turns scanned pulp fiction magazines
(1890&ndash;1955, from the Internet Archive) into a clean, citable text
collection. A computer pipeline has already read the scans and taken a
first pass at cutting each magazine issue into its printed pieces:
stories, poems, features, letters pages, even advertisements. The
computer's first pass makes mistakes &mdash; most often it breaks one
story into several records at chapter headings. The human work on this
site is putting those pieces back together correctly and marking each
finished article verified. Every verified article also teaches
us how to make the automatic step better.</p>
<p>The navigation has two halves. EXPLORE is the reading side: an
<a href='/overview'>overview</a> of charts, lists of
<a href='/authors'>authors</a>, <a href='/magazines'>magazines</a>,
<a href='/issues'>issues</a>, <a href='/stories'>records</a> and
<a href='/pairs'>story pairs</a>, the <a href='/reuse'>text-reuse
results</a>, the archive's <a href='/collection'>collection</a> and the
<a href='/corpus'>corpus</a> with its <a href='/datasheet'>datasheet</a>,
and the <a href='/method'>method</a>; every page links one
layer down until you reach the scan and the raw record. The overview can
be sliced by decade, genre or magazine, lists come a hundred rows a page,
and only complete issues (assembled into records by the machine) appear
on that side. WORKROOM is the working side: the
<a href='/articles'>workbench</a> where articles are repaired, the
<a href='/reuse/validate'>paraphrase review</a> and the
<a href='/reuse/cases'>cases</a>, the
<a href='/reuse/progress'>progress</a> page with every issue at every step
of the process, and the timing, activity and feedback pages. Feedback is
sent from any page and stays there; you can edit your own entries later,
and the project lead marks them done.</p>

<h2>The words we use</h2>
<p>An issue is one magazine (for example Astounding, January
1930). A box is one region the computer found on a scanned page
&mdash; a column of text, a title, a picture, a page number. Every box
has an id like 12A: page 12, first box in reading order. A
segment is a box's text as one movable card. An article
(or record) is our goal: one printed unit &mdash; one story, one poem,
one advertisement &mdash; built from its segments in the right order.
Page furniture is printing that belongs to the page, not the
story: running heads, page numbers. Unsorted means the computer
could not place it &mdash; nothing is ever thrown away.</p>

<h2>Two ways to be here</h2>
<p>With the shared passcode you are a guest: you can read
everything &mdash; every scan, every article, every stage of the
cleaned text &mdash; but change nothing. With an annotator
account (sign up on the login page; the project lead approves new
accounts) you can repair and verify articles, and everything you do is
recorded under your name. You cannot break anything: the computer's
original output is never overwritten, and every human action is one
line in a permanent log, so any state can be recovered.</p>

<h2>Your first repair, in five steps</h2>
<p>1. Open <a href='/articles'>articles</a>, pick an issue, and choose
a story that is not yet verified &mdash; the list shows each record's
status. Stories broken at chapter headings look like several short
records on neighboring pages with heading-like titles.</p>
<p>2. On the article's page, read the right-hand cards top to bottom
against the scans on the left. The scans open at the story's first
page; the strip above them jumps to any page.</p>
<p>3. Pull in what is missing. Click each box on the scans that
belongs to this story but is not solid-edged yet &mdash; click several;
they turn gold &mdash; then press add them all to this article
on the dark bar. For a long stretch, use claim range in the
corner panel: it takes one box and everything after it through the
page number you give. If a whole record is really just a piece of this
story (a chapter mistaken for an article), use pull it into this
article at the bottom of the page instead.</p>
<p>4. Tidy up. Drag body cards (or use their position menus) until the
reading order is right. Press title / subtitle /
author on the segments that show those words as printed
&mdash; that fills the article's name fields. Mark chapter headings
with chapter no. / chapter title (they stay in the text,
just labeled), and a subheading inside a piece (a letter's title in a
readers' column) with section. Expel anything that is not story
text. Double-click a card's text to fix reading errors.</p>
<p>4b. Three shortcuts added on 3 September 2026. A story the machine
never started: click its boxes on the scans (several pages if need
be), then press make a NEW record from them on the dark bar.
Segments that do not belong here: tick the boxes on their cards, then
take them out (they wait as one loose record, findable on the
articles list) or move them to a NEW record. A story that runs
over many pages: attach pages N to M at the top of the scans
takes every box on those pages in one go. Advertisements carry a
class (house_next_issue, house_self, house_sibling, house_form, trade,
classified) and an advertiser, and a house announcement that quotes a
story is marked contains a verbatim excerpt so that the quoted
text stays out of the reuse inventory; all of these are under record
facts at the top of the page and can be corrected there.</p>
<p>4c. The house conventions (settled on 4 September 2026 so that
everyone's records match). Every box on a scan is, at the top level,
part of the <em>contents page</em>, of an <em>article</em> (a piece
the contents page lists) or of a <em>non-article</em> (anything it does
not list: advertising, the publisher's own notices, loose matter); the
workbench says which above the cards. The second level is the type:
story (a serial instalment is a story with its part number in the
record facts), poem, feature, letters, house (the publisher's own
matter: next-issue announcements, story excerpts, coupons and ballots,
subscription appeals, the masthead), ad (an outside advertiser), toc,
other. The third level, for a story, is the role of each box: Title
(press it on every setting of the title), Subtitle (a kicker or a type
label such as "A Complete Novelette", or "Part Two"), Author (the
by-line, "Conducted by" included), Body text (no role), Chapter info
(chapter no., chapter title, section), and Paratext — editorial text
about the story that is never story text: the <em>teaser</em> (the
blurb), the <em>synopsis</em> (the recap printed on a later
instalment; the machine marks it, you correct it) and a <em>note</em>
(the credit line "Author of …", "Illustrated by …", a tail line such
as "Watch for the next story"). Any button replaces the current role
in one step; tick several cards and give them one role from the bar at
the foot. <em>Page furniture stays outside the record</em>: running
heads, page numbers, printer's marks and the captions under
illustrations are not story text and are not pulled in; "Text in
picture" marks words the scan read inside a drawing. Inside a story a
display line that is not a chapter head has no role (the author's own
typography stays in the text); Section is for the headings of a
department. The machine follows these rules itself, and a record you
have verified is never changed by a later machine run.</p>
<p>5. When the article reads correctly from start to finish, press
mark as verified. Done &mdash; the record now carries your name
and the time, and verify, then next unverified takes you
straight to the next one.</p>

<h2>Two more jobs: paraphrase review and cases</h2>
<p>6. <a href='/reuse/validate'>Paraphrase review</a> (protocol 3.2):
the detector that looks for rewritten passages needs readers to tell it
where the line runs. Each item shows two passages from stories of
different issues; press 1 if the second is a rewritten or copied
version of the first (or both share a rewritten passage), 2 if the two
merely treat the same subject or share stock phrasing, 3 if unsure, and
leave a note when it helps. You do not see the machine's numbers until
you have judged, on purpose. Two readers judge the same items; the
calibration page shows how every setting fares against the readers and
which one is chosen.</p>
<p>7. <a href='/reuse/cases'>Cases</a> (protocol 4.2): when a cluster
or a pair of stories looks extensive, unexpected, or historically
suggestive, press mark as a case on its page and say why; the case
carries its notes in order until it is written up or dropped.</p>

<h2>What the other pages are for</h2>
<p><a href='/collection'>collection</a>: the archive's collection and
the sample drawn from it &mdash; who uploaded what and when, the OCR
engines behind the archive's own text, the sample by decade, genre,
magazine and publisher. <a href='/corpus'>corpus</a>: the story-level
corpus and the parallel corpus of advertisements and paratexts, with
downloads. <a href='/datasheet'>datasheet</a>: the corpus documented in
the datasheet form, generated from the survey and the counts.
<a href='/issues'>issues</a>: every complete issue in the explorer
(built for the whole corpus: paged, with filters); the workroom's own
list of the ten pilot issues with their processing stages is
<a href='/workroom/issues'>workroom/issues</a>. Each issue opens
page by page with the scan next to the text at every cleaning stage.
<a href='/articles'>articles</a>: every printed unit found so far,
searchable by title and author. <a href='/method'>method</a>: exactly
how the pipeline works, kept in step with the code.
<a href='/timing'>timing</a>: how long each step takes and what the
full collection would cost. <a href='/activity'>activity</a>: the
complete log of who did what, newest first.
<a href='/feedback'>feedback</a>: tell us what is confusing or broken
&mdash; every page also has a feedback box at the bottom, and comments
land in the project log with a link back to the page they were written
on.</p>

<p class='muted'>Stuck, or unsure whether a change is right? Leave a
feedback note on the exact page &mdash; that is the fastest way to get
an answer that everyone else benefits from too.</p>"""
        return self._page("Guide", body, path="/guide")

    def method_page(self):
        def read(rel):
            p = os.path.join(ROOT, rel)
            return open(p, encoding="utf-8").read() if os.path.exists(p) else f"({rel} missing)"
        toc = ("<p class='method-toc muted'>Sections: <a href='#corpus'>1 corpus construction</a>"
               "<a href='#reuse'>2 text reuse (protocol and implementation)</a>"
               "<a href='#params'>3 parameters in force</a><a href='#dict'>4 data dictionary</a>"
               "<a href='#files'>5 result files on this server</a><a href='#decisions'>6 decisions</a></p>")
        body = (howto(
            "The full method in one place. Part 1 is the corpus-building method as implemented "
            "(rendered from METHOD.md in the repository, so text and code move together). Part 2 "
            "quotes the Registered Report protocol word for word, step by step, and states after "
            "each step what this site's pipeline does for it. Parts 3–5 are generated from the "
            "result files on this server, so they always describe the numbers you see. Comment "
            "through the feedback box; the method is revised from feedback before the protocol "
            "is frozen.")
            + "<h1>Method</h1>" + toc
            + "<h1 id='corpus' style='font-size:22px;margin-top:26px'>1. Corpus construction</h1>"
            + md_to_html(read("METHOD.md"))
            + "<h1 id='reuse' style='font-size:22px;margin-top:26px'>2. Text reuse</h1>"
            + md_to_html(read(os.path.join("docs", "method-reuse.md")))
            + "<h1 id='params' style='font-size:22px;margin-top:26px'>3. Parameters in force</h1>"
            + EX.params_html()
            + "<h1 id='dict' style='font-size:22px;margin-top:26px'>4. Data dictionary</h1>"
            + EX.data_dictionary_html()
            + "<h1 id='files' style='font-size:22px;margin-top:26px'>5. Result files on this server</h1>"
            + EX.files_html()
            + "<h1 id='decisions' style='font-size:22px;margin-top:26px'>6. Decisions</h1>"
            + md_to_html(read(os.path.join("docs", "decisions.md"))))
        return self._page("Method", body, path="/method")

    def timing_page(self):
        t = timings()
        agg = {}
        for r in t:
            a = agg.setdefault(r["stage"], {"sec": 0.0, "pages": 0, "runs": 0})
            a["sec"] += r.get("seconds", 0) or 0
            a["pages"] += r.get("pages") or 0
            a["runs"] += 1
        FULL_PAGES = 1_700_000  # ~15k unique issues x ~112 pages, stated assumption
        rows = ""
        for s in sorted(agg):
            a = agg[s]
            spp = a["sec"] / a["pages"] if a["pages"] else None
            proj = (spp * FULL_PAGES / 3600) if spp else None
            rows += (f"<tr><td>{esc(s)}</td><td class='num'>{a['runs']}</td>"
                     f"<td class='num'>{a['pages']}</td>"
                     f"<td class='num'>{round(a['sec'],1)}</td>"
                     f"<td class='num'>{round(spp,2) if spp else '—'}</td>"
                     f"<td class='num'>{round(proj) if proj else '—'}</td></tr>")
        body = (howto(
            "Every pipeline run writes one timing row per issue; this table "
            "sums them by stage. The last column projects to a full corpus of "
            "1.7 million pages (about 15,000 unique issues at 112 pages each — "
            "an assumption, stated here so it can be argued with) on the same "
            "hardware, single process. It answers the pilot's second "
            "question: is the method affordable at full scale?")
            + "<h1>Timing</h1>"
            + ("<table><tr><th>Stage</th><th>Runs</th><th>Pages</th>"
               "<th>Seconds</th><th>Sec/page</th>"
               "<th>Full corpus, hours (projected)</th></tr>" + rows + "</table>"
               if rows else
               "<div class='empty'>0 timing rows — no stage has run yet.</div>"))
        return self._page("Timing", body, path="/timing")

    def feedback_page(self):
        admin = is_admin(self.user)
        items = feedback_items()
        mine = [it for it in items if feedback_owner(it, self.user)]
        shown = items if admin else mine
        rows = []
        for it in reversed(shown):
            own = admin or feedback_owner(it, self.user)
            hist = ""
            if it.get("history"):
                hist = ("<details><summary class='muted'>earlier wording "
                        f"({len(it['history'])})</summary>" + "".join(
                            f"<div class='muted' style='font-size:12.5px;margin:4px 0'>{esc(h.get('ts', ''))} · "
                            f"{esc(display_name(h.get('user') or '?'))}: {esc(h.get('comment', ''))}</div>"
                            for h in it["history"]) + "</details>")
            editor = ""
            if own:
                editor = (f"<details><summary class='muted'>edit</summary>"
                          f"<form method='POST' action='/feedback/edit'>"
                          f"<input type='hidden' name='id' value='{esc(it['id'])}'>"
                          f"<textarea name='comment' style='width:100%;height:90px;font-family:inherit;font-size:13.5px'>"
                          f"{esc(it.get('comment', ''))}</textarea>"
                          f"<p><button>Save</button></p></form></details>")
            done = ""
            if admin:
                done = (f"<form method='POST' action='/feedback/done' class='mini'>"
                        f"<input type='hidden' name='id' value='{esc(it['id'])}'>"
                        f"<input type='hidden' name='done' value='{0 if it.get('done') else 1}'>"
                        f"<button>{'reopen' if it.get('done') else 'mark done'}</button></form>")
            elif it.get("done"):
                done = "<span class='chip stV'>done</span>"
            rows.append(
                f"<tr{' style=opacity:.6' if it.get('done') else ''}><td class='muted'>{esc(it['ts'])}"
                + (f"<br><span style='font-size:11.5px'>edited {esc(it['edited'])}</span>" if it.get("edited") else "")
                + f"</td><td>{esc(it.get('name') or 'anonymous')}</td>"
                f"<td><a href='{esc(it.get('path', '/'))}'>{esc(it.get('path', '/'))}</a></td>"
                f"<td>{esc(it.get('comment', ''))}{hist}{editor}</td>"
                f"<td>{('done' if it.get('done') else 'open') if admin else ''}{done}</td></tr>")
        who = ("every entry, from everyone, with edit and done controls (you are an admin)" if admin
               else "your own entries; you can edit them, and an admin can mark them done")
        body = (howto(
            "Feedback written into the boxes at the bottom of the pages, newest first, each "
            f"linked to the page it was written on. You see {who}. Edits keep the earlier "
            "wording inside the entry. This list drives revisions during development.")
            + f"<h1>Feedback ({len(shown)}{'' if admin else ' of yours'})</h1>"
            + (f"<p class='muted'>{sum(1 for it in items if not it.get('done'))} open, "
               f"{sum(1 for it in items if it.get('done'))} done, {len(items)} in all.</p>" if admin else "")
            + ("<table><tr><th>When</th><th>Who</th><th>Page</th><th>Comment</th><th>State</th></tr>"
               + "".join(rows) + "</table>" if rows else
               "<div class='empty'>Nothing here yet. Every members page has a feedback box at the bottom.</div>"))
        return self._page("Feedback", body, path="/feedback")


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8092)
    ap.add_argument("--host", default="127.0.0.1")
    args = ap.parse_args()
    srv = ThreadingHTTPServer((args.host, args.port), H)
    print(f"pulp site v{APP_VERSION} on http://{args.host}:{args.port}")
    srv.serve_forever()


if __name__ == "__main__":
    main()
