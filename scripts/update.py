"""Run from repository root with python -m scripts.update."""
import argparse
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from .catalog import catalog
from .match import roster, candidates, decide
from .sources import CACHE, archive, collect

DATA = Path("data")
ENGINE = "1.0"


def read(path, default=None):
    if not path.exists() and default is not None:
        return default
    return json.loads(path.read_text("utf8"))


def encode(doc):
    return json.dumps(doc, sort_keys=True, ensure_ascii=False, indent=2) + "\n"


def validate_overrides(rows, people, chars):
    out = {}
    for row in rows:
        if set(row) != {"key", "id", "subject", "reason"}:
            raise ValueError("invalid override fields")
        key, cid, sid = row["key"], row["id"], row["subject"]
        if key not in people or key in out or not re.fullmatch("[a-z-]{3,50}", row["reason"]):
            raise ValueError("unknown/duplicate key or invalid reason")
        if cid is None:
            if sid is not None:
                raise ValueError("blocked identity must have no subject")
        elif type(cid) is not int or type(sid) is not int or str(sid) not in chars[str(cid)][1]:
            raise ValueError("override requires a verified appearance")
        out[key] = row
    return out


def build(pages, works, chars, digest, previous, corrections):
    people, teams = roster(pages)
    old = previous.get("forward", {})
    if (set(old) | set(previous.get("quarantine", {}))) - people.keys():
        raise ValueError("previous identity disappeared; review input or migrate explicitly")
    overrides = validate_overrides(corrections, people, chars)
    forward, unresolved, local = {}, {}, {}
    reverse, lookup = defaultdict(list), defaultdict(list)
    groups = defaultdict(Counter)
    # Local, non-public evidence cache. Re-evaluate only new or changed identities.
    cached = read(CACHE / "evidence.json", {})
    evidence = {}
    revision = hashlib.sha256(Path("scripts/match.py").read_bytes()).hexdigest()
    pending = {}
    for key, row in people.items():
        stamp = hashlib.sha256(encode([digest, revision, sorted(row["names"]), sorted(row["titles"])]).encode()).hexdigest()
        if cached.get(key, {}).get("stamp") == stamp:
            evidence[key] = cached[key]
        else:
            pending[key] = row
            evidence[key] = {"stamp": stamp}
    if pending:
        for key, ids, hits in candidates(pending, works, chars):
            evidence[key].update(ids=ids, hits=hits)
    print("Evaluated", len(pending), "reused", len(people) - len(pending))
    for key, row in sorted(people.items()):
        ids, hits = evidence[key]["ids"], evidence[key]["hits"]
        prior = old.get(key)
        if key in previous.get("quarantine", {}):
            prior = {"id": previous["quarantine"][key], "method": "auto"}
        cid, status = decide(ids, hits, prior, overrides.get(key))
        if status == "conflict":
            # Keep the previous decision in quarantine, never silently reassign.
            unresolved[key] = {"reason": status, "previous": cid}
        elif cid:
            forward[key] = {"id": cid, "method": status}
            reverse[str(cid)].append(key)
        else:
            unresolved[key] = {"reason": status}
        for alias in row["aliases"]:
            lookup[alias].append(key)
        for g in row["groups"] | {"all"}:
            groups[g][status] += 1
        if row["groups"] & {"results", "nominations"}:
            groups["current"][status] += 1
        local[key] = [row["display"], sorted(row["groups"]), status, cid, ids, hits]
    for alias, members in previous.get("lookup", {}).items():
        if alias.startswith("asset-") and lookup.get(alias) != members:
            raise ValueError("asset retired or reassigned; review identity")
    for key, members in previous.get("teams", {}).items():
        if teams.get(key) != members:
            raise ValueError("team membership changed")
    if any(len([v for v in row["aliases"] if v.startswith("asset-")]) > 1 for row in people.values()):
        raise ValueError("same bilingual label on multiple asset identities")
    if any(len(v) > 1 for k, v in lookup.items() if k.startswith("asset-")):
        raise ValueError("asset identity collision")
    mapping = dict(schema=1, forward=forward, reverse=reverse, lookup=lookup, teams=teams,
                   quarantine={k: v["previous"] for k, v in unresolved.items() if v["reason"] == "conflict"})
    stats = dict(schema=1, algorithm=ENGINE, archiveSha256=digest, groups=groups,
                 distinctBangumi=len(reverse), pages=len(pages), emptyPages=sum(not v for v in pages.values()),
                 awardCards=len({x[0][0].split("/")[0] for x in pages["/gallery"]}))
    (CACHE / "review.json").write_text(encode(local), "utf8")
    (CACHE / "evidence.json").write_text(encode(evidence), "utf8")
    return {"mapping": mapping, "stats": stats, "unmatched": dict(schema=1, entries=unresolved)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--year", type=int, default=2026)
    args = parser.parse_args()
    if not args.offline:
        collect(args.year)
        path, digest = archive()
        works, chars = catalog(path, digest)
        (CACHE / "active.json").write_text(encode([path.name, digest]), "utf8")
    else:
        name, digest = read(CACHE / "active.json")
        path = CACHE / name
        works, chars = catalog(path, digest)
    current = CACHE / f"season-{args.year}.json"
    if not current.is_file():
        raise ValueError("missing current season")
    pages = read(current)
    previous = read(DATA / "mapping.json", {})
    docs = build(pages, works, chars, digest, previous, read(DATA / "overrides.json"))
    stats = docs["stats"]
    stats.update(archive=path.name, season=args.year)
    old = read(DATA / "stats.json", {})
    if any(stats[k] < old.get(k, 0) for k in ("awardCards", "pages")):
        raise ValueError("source coverage decreased")
    previous_keys = set(read(DATA / "unmatched.json", {"entries": {}})["entries"])
    if previous_keys - docs["unmatched"]["entries"].keys() - docs["mapping"]["forward"].keys():
        raise ValueError("unresolved identity disappeared")
    manifest = {"schema": 1, "files": {}}
    for name, doc in docs.items():
        raw = encode(doc).encode()
        manifest["files"][name + ".json"] = hashlib.sha256(raw).hexdigest()
        (DATA / (name + ".json")).write_bytes(raw)
    (DATA / "manifest.json").write_bytes(encode(manifest).encode())
    print(encode(stats["groups"]["all"]))


if __name__ == "__main__":
    main()
