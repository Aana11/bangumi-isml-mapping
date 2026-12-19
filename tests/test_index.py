import hashlib
import json
from pathlib import Path
import re
import unittest

from scripts.match import candidates, decide, identity
from scripts.update import validate_overrides


class Tests(unittest.TestCase):
    def test_index(self):
        data = Path("data")
        manifest = json.loads((data / "manifest.json").read_bytes())
        self.assertEqual(set(manifest["files"]), {"mapping.json", "stats.json", "unmatched.json"})
        for name, digest in manifest["files"].items():
            self.assertEqual(hashlib.sha256((data / name).read_bytes()).hexdigest(), digest)
        m = json.loads((data / "mapping.json").read_bytes())
        stats = json.loads((data / "stats.json").read_bytes())
        missing = json.loads((data / "unmatched.json").read_bytes())["entries"]
        self.assertEqual(set(m), {"schema", "forward", "reverse", "lookup", "teams", "quarantine", "checks", "seasons"})
        self.assertEqual(m["schema"], 1)
        keys = set(m["forward"]) | set(missing)
        self.assertFalse(set(missing) & set(m["forward"]))
        self.assertEqual(len(keys), sum(stats["groups"]["all"].values()))
        self.assertEqual(set(m["reverse"]), {str(v["id"]) for v in m["forward"].values()})
        self.assertEqual(len(m["reverse"]), stats["distinctBangumi"])
        self.assertTrue(set(m["checks"]) <= keys)
        self.assertTrue(all(re.fullmatch("[0-9a-f]{64}", v) for v in m["checks"].values()))
        for y, members in m["seasons"].items():
            self.assertEqual(members, sorted(set(members)))
            self.assertTrue(set(members) <= keys)
        self.assertEqual(len(m["seasons"][str(stats["season"])]), sum(stats["groups"]["current"].values()))
        for k in keys:
            self.assertRegex(k, "^i-[a-f0-9]{32}$")
        for group in ["teams", "lookup"]:
            for alias, members in m[group].items():
                self.assertRegex(alias, "^(label|asset|team)-[a-f0-9]{32}$")
                self.assertTrue(members and set(members) <= keys)
        for cid, members in m["reverse"].items():
            for key in members:
                self.assertEqual(m["forward"][key]["id"], int(cid))
        for key, item in m["forward"].items():
            self.assertIn(key, m["reverse"][str(item["id"])])
            self.assertIn(item["method"], ["auto", "manual"])
            self.assertEqual(set(item), {"id", "method"})
        for value in missing.values():
            self.assertIn(value["reason"], ["name", "work", "ambiguous", "conflict", "blocked"])
            self.assertLessEqual(set(value), {"reason", "previous"})

    def test_collision_and_series(self):
        p = {"a": {"names": {"sora"}, "titles": {"project"}}}
        c = {"1": [["Sky／Sora"], ["1"]], "2": [["Sora"], ["2"]]}
        w = {"1": ["劇場版 Project 2"], "2": ["Other"]}
        _, ids, hits = next(candidates(p, w, c))
        self.assertEqual(decide(ids, hits, None, None), (1, "auto"))
        w["2"] = ["Project"]
        _, ids, hits = next(candidates(p, w, c))
        self.assertEqual(decide(ids, hits, None, None), (None, "ambiguous"))

    def test_stability(self):
        self.assertEqual(identity("label", "A Ｂ", "Game!"), identity("label", "ab", "game"))
        self.assertEqual(decide([], {"2": []}, {"id": 1, "method": "auto"}, None), (1, "conflict"))
        self.assertEqual(decide([], {}, None, {"id": None}), (None, "blocked"))
        self.assertEqual(decide([], {}, None, {"id": 3}), (3, "manual"))

    def test_duplicate(self):
        row = dict(key="x", id=1, subject=2, reason="test")
        with self.assertRaises(ValueError):
            validate_overrides([row, row], {"x": {}}, {"1": [[], ["2"]]})
