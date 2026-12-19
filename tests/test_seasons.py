import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from bs4 import BeautifulSoup

from scripts.history import guard
from scripts.match import identity
from scripts.sources import season
from scripts.update import build, encode, update


def pair(name, asset, prize=False):
    row = ["NO.1/0" if prize else "1", [name], "Game", asset, "2026" if prize else ""]
    return [row, row]


def pages(year, *names):
    return {"/gallery": [pair("Winner", "9", True)],
            f"/statistics/{year}/stage/1": [pair(n, str(ord(n[0]))) for n in names]}


def key(n):
    return identity("i", n, "Game", n, "Game")


class Seasons(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for attr in ("CACHE", "DATA"):
            p = patch("scripts.update." + attr, self.root)
            p.start()
            self.addCleanup(p.stop)
        self.works = {"1": ["Game"]}
        self.chars = {str(i): [[n], ["1"]] for i, n in enumerate(["Winner", "Ada", "Bob", "Cat"], 1)}
        self.overrides = [dict(key=key("Bob"), id=3, subject=1, reason="reviewed")]
        self.first = pages(2026, "Ada", "Bob", "Unknown")

    def test_navigation(self):
        def home(rule, stats):
            return BeautifulSoup(f'<a href="/rules/{rule}/charter"></a>' +
                                 "".join(f'<a href="/statistics/{n}/preliminaries/default"></a>'
                                         for n in stats), "html.parser")
        self.assertEqual(season(home(2027, [2026, 2027])), 2027)
        for bad in (home(2027, [2026]), home(2027, [])):
            with self.assertRaises(ValueError):
                season(bad)

    def test_two_switches_and_return(self):
        def run(year, source, prev, digest="a", changes=None):
            return build(source, self.works, self.chars, digest, prev.get("mapping", {}),
                         self.overrides if changes is None else changes, year,
                         prev.get("unmatched", {}).get("entries", {}))
        old = run(2026, self.first, {})
        short = pages(2027, "Cat")
        new = run(2027, short, old)
        m = new["mapping"]
        self.assertEqual(m["seasons"]["2026"], sorted(map(key, ("Ada", "Bob", "Unknown"))))
        self.assertEqual(m["seasons"]["2027"], [key("Cat")])
        self.assertEqual(m["reverse"]["2"], [key("Ada")])
        self.assertEqual(m["forward"][key("Bob")]["method"], "manual")
        self.assertEqual(m["lookup"][identity("asset", "65")], [key("Ada")])
        self.assertIn(key("Unknown"), new["unmatched"]["entries"])
        self.assertEqual(new["stats"]["groups"]["current"], {"auto": 1})
        self.assertEqual(run(2027, short, new), new)
        with self.assertRaises(ValueError):
            run(2027, short, new, changes=[])
        with self.assertRaises(ValueError):
            run(2027, pages(2027, "Alias"), new)
        with self.assertRaises(ValueError):
            run(2027, pages(2027, "Cat", "Alias"), new)
        returned = run(2028, pages(2028, "Ada"), new)
        self.assertEqual(len(returned["mapping"]["seasons"]), 3)
        self.assertEqual(returned["mapping"]["reverse"]["2"], [key("Ada")])
        del self.chars["2"]
        conflict = run(2028, pages(2028, "Cat"), new, "b")
        self.assertEqual(conflict["mapping"]["quarantine"], {key("Ada"): 2})

    def test_guards(self):
        old = {"season": 2026, "pageSizes": guard(2026, self.first, {}), "pages": 2}
        guard(2027, pages(2027, "Cat"), old)
        for y, data in [(2025, pages(2025, "Ada")), (2028, pages(2028, "Ada")),
                        (2026, pages(2026, "Bob")), (2027, pages(2027)),
                        (2026, pages(2027, "Bob")), (2027, {"/gallery": []})]:
            with self.assertRaises(ValueError):
                guard(y, data, old)

    def test_weekly_cold_warm_new_and_new_archive(self):
        def put(name, doc):
            (self.root / name).write_text(encode(doc), "utf8")
        put("overrides.json", self.overrides)
        put("season-2026.json", self.first)
        meta = dict(name="dump-a.zip", digest="sha256:a")
        with patch("scripts.update.collect", return_value=2026), patch("scripts.update.latest", return_value=meta), \
                patch("scripts.update.archive", side_effect=lambda x: (Path(x["name"]), x["digest"][7:])) as download, \
                patch("scripts.update.catalog", return_value=(self.works, self.chars)):
            update()
            before = (self.root / "manifest.json").read_bytes()
            put("evidence.json", {})
            update()
            self.assertEqual(download.call_count, 1)
            self.assertEqual(before, (self.root / "manifest.json").read_bytes())
            put("season-2026.json", pages(2026, "Ada", "Bob", "Unknown", "Cat"))
            update()
            self.assertEqual(download.call_count, 2)
            meta.update(name="dump-b.zip", digest="sha256:b")
            self.chars["6"] = self.chars.pop("2")
            update()
            self.assertEqual(download.call_count, 3)
            data = json.loads((self.root / "mapping.json").read_bytes())
            self.assertEqual(data["quarantine"], {key("Ada"): 2})
            self.assertEqual(data["reverse"]["4"], [key("Cat")])
            before = (self.root / "manifest.json").read_bytes()
            put("season-2026.json", self.first)
            with self.assertRaises(ValueError):
                update()
            self.assertEqual(before, (self.root / "manifest.json").read_bytes())
            put("mapping.json", {})
            with self.assertRaisesRegex(ValueError, "damaged"):
                update()
