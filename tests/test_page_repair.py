"""The repair of single black page images (15 December 2026): leaves taken out of a master by range requests, and a
reading of named pages that leaves every other page as it is."""
import io
import json
import os
import sys
import zipfile

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pipeline"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
sys.path.insert(0, os.path.dirname(__file__))


def _master(leaves=6):
    """A master as the archive has them: a zip of JP2 leaves, here palettised bitonal ones."""
    from test_release_corpus import _palettised_jp2
    leaf = _palettised_jp2([0, 255])[0]
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as z:
        for k in range(leaves):
            z.writestr(f"m_jp2/m_{k:04d}.jp2", leaf)
    return buf.getvalue()


def test_range_file_reads_what_is_asked_and_no_more():
    import s01c_fetch as F
    data = bytes(range(256)) * 4000                       # about one megabyte
    asked = []

    def fetch(start, end):
        asked.append((start, end))
        return data[start:end + 1]
    rf = F.RangeFile("http://x/m.zip", fetch=fetch, size=len(data), block=4096)
    rf.seek(-10, 2)
    assert rf.read() == data[-10:] and rf.tell() == len(data)
    rf.seek(5000)
    assert rf.read(9000) == data[5000:14000] and rf.requests == 4 and all(e - s < 4096 for s, e in asked)
    rf.seek(5000)
    assert rf.read(10) == data[5000:5010] and rf.requests == 4         # from the cache


def test_single_leaves_are_imaged_from_the_master_on_the_archive(tmp_path, monkeypatch):
    from PIL import features
    if not features.check_codec("jpg_2000"):
        pytest.skip("this Pillow has no JPEG 2000 codec")
    import s01c_fetch as F
    import ocr_coverage as G
    master = _master(40)
    pages, thumbs = tmp_path / "pages", tmp_path / "thumbs"
    pages.mkdir(); thumbs.mkdir()
    monkeypatch.setattr(F, "issue_dirs", lambda iid: {"pages": str(pages), "thumbs": str(thumbs)})
    state = {"stages": {"downloaded": {"src": "jp2", "ia_identifier": "an item", "files": {"master": {"name": "m_jp2.zip", "bytes": len(master)}}}, "imaged": {"pages": 40}}}
    monkeypatch.setattr(F, "load_state", lambda iid: state)
    seen = {}

    def opener(url):
        seen["url"] = url
        seen["rf"] = F.RangeFile(url, fetch=lambda s, e: master[s:e + 1], size=len(master), block=256)
        return seen["rf"]
    rec = F.image_pages_remote("x", [2, 5], opener=opener)
    assert seen["url"] == "https://archive.org/download/an%20item/m_jp2.zip" and rec["pages"] == 2
    assert sorted(os.listdir(pages)) == ["page_0002.jpg", "page_0005.jpg"] == sorted(os.listdir(thumbs))
    assert not G.is_black(str(pages / "page_0002.jpg")) and rec["fetched_bytes"] < len(master)        # two leaves, not the master
    state["stages"]["imaged"]["pages"] = 7
    with pytest.raises(RuntimeError, match="holds 40 leaves, the issue has 7 pages"):
        F.image_pages_remote("x", [2], opener=opener)
    state["stages"]["imaged"]["pages"] = 40
    with pytest.raises(RuntimeError, match="no leaf for page 99"):
        F.image_pages_remote("x", [99], opener=opener)
    state["stages"]["downloaded"]["files"]["master"]["bytes"] = 5
    with pytest.raises(RuntimeError, match="the state file records 5"):
        F.image_pages_remote("x", [2], opener=opener)


def test_named_pages_are_read_and_the_others_left(tmp_path, monkeypatch):
    import s02_layout_ocr as S2
    monkeypatch.setattr(S2, "ROOT", str(tmp_path))
    monkeypatch.setattr(S2, "surya_bin", lambda name: "surya_ocr")
    iid = "x_1930"
    for sub in ("pages", "layout", os.path.join("text", iid, "routeA")):
        os.makedirs(tmp_path / "data" / (os.path.join(sub, iid) if sub in ("pages", "layout") else sub))
    for k in (1, 2, 3):
        (tmp_path / "data" / "pages" / iid / f"page_{k:04d}.jpg").write_bytes(b"jpg%d" % k)
        (tmp_path / "data" / "layout" / iid / f"page_{k:04d}.json").write_text(json.dumps({"page": k, "regions": [] if k == 2 else [{"text": "old", "order": 0}]}))
        (tmp_path / "data" / "text" / iid / "routeA" / f"page_{k:04d}.txt").write_text("" if k == 2 else "old")
    given = {}

    def fake_surya(pages_dir, work_dir):
        given["images"] = sorted(os.listdir(pages_dir))
        os.makedirs(os.path.join(work_dir, "ocr", "in"))
        with open(os.path.join(work_dir, "ocr", "in", "results.json"), "w") as f:
            json.dump({"page_0002": [{"image_bbox": [0, 0, 100, 200], "blocks": [{"label": "Text", "bbox": [1, 2, 3, 4], "html": "<p>new text</p>", "confidence": 0.9}]}]}, f)
    monkeypatch.setattr(S2, "run_surya", fake_surya)
    assert S2.read_pages(iid, [2]) == {2: 1} and given["images"] == ["page_0002.jpg"]
    new = json.loads((tmp_path / "data" / "layout" / iid / "page_0002.json").read_text())
    assert new["regions"][0]["text"] == "new text" and new["source_image"] == "page_0002.jpg"
    assert (tmp_path / "data" / "text" / iid / "routeA" / "page_0002.txt").read_text().strip() == "new text"
    assert json.loads((tmp_path / "data" / "layout" / iid / "page_0001.json").read_text())["regions"][0]["text"] == "old"     # untouched
    assert not (tmp_path / "data" / "work_surya" / iid).exists()
    monkeypatch.setattr(S2, "run_surya", lambda pages_dir, work_dir: (os.makedirs(os.path.join(work_dir, "ocr")), open(os.path.join(work_dir, "ocr", "results.json"), "w").write("{}")))
    with pytest.raises(RuntimeError, match="incomplete OCR reading of the pages: missing \\[3\\]"):
        S2.read_pages(iid, [3])
    assert json.loads((tmp_path / "data" / "layout" / iid / "page_0003.json").read_text())["regions"][0]["text"] == "old"     # a failed reading writes nothing
    with pytest.raises(RuntimeError, match="no page image for pages \\[9\\]"):
        S2.read_pages(iid, [9])


def test_the_first_request_is_tried_again_on_a_server_error(monkeypatch):
    import urllib.error
    import urllib.request
    import s01c_fetch as F
    calls = []

    class Resp:
        status = 206
        headers = {"Content-Range": "bytes 0-0/1000"}

        def geturl(self):
            return "http://node/m.zip"

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def urlopen(req, timeout=0):
        calls.append(req.full_url)
        if len(calls) < 3:
            raise urllib.error.HTTPError(req.full_url, 500, "Internal Server Error", {}, None)
        return Resp()
    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(F.RangeFile, "PROBE_WAITS", (0, 0, 0))
    rf = F.RangeFile("http://archive/m.zip")
    assert rf.size == 1000 and rf.url == "http://node/m.zip" and len(calls) == 3
    # a 404 is not a server error: not tried again; and a server error that stays is raised after the last try
    calls.clear()

    def gone(req, timeout=0):
        calls.append(1)
        raise urllib.error.HTTPError(req.full_url, 404, "Not Found", {}, None)
    monkeypatch.setattr(urllib.request, "urlopen", gone)
    with pytest.raises(urllib.error.HTTPError):
        F.RangeFile("http://archive/m.zip")
    assert len(calls) == 1
    calls.clear()

    def down(req, timeout=0):
        calls.append(1)
        raise urllib.error.HTTPError(req.full_url, 503, "Service Unavailable", {}, None)
    monkeypatch.setattr(urllib.request, "urlopen", down)
    with pytest.raises(urllib.error.HTTPError):
        F.RangeFile("http://archive/m.zip")
    assert len(calls) == 4
