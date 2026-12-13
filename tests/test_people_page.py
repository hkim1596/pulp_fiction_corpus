"""The people page (site v0.29.0, 4 November 2026): the three co-principal investigators in the order of
config/people.json (Tenen, Kim, Kang), side by side in one row, each with their lines and links; a missing file renders a note, not an
error; the page is in the Explore row and is served before the passcode.
"""
import json
import os
import sys
import tempfile
from pathlib import Path
import unittest

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "webapp")]
import people_pages as PP

ROOT = Path(__file__).resolve().parents[1]


def _esc(s):
    import html
    return html.escape(str(s), quote=True)


class PeoplePage(unittest.TestCase):
    def setUp(self):
        PP.bind({"ROOT": str(ROOT), "esc": _esc})

    def test_repository_file_renders_in_order(self):
        html = PP.people_html()
        names = ["Dennis Yi Tenen", "Heejin Kim", "Sujin Kang"]
        pos = [html.index(n) for n in names]
        self.assertEqual(pos, sorted(pos), "the order of config/people.json is kept")
        self.assertIn("Co-principal investigators", html)
        self.assertIn("Narrative Intelligence Lab", html)
        self.assertIn("https://dennistenen.com/about/", html)
        self.assertIn("https://www.digihumeng.org", html)
        self.assertIn("Kyungpook Institute of Humanities and Social Sciences", html)
        self.assertIn("mailto:kangsujin@knu.ac.kr", html)      # e-mail lines (4 November, evening)
        self.assertIn("mailto:hkim1596@knu.ac.kr", html)
        self.assertIn("mailto:dt2406@columbia.edu", html)
        self.assertEqual(html.count("Columbia University"), 1)
        self.assertEqual(html.count("Kyungpook National University"), 2)
        self.assertIn("<a href=", html)
        self.assertIn("class='people'", html)                # one row of three
        self.assertNotIn("Research lead", html)              # no role lines

    def test_investigator_profile_and_contact(self):
        link = "<a href='https://www.digihumeng.org/heejinkim'>Heejin Kim</a>"
        for page in (PP.cards_html(), PP.people_html()):
            self.assertIn(f"<h3>{link}</h3>", page)
            self.assertIn("<h3><a href='https://sujinkang.com/'>Sujin Kang</a></h3>", page)
            self.assertIn("mailto:kangsujin@knu.ac.kr", page)
            self.assertIn("https://english.knu.ac.kr", page)
        contact = PP.contact_html("hkim1596@knu.ac.kr")
        self.assertIn(link, contact)
        self.assertIn("mailto:hkim1596@knu.ac.kr", contact)
        self.assertNotIn("Heejin Kim", PP.contact_html("other@example.org"))

    def test_missing_file_is_a_note(self):
        with tempfile.TemporaryDirectory() as d:
            html = PP.people_html(root=d)
            self.assertIn("missing or empty", html)

    def test_escaping_and_optional_fields(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "config"))
            json.dump({"groups": [{"heading": "A & B", "note": "n", "people": [{"name": "X <y>", "lines": ["l"]}]}]},
                      open(os.path.join(d, "config", "people.json"), "w"))
            html = PP.people_html(root=d)
            self.assertIn("A &amp; B", html)
            self.assertIn("X &lt;y&gt;", html)
            self.assertNotIn("<p>", html.split("X &lt;y&gt;")[1])             # no links → no link line

    def test_landing_cards(self):
        html = PP.cards_html()
        self.assertIn("class='people'", html)
        self.assertEqual(html.count("class='card pad'"), 3)
        src = (ROOT / "webapp" / "app.py").read_text(encoding="utf-8")
        self.assertIn("{PP.cards_html()}", src)                   # the landing page's People block
        self.assertNotIn("<h3>Contact</h3>", src)
        self.assertNotIn("annotator account you repair", src)      # the landing copy of 5 November
        self.assertIn("What the team does here", src)
        self.assertIn(".people .card div,.people .card p,.people .card a{font-size:14px", PP.PEOPLE_CSS)

    def test_nav_and_public_route(self):
        src = (ROOT / "webapp" / "app.py").read_text(encoding="utf-8")
        self.assertIn('("/people", "People")', src)
        self.assertEqual(src.count("<body>{CENTER_BAR}"), 3)
        self.assertIn('href="https://www.digihumeng.org/">Digital Humanities Engineering Center ↗</a>', src)
        self.assertGreaterEqual(src.count("<a class='home' href='/people'>People</a>"), 3)   # the landing page, the outside frame, the page frame before the passcode
        before = src.index('if path == "/people"')
        self.assertLess(before, src.index('if not self._member():\n            return self._redirect("/login")'))


if __name__ == "__main__":
    unittest.main()
