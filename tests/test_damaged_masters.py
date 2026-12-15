"""Masters that are not what the imaging took them for (15 December 2026): a raw zip with a viewer's thumbnails in a
hidden folder; Comic Book RAR files damaged at the archive itself, imaged with the lost pages written blank when —
and only as — config/damaged_masters.json declares them; a 7z under the name .cbr; an item imaged anew as a whole."""
import io
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pipeline"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))

IMG = {"working_height_px": 400, "thumb_height_px": 60, "jpeg_quality": 80}


def _jpg(shade, size=(300, 440)):
    from PIL import Image
    b = io.BytesIO()
    Image.new("RGB", size, (shade, shade, shade)).save(b, "JPEG")
    return b.getvalue()


def _img_settings():
    import s01c_fetch as F
    return F.settings()["images"]


def test_page_leaf_leaves_out_hidden_folders():
    import s01c_fetch as F
    assert F.page_leaf("AASW1922-11-04/aasw19221104792.png") and F.page_leaf("AASW1922-11-04/aasw19221104001.tif")
    assert not F.page_leaf("AASW1922-11-04/.xvpics/aasw19221104792.png") and not F.page_leaf("__MACOSX/Issue/._p1.jpg")
    assert not F.page_leaf("Issue/Thumbs.db") and not F.page_leaf("Issue/") and F.page_leaf("Spaceway 1954-02 v1n2 UK ed/Spaceway 1954-02p000a.jpg")


def _fake_unpack(files, clean):
    def unpack(path, into, tolerant=False):
        if not clean and not tolerant:
            raise RuntimeError("no tool could unpack the RAR: unrar exit 3")
        for name, data in files.items():
            p = os.path.join(into, *name.split("/"))
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "wb") as f:
                f.write(data)
        return "fake", clean
    return unpack


def _dirs(tmp_path):
    pages, thumbs = tmp_path / "pages", tmp_path / "thumbs"
    pages.mkdir(exist_ok=True); thumbs.mkdir(exist_ok=True)
    return str(pages), str(thumbs)


def test_a_declared_loss_is_written_blank_in_its_place(tmp_path, monkeypatch):
    import s01c_fetch as F
    from PIL import Image
    # as Spaceway of February 1954: p003 is in the archive and damaged, p004 and p005 are past the cut and not there
    files = {"S/Sp001.jpg": _jpg(40), "S/Sp002.jpg": _jpg(80), "S/Sp003.jpg": _jpg(120)[:900], "S/Sp006.jpg": _jpg(200), "S/Sp000a.jpg": _jpg(20)}
    monkeypatch.setattr(F, "_extract_rar", _fake_unpack(files, clean=False))
    pages, thumbs = _dirs(tmp_path)
    lost = []
    declared = {"lost": ["S/Sp003.jpg", "S/Sp004.jpg", "S/Sp005.jpg"]}
    n, sizes = F._image_from_archive("m.cbr", "rar", pages, thumbs, _img_settings(), declared=declared, lost_out=lost)
    assert n == 7 and len(sizes) == 4 and [x["page"] for x in lost] == [4, 5, 6] and [x["name"][-9:] for x in lost] == ["Sp003.jpg", "Sp004.jpg", "Sp005.jpg"]
    shade = [Image.open(os.path.join(pages, f"page_{k:04d}.jpg")).convert("L").getpixel((5, 5)) for k in range(1, 8)]
    assert shade[0] < 40 and shade[1] < 60 and shade[2] < 100 and shade[3] > 250 and shade[4] > 250 and shade[5] > 250 and 180 < shade[6] < 220, shade
    assert Image.open(os.path.join(pages, "page_0004.jpg")).size == Image.open(os.path.join(pages, "page_0001.jpg")).size
    assert sorted(os.listdir(thumbs)) == sorted(os.listdir(pages)) and not os.path.exists(os.path.join(pages, "_unpack"))


def test_damage_other_than_declared_stops_the_imaging(tmp_path, monkeypatch):
    import s01c_fetch as F
    files = {"S/p1.jpg": _jpg(40), "S/p2.jpg": _jpg(80)[:700], "S/p3.jpg": _jpg(120)}
    monkeypatch.setattr(F, "_extract_rar", _fake_unpack(files, clean=False))
    pages, thumbs = _dirs(tmp_path)
    with pytest.raises(RuntimeError, match="no tool could unpack"):          # not declared at all: as before
        F._image_from_archive("m.cbr", "rar", pages, thumbs, _img_settings())
    with pytest.raises(RuntimeError, match="damaged and not declared \\['S/p2.jpg'\\]"):
        F._image_from_archive("m.cbr", "rar", pages, thumbs, _img_settings(), declared={"lost": ["S/p4.jpg"]})
    with pytest.raises(RuntimeError, match="declared and intact \\['S/p3.jpg'\\]"):
        F._image_from_archive("m.cbr", "rar", pages, thumbs, _img_settings(), declared={"lost": ["S/p2.jpg", "S/p3.jpg"]})
    assert not [n for n in os.listdir(pages) if n.endswith(".jpg")]              # nothing was written


def test_a_clean_archive_is_imaged_as_before(tmp_path, monkeypatch):
    import s01c_fetch as F
    files = {"I/page 10.jpg": _jpg(200), "I/page 2.jpg": _jpg(100), "I/page 1.jpg": _jpg(50), "I/.xvpics/page 1.jpg": _jpg(5, (41, 60)), "I/notes.txt": b"x"}
    monkeypatch.setattr(F, "_extract_rar", _fake_unpack(files, clean=True))
    pages, thumbs = _dirs(tmp_path)
    lost = []
    n, sizes = F._image_from_archive("m.cbr", "rar", pages, thumbs, _img_settings(), lost_out=lost)
    assert n == 3 and len(sizes) == 3 and lost == []


def test_image_issue_checks_the_declaration_against_the_master(tmp_path, monkeypatch):
    import hashlib
    import s01c_fetch as F
    root = str(tmp_path)
    os.makedirs(os.path.join(root, "config")); os.makedirs(os.path.join(root, "data", "masters", "x_1"))
    master = os.path.join(root, "data", "masters", "x_1", "X.cbr")
    with open(master, "wb") as f:
        f.write(b"Rar!\x1a\x07\x00" + b"0" * 100)
    files = {"p1.jpg": _jpg(40), "p2.jpg": _jpg(80)}
    monkeypatch.setattr(F, "_extract_rar", _fake_unpack(files, clean=False))
    md5 = hashlib.md5(open(master, "rb").read()).hexdigest()

    def declare(m):
        json.dump({"masters": {"x_1": {"md5": m, "lost": ["p3.jpg"], "note": "cut off at the archive"}}}, open(os.path.join(root, "config", "damaged_masters.json"), "w"))
    declare("0" * 32)
    with pytest.raises(RuntimeError, match="another md5"):
        F.image_issue("x_1", root=root)
    declare(md5)
    rec = F.image_issue("x_1", root=root)
    assert rec["pages"] == 3 and rec["lost_pages"] == [{"page": 3, "name": "p3.jpg", "lost": True}], rec
    assert F.damaged_master("x_1", root)["note"] and F.damaged_master("y", root) is None


def test_a_7z_under_the_name_cbr_is_unpacked_with_libarchive(tmp_path):
    libarchive = pytest.importorskip("libarchive")
    import s01c_fetch as F
    path = str(tmp_path / "A.cbr")
    try:
        with libarchive.file_writer(path, "7zip") as w:
            for name, shade in (("A/p000.jpg", 30), ("A/p000a.jpg", 90), ("A/p001.jpg", 150)):
                data = _jpg(shade)
                w.add_file_from_memory(name, len(data), data)
    except Exception as e:                                   # a libarchive built without the 7zip writer
        pytest.skip(f"cannot write a 7z here: {e}")
    assert F.archive_kind(path) == "7z"
    into = tmp_path / "out"
    into.mkdir()
    tool, clean = F._extract_rar(path, str(into))
    assert clean and sorted(os.listdir(into / "A")) == ["p000.jpg", "p000a.jpg", "p001.jpg"], tool
    pages, thumbs = _dirs(tmp_path)
    n, _sizes = F._image_from_archive(path, "rar", pages, thumbs, _img_settings())
    assert n == 3
    # cut short, a 7z cannot be read at all (its directory is at the end): not unpacked, and tolerance does not invent pages
    cut = str(tmp_path / "B.cbr")
    with open(path, "rb") as f, open(cut, "wb") as g:
        whole = f.read()
        g.write(whole[:len(whole) // 2])
    into2 = tmp_path / "out2"
    into2.mkdir()
    with pytest.raises(RuntimeError, match="no tool could unpack"):
        F._extract_rar(cut, str(into2), tolerant=True)


def test_an_item_imaged_anew_as_a_whole(tmp_path):
    import reread_issues as R
    root = str(tmp_path)

    def put(rel, obj):
        p = os.path.join(root, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            f.write(obj if isinstance(obj, str) else json.dumps(obj))

    def lay(iid, n, empties=(), small=()):
        for k in range(1, n + 1):
            put(f"data/layout/{iid}/page_{k:04d}.json", {"page": k, "width": 41.0 if k in small else 1480.0, "height": 60.0 if k in small else 2200.0,
                                                        "regions": [] if k in empties else [{"label": "Text", "text": "x" * 300}]})
            put(f"data/text/{iid}/routeA/page_{k:04d}.txt", "" if k in empties else "x" * 400)
    put("config/corpus_issues.json", {"issues": [{"id": "argosy", "magazine": "M", "cover_date": "1922-11"}, {"id": "never", "magazine": "M", "cover_date": "1934-11"}]})
    # the Argosy case: six thumbnails taken for pages before the six pages
    lay("argosy", 12, empties=set(range(1, 7)), small=set(range(1, 7)))
    for k in range(1, 13):
        put(f"data/pages/argosy/page_{k:04d}.jpg", "jpg"); put(f"data/thumbs/argosy/page_{k:04d}.jpg", "jpg")
    put("data/text/argosy/rules_routeA/page_0012.txt", "old")
    put("data/corpus/state/argosy.json", {"id": "argosy", "stages": {"downloaded": {}, "imaged": {"pages": 12}, "read": {"ts": "2026-10-15T10:00:00", "seconds": 9},
                                                                    "cleaned": {}, "lemmatized": {}, "assembled": {"records": 30}}, "errors": []})
    put("data/corpus/state/never.json", {"id": "never", "stages": {"downloaded": {}}, "errors": [{"stage": "imaged", "fail": True}]})
    todo, refused = R.selection(root, ids=["argosy", "never"])
    assert [m["id"] for m in todo] == ["argosy"] and dict(refused) == {"never": "no page images on disk"}
    todo, refused = R.selection(root, ids=["argosy", "never"], need_pages=False)
    assert [m["id"] for m in todo] == ["argosy", "never"] and not refused

    def imager(pages, lost=()):
        def f(iid):
            for k in range(1, pages + 1):
                put(f"data/pages/{iid}/page_{k:04d}.jpg", "new"); put(f"data/thumbs/{iid}/page_{k:04d}.jpg", "new")
            return {"pages": pages, **({"lost_pages": [{"page": k, "name": f"p{k}", "lost": True} for k in lost]} if lost else {})}
        return f

    def reader(n, empties=()):
        return lambda iid: lay(iid, n, empties=set(empties))

    def post(iid, meta):
        p = os.path.join(root, "data", "corpus", "state", f"{iid}.json")
        st = json.load(open(p))
        assert "assembled" not in st["stages"]
        st["stages"]["assembled"] = {"records": 20, "story_records": 5}
        json.dump(st, open(p, "w"))
        return iid, "assembled", None
    r = R.reread(root, todo[0], "http://x/v1", runner=reader(6), post=post, image_anew=True, imager=imager(6))
    assert r["result"] == "read and assembled" and r["imaging"]["pages_before"] == 12 and r["imaging"]["pages"] == 6 and r["before"]["empty"] == 6 and r["after"]["empty"] == 0, r
    assert sorted(os.listdir(os.path.join(root, "data/pages/argosy"))) == [f"page_{k:04d}.jpg" for k in range(1, 7)]
    assert sorted(os.listdir(os.path.join(root, "data/layout/argosy"))) == [f"page_{k:04d}.json" for k in range(1, 7)]
    assert not os.path.exists(os.path.join(root, "data/text/argosy/rules_routeA"))                  # the old cleaned text is not left over the new pages
    before = os.path.join(root, R.WORK, "argosy", "before")
    whole = [d for d in os.listdir(before) if d.startswith("whole-")]
    assert len(whole) == 1 and sorted(os.listdir(os.path.join(before, whole[0]))) == ["layout", "pages", "text", "thumbs"]
    assert len(os.listdir(os.path.join(before, whole[0], "pages"))) == 12 and open(os.path.join(before, whole[0], "text", "rules_routeA", "page_0012.txt")).read() == "old"
    assert "imaged anew: pages 12 -> 6" in R.line(r)
    # an item never imaged: nothing to move, three pages lost at the archive
    r = R.reread(root, todo[1], "http://x/v1", runner=reader(8, empties={3, 4, 5}), post=post, image_anew=True, imager=imager(8, lost=(3, 4, 5)))
    assert r["result"] == "read and assembled" and r["imaging"] == {"pages_before": 0, "moved": [], "pages": 8, "lost_pages": [3, 4, 5]} and r["after"]["pages"] == 8, r
    assert "lost at the archive, written blank: pages [3, 4, 5]" in R.line(r)

    # an imaging that fails puts back what was moved
    def failing(iid):
        put(f"data/pages/{iid}/page_0001.jpg", "half")
        raise RuntimeError("the archive did not answer")
    r = R.reread(root, todo[0], "http://x/v1", runner=reader(6), post=post, image_anew=True, imager=failing)
    assert r["result"].startswith("imaging failed: RuntimeError: the archive did not answer")
    assert len(os.listdir(os.path.join(root, "data/pages/argosy"))) == 6 and open(os.path.join(root, "data/pages/argosy/page_0001.jpg")).read() == "new"
