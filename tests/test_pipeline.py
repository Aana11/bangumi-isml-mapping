import json
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from bs4 import BeautifulSoup

from scripts.match import identity
from scripts.query import resolve
from scripts.sources import extract
from scripts.update import build


def member(name, number):
    seat = ["NO.1/" + number, [name], "Test", number, "2026"]
    return [seat, seat]


class Pipeline(unittest.TestCase):
    def test_increment_and_quarantine(self):
        with tempfile.TemporaryDirectory() as temp, patch("scripts.update.CACHE", Path(temp)):
            p = {"/gallery": [member("One", "1")]}
            w = {"1": ["Test"]}
            c = {"5": [["One"], ["1"]], "6": [["Two"], ["1"]]}
            m = build(p, w, c, "a", {}, [])["mapping"]
            key = next(iter(m["forward"]))
            p["/gallery"].append(member("Two", "2"))
            log = StringIO()
            with redirect_stdout(log):
                m = build(p, w, c, "a", m, [])["mapping"]
            self.assertIn("Evaluated 1 reused 1", log.getvalue())
            self.assertEqual([x["id"] for x in resolve(m, "team", ["1"])], [5, 6])
            self.assertEqual(resolve(m, "label", ["One", "Test"]), resolve(m, "bgm", ["5"]))
            self.assertEqual(resolve(m, "asset", ["1"])[0]["key"], key)
            c["7"] = c.pop("5")
            for _ in range(2):
                m = build(p, w, c, "b", m, [])["mapping"]
                self.assertEqual(m["quarantine"], {key: 5})
                self.assertNotIn("5", m["reverse"])
            override = [{"key": key, "id": 7, "subject": 1, "reason": "review"}]
            m = build(p, w, c, "b", m, override)["mapping"]
            self.assertEqual(m["forward"][key], {"id": 7, "method": "manual"})
            with self.assertRaises(ValueError):
                build(p, w, c, "b", m, [])
            with self.assertRaises(ValueError):
                build({"/gallery": []}, w, c, "b", m, override)

    def test_member_split(self):
        html = """<article class="gallery-hall-card"><a data-lightbox="2026"
          href="/2026_45_62_couples.png">NO.3</a><div>A &amp; B</div><div>W</div><div>Prize</div></article>"""
        rows = extract(BeautifulSoup(html, "html.parser"), "/gallery")
        self.assertEqual([r[3] for r in rows], ["45", "62"])
        with self.assertRaises(ValueError):
            extract(BeautifulSoup(html.replace("_62", ""), "html.parser"), "/gallery")

    def test_ambiguous_alias(self):
        alias = identity("label", "AA", "B")
        self.assertNotEqual(alias, identity("label", "A", "AB"))
        self.assertEqual(len(resolve({"forward": {}, "lookup": {alias: ["1", "2"]}},
                                     "label", ["AA", "B"])), 2)
