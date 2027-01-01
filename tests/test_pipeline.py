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
from scripts.sources import extract, nomination_pages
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
          href="/2026_45_62_couples.png"></a><span class="honor-card-index">NO.3</span>
          <div class="winner_name"><span class="alt-name-text">A</span><span class="alt-alias">Alias A</span>
          &amp; <span class="alt-name-text">B</span><span class="alt-alias">Alias B</span></div>
          <div class="honor-card-work">W</div><div class="honor-card-honor-key">Prize</div></article>"""
        rows = extract(BeautifulSoup(html, "html.parser"), "/gallery")
        self.assertEqual(rows, [["NO.3/0", ["A", "Alias A"], "W", "45", "2026"],
                                ["NO.3/1", ["B", "Alias B"], "W", "62", "2026"]])
        plain = html.replace('<span class="alt-name-text">A</span><span class="alt-alias">Alias A</span>', 'A').replace('<span class="alt-name-text">B</span><span class="alt-alias">Alias B</span>', 'B')
        self.assertEqual([r[1] for r in extract(BeautifulSoup(plain, "html.parser"), "/gallery")],
                         [["A"], ["B"]])
        with self.assertRaises(ValueError):
            extract(BeautifulSoup(html.replace("_62", ""), "html.parser"), "/gallery")

    def test_gallery_alias_identity(self):
        def fixture(main, alias, work):
            return BeautifulSoup(f"""<article class="gallery-hall-card">
                <a data-lightbox="2026" href="/2026_477_winner.png"></a>
                <span class="honor-card-index">NO.1</span>
                <div class="winner_name"><span class="alt-name-text">{main}</span>{alias}</div>
                <div class="honor-card-work">{work}</div>
                <div class="honor-card-honor-key">Prize</div><span>Decorative text</span>
                </article>""", "html.parser")
        from scripts.match import roster
        original = [extract(fixture(main, "", work), "/gallery")[0] for main, work in
                    [("理查一世", "Fate系列"), ("リチャード1世", "Fateシリーズ")]]
        updated = [extract(fixture(main, '<span class="alt-alias">Saber</span>', work), "/gallery")[0]
                   for main, work in [("理查一世", "Fate系列"), ("リチャード1世", "Fateシリーズ")]]
        before, _ = roster({"/gallery": [original]})
        after, _ = roster({"/gallery": [updated]})
        self.assertEqual(before.keys(), after.keys())
        self.assertIn("saber", next(iter(after.values()))["names"])

    def test_nomination_avatar_column(self):
        html = """<table><tr><th>Rank</th><th>Avatar</th><th>Name</th><th>Series</th><th>Ballots</th></tr>
          <tr><td class="col-rank">-</td><td class="col-avatar"><img src="/avatar/main/3089.png"></td>
          <td class="col-name">One</td><td class="col-series">Work</td><td class="col-ballots">Auto</td></tr></table>"""
        path = "/statistics/2026/nomination_period/x"
        expected = [["0/1/-/Auto", ["One"], "Work", "", ""]]
        self.assertEqual(extract(BeautifulSoup(html, "html.parser"), path), expected)
        no_avatar = html.replace('<td class="col-avatar"><img src="/avatar/main/3089.png"></td>', "")
        self.assertEqual(extract(BeautifulSoup(no_avatar, "html.parser"), path), expected)

    def test_nomination_navigation_across_leagues(self):
        base = "/statistics/2026/nomination_period/"
        calls = []
        menus = {"default": ["other", "nova summer split"],
                 "other": ["default", "nova summer split", "athlete exhibition"],
                 "nova summer split": ["other", "nova spring split", "stella"],
                 "nova spring split": ["nova summer split", "stella"],
                 "stella": ["default"], "athlete exhibition": ["other"]}
        def fetch(path, lang):
            calls.append((path, lang))
            links = "".join(f'<a href="{base}{x}">{x}</a>' for x in menus[path[len(base):]])
            links += '<a href="/statistics/2026/sapphire/default">Results</a>'
            return BeautifulSoup(links, "html.parser")
        rows = nomination_pages(base + "default", fetch)
        self.assertEqual(set(rows), {base + k for k in menus if k != "default"})
        self.assertEqual(len(calls), len(menus))
        self.assertTrue(all(not r for r in rows.values()))

    def test_couple_nomination_members(self):
        def fixture(a, b):
            return BeautifulSoup(f"""<table><tr>
              <td class="col-rank">1</td><td class="col-avatar">
              <img class="nom-chara-avatar" src="/avatar/main/45.png">
              <img class="nom-chara-avatar" src="/avatar/main/62.png"></td>
              <td class="col-name">{a}<span class="nom-cp-amp">&amp;</span>{b}</td>
              <td class="col-series">Work</td><td class="col-ballots">12</td>
              </tr></table>""", "html.parser")
        from scripts.match import roster
        path = "/statistics/2026/nomination_period/couples"
        cn, jp = [extract(fixture(a, b), path) for a, b in [("甲", "乙"), ("A", "B")]]
        self.assertEqual(len(cn), 1)
        self.assertEqual(cn[0][1:4], [["甲", "乙"], "Work", "45_62"])
        people, teams = roster({path: list(zip(cn, jp))})
        self.assertEqual(set(people), {identity("i", "A", "Work", "甲", "Work"),
                                      identity("i", "B", "Work", "乙", "Work")})
        self.assertFalse(teams)
        self.assertTrue(all(not any(a.startswith("asset-") for a in p["aliases"])
                            for p in people.values()))
        bad = fixture("A", "B")
        for img in bad.select("img"):
            img.decompose()
        self.assertEqual(extract(bad, path)[0][3], "")
        bad.select_one(".nom-cp-amp").decompose()
        with self.assertRaises(ValueError):
            extract(bad, path)

    def test_official_rename_keeps_canonical_identity(self):
        from scripts.match import roster, carry_renamed
        p = "/statistics/2026/stage/1"
        def pair(cn, jp, w, asset):
            return [["1", [cn], "Work", asset, ""], ["1", [jp], w, asset, ""]]
        original = pair("甲", "A", "Original work", "45")
        current = pair("甲", "A", "Corrected work", "45")
        old = identity("i", "A", "Original work", "甲", "Work")
        new = identity("i", "A", "Corrected work", "甲", "Work")
        asset = identity("asset", "45")
        shared = identity("label", "甲", "Work")
        old_label = identity("label", "A", "Original work")
        new_label = identity("label", "A", "Corrected work")
        prior = {"lookup": {asset: [old], shared: [old], old_label: [old]}}
        people, _ = carry_renamed(*roster({p: [current]}), prior)
        self.assertEqual(set(people), {old})
        self.assertTrue({asset, shared, old_label, new_label} <= people[old]["aliases"])
        for candidate, existing in [
            (pair("乙", "B", "New work", "45"), prior),
            (pair("甲", "A", "Corrected work", ""), prior),
            (current, {"lookup": {asset: [old, "other"], shared: [old]}}),
            (current, {"lookup": {asset: [old], shared: [old, "other"]}}),
        ]:
            before, _ = roster({p: [candidate]})
            unchanged, _ = carry_renamed(*roster({p: [candidate]}), existing)
            self.assertEqual(before.keys(), unchanged.keys())
        # The ordinary candidate/reconciliation pipeline must retain the same
        # Bangumi assignment and historical key across an online/offline rebuild.
        with tempfile.TemporaryDirectory() as temp, patch("scripts.update.CACHE", Path(temp)):
            pages = {"/gallery": [member("Winner", "1")], p: [original]}
            works = {"1": ["Work", "Original work", "Corrected work"],
                     "2": ["Test"]}
            chars = {"16237": [["甲", "A"], ["1"]], "7": [["Winner"], ["2"]]}
            before = build(pages, works, chars, "a", {}, [], 2026)
            pages[p] = [current]
            after = build(pages, works, chars, "a", before["mapping"], [], 2026)
            index = after["mapping"]
            self.assertEqual(index["forward"][old]["id"], 16237)
            self.assertNotIn(new, index["forward"])
            self.assertEqual(index["lookup"][new_label], [old])
            self.assertEqual(index["lookup"][old_label], [old])
            self.assertEqual(index["seasons"], before["mapping"]["seasons"])
            self.assertEqual(build(pages, works, chars, "a", index, [], 2026), after)

    def test_ambiguous_alias(self):
        alias = identity("label", "AA", "B")
        self.assertNotEqual(alias, identity("label", "A", "AB"))
        self.assertEqual(len(resolve({"forward": {}, "lookup": {alias: ["1", "2"]}},
                                     "label", ["AA", "B"])), 2)
