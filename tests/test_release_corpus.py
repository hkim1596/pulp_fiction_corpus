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
