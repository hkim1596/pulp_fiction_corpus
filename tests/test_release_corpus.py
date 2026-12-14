import os
import sys
from collections import Counter

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import release_corpus as R


def test_selftest():
    assert R.selftest()


def test_author_norm_cuts_the_credit_and_keeps_unknown_unknown():
    assert R.author_norm('FRANCIS GOTT Author of "Which Sammy," etc') == "francis gott"
    assert R.author_norm("H. BEDFORD- JONES") == "h bedford jones"
    assert R.author_norm("THE EDITOR") is None and R.author_norm(None) is None and R.author_norm("Illustrated by WILLER") is None


def test_ocr_quality_is_the_share_of_dictionary_words():
    wl = {"the", "old", "house"}
    assert R.ocr_quality("The old hxuse, the OLD house!", wl) == round(5 / 6, 4)
    assert R.ocr_quality("1934 — 25¢", wl) is None


def test_contents_inside_needs_an_entry_no_record_accounts_for():
    rec = {"title": "A Bedtime Story", "pages": [167, 168, 169, 170]}
    toc = [{"title": "A Bedtime Story", "type": "feature", "scan": 167}, {"title": "FLIGHT FROM FARISHA", "type": "story", "scan": 168, "confidence": 0.35},
           {"title": "NAZI DIAMOND (Short)", "type": "story", "scan": 204}]
    assert [e["title"] for e in R.contents_inside(rec, [], toc)] == ["FLIGHT FROM FARISHA"]
    other = {"title": "Flight from Farisha", "pages": [168, 169]}
    assert R.contents_inside(rec, [other], toc) == []                       # the listed story has its own record
    assert R.contents_inside({"title": "x", "pages": [168]}, [], toc) == []  # a record of one page holds nothing inside


def test_variants_lists_one_letter_apart_only():
    v = R.variants(Counter({"talbot mundy": 9, "talbot mundv": 1, "talbot munday": 2, "harold lamb": 5}))
    assert ("talbot mundy", 9, "talbot mundv", 1) in v and ("talbot mundy", 9, "talbot munday", 2) in v
    assert not any("harold lamb" in (a, b) for a, _, b, _ in v)


def test_label_is_a_candidate_or_a_version(monkeypatch, capsys):
    import pytest
    monkeypatch.setattr(sys, "argv", ["release_corpus.py", "--label", "final"])
    with pytest.raises(SystemExit) as e:
        R.main()
    assert "1.0rc-YYYY-MM-DD" in str(e.value)


def test_degrees_are_cut_and_misreadings_proposed_only_inside_a_word():
    assert R.author_norm("David H. Keller, M.D.") == "david h keller" and R.author_norm("T. O'Conor Sloane, Ph.D.") == "t o conor sloane"
    assert R.author_norm("M. D.") is None                                    # nothing but a degree names no one
    assert R.mergeable("edmond hamilton", "edmond hamelton") and R.mergeable("l sprague de camp", "l sprague decamp")
    assert not R.mergeable("john a thompson", "john h thompson") and not R.mergeable("robert e howard", "robert b howard")
    assert not R.mergeable("robert casey", "robert carse") and R.one_edit("hamelton", "hamilton") and R.one_edit("murrray", "murray") and not R.one_edit("casey", "carse")
    c = Counter({"hugo gernsback": 133, "hugo gernsbach": 1, "poul anderson": 101, "paul anderson": 5, "willy ley": 149, "willy lev": 1,
                 "nat schachner": 53, "nat schacner": 1, "nat schechner": 1})
    assert R.merges(c) == {"hugo gernsbach": "hugo gernsback", "nat schacner": "nat schachner", "nat schechner": "nat schachner"}


def test_ocr_coverage_statuses():
    import ocr_coverage as G
    assert G.selftest()
    assert G.classify(148, 147, 147, 0.001) == "recognition_failed" and G.classify(148, 12, 9, 0.9) == "recognition_incomplete"
    assert G.classify(148, 3, 1, 0.3) == "low_text_yield" and G.classify(148, 3, 2, None) == "complete" and G.classify(4, 4, 4, None) == "complete"


def test_joint_bylines_and_the_reviewed_table(tmp_path):
    import json
    assert R.authors_norm("H. Bedford-Jones and L. B. Williams") == ["h bedford jones", "l b williams"]
    assert R.authors_norm("Cloak and Dagger") == ["cloak and dagger"]              # not two names: one key, as before
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "author_table.json").write_text(json.dumps({"merges": {"a b cdef": "a b cdeg", "a b cdeg": "a b cdeh", "x": "x"}, "rejected": [["p q", "r s"]]}))
    m, refused = R.author_table(str(tmp_path))
    assert m == {"a b cdef": "a b cdeh", "a b cdeg": "a b cdeh"} and refused == {("p q", "r s")}
    assert R.author_table(str(tmp_path / "nothing")) == ({}, set())


def test_reread_issues_selftest():
    import reread_issues as RR
    assert RR.selftest()


def test_an_empty_reading_is_refused(tmp_path, monkeypatch):
    import json
    import pytest
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pipeline"))
    import s02_layout_ocr as S2
    monkeypatch.setattr(S2, "ROOT", str(tmp_path))

    def layout(iid, n, empties):
        d = tmp_path / "data" / "layout" / iid
        d.mkdir(parents=True)
        for k in range(1, n + 1):
            (d / f"page_{k:04d}.json").write_text(json.dumps({"page": k, "regions": [] if k in empties else [{"label": "Text", "text": "x" * 300}]}))
    layout("empty", 148, set(range(2, 149)))
    layout("plates", 148, {3, 4, 77, 148})
    layout("card", 4, {1, 2, 3, 4})
    with pytest.raises(RuntimeError, match="empty reading: the server returned no region for 147 of 148 pages"):
        S2.refuse_empty_reading("empty")
    assert S2.refuse_empty_reading("plates") == (148, 4) and S2.refuse_empty_reading("card") == (4, 4)
