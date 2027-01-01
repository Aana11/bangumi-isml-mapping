"""Run from repository root with python -m scripts.update."""
import argparse
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from .catalog import catalog
from .match import roster, candidates, decide, carry_renamed
from .sources import CACHE, archive, collect, latest
from .history import check_manifest, fingerprint, guard, history, rules

DATA = Path("data")
ENGINE = "1.1"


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


def build(pages, works, chars, digest, previous, corrections, year=0, missing=None):
    people, teams = carry_renamed(*roster(pages), previous)
    old = previous.get("forward", {})
    missing = missing or {}
    seasons, retired = history(people, previous, missing, year)
    overrides = validate_overrides(corrections, people.keys() | retired, chars)
    forward, unresolved, local = {}, {}, {}
    reverse, lookup = defaultdict(list), defaultdict(list)
    groups = defaultdict(Counter)
    # Local, non-public evidence cache. Re-evaluate only new or changed identities.
    cached = read(CACHE / "evidence.json", {})
    evidence = {}
    revision = rules()
    checks = {}
    reused = set()
    pending = {}
    for key, row in people.items():
        stamp = hashlib.sha256(encode([digest, revision, sorted(row["names"]), sorted(row["titles"])]).encode()).hexdigest()
        checks[key] = stamp
        if cached.get(key, {}).get("stamp") == stamp:
            evidence[key] = cached[key]
        elif (previous.get("checks", {}).get(key) == stamp and
              old.get(key, {}).get("method") == "auto" and str(old[key]["id"]) in chars):
            reused.add(key)
        else:
            pending[key] = row
            evidence[key] = {"stamp": stamp}
    if pending:
        for key, ids, hits in candidates(pending, works, chars):
            evidence[key].update(ids=ids, hits=hits)
    print("Evaluated", len(pending), "reused", len(people) - len(pending))
    for key, row in sorted(people.items()):
        if key in reused:
            ids, hits = [], {}
        else:
            ids, hits = evidence[key]["ids"], evidence[key]["hits"]
        prior = old.get(key)
        if key in previous.get("quarantine", {}):
            prior = {"id": previous["quarantine"][key], "method": "auto"}
        if key in reused and key not in overrides:
            cid, status = prior["id"], "auto"
        else:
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
    # Frozen season identities have no current labels. Never invent new evidence.
    for key in sorted(retired):
        prior = old.get(key)
        if key in overrides:
            cid, status = decide([], {}, prior, overrides[key])
        elif prior:
            if prior["method"] == "manual":
                raise ValueError("missing historical override")
            cid = prior["id"]
            status = "auto" if str(cid) in chars else "conflict"
        else:
            status = missing[key]["reason"]
            cid = missing[key].get("previous")
        if status == "conflict":
            unresolved[key] = {"reason": status, "previous": cid}
        elif cid:
            forward[key] = {"id": cid, "method": status}
            reverse[str(cid)].append(key)
        else:
            unresolved[key] = {"reason": status}
        groups["historicalOnly"][status] += 1
        groups["all"][status] += 1
    for members in reverse.values():
        members.sort()
    alumni = {k for y, keys in seasons.items() if int(y) < year for k in keys}
    for alias, members in previous.get("lookup", {}).items():
        for key in members:
            if key in retired or (key in alumni and alias.startswith("asset-") and
                                  not any(a.startswith("asset-") for a in people[key]["aliases"])):
                lookup[alias] = sorted(set(lookup[alias]) | {key})
        if alias.startswith("asset-") and lookup.get(alias) != members:
            raise ValueError("asset retired or reassigned; review identity")
    for key, members in previous.get("teams", {}).items():
        if teams.get(key) != members:
            raise ValueError("team membership changed")
    if any(len([v for v in row["aliases"] if v.startswith("asset-")]) > 1 for row in people.values()):
        raise ValueError("same bilingual label on multiple asset identities")
    if any(len(v) > 1 for k, v in lookup.items() if k.startswith("asset-")):
        raise ValueError("asset identity collision")
    mapping = dict(schema=1, seasons=seasons, checks=checks, forward=forward, reverse=reverse, lookup=lookup, teams=teams,
                   quarantine={k: v["previous"] for k, v in unresolved.items() if v["reason"] == "conflict"})
    stats = dict(schema=1, algorithm=ENGINE, archiveSha256=digest, groups=groups,
                 distinctBangumi=len(reverse), pages=len(pages), emptyPages=sum(not v for v in pages.values()),
                 awardCards=len({x[0][0].split("/")[0] for x in pages["/gallery"]}))
    (CACHE / "review.json").write_text(encode(local), "utf8")
    (CACHE / "evidence.json").write_text(encode(evidence), "utf8")
    return {"mapping": mapping, "stats": stats, "unmatched": dict(schema=1, entries=unresolved)}


def update(offline=False, year=None):
    old = read(DATA / "stats.json", {})
    if old:
        check_manifest(DATA)
    if offline:
        year = year or old["season"]
        name, digest = read(CACHE / "active.json")
        path = CACHE / name
    else:
        year = collect(year, previous=old.get("season"))
        info = latest()
        name, digest = info["name"], info["digest"][7:]
    if old.get("archive", "") > name:
        raise ValueError("archive rollback")
    pages = read(CACHE / f"season-{year}.json")
    sizes = guard(year, pages, old)
    corrections = read(DATA / "overrides.json")
    receipt = fingerprint([rules(), year, name, digest, pages, corrections])
    if not offline and old.get("receipt") == receipt and old.get("archiveSha256") == digest:
        print("Verified unchanged inputs; skipped Archive download and matching")
        return
    if not offline:
        path, digest = archive(info)
    works, chars = catalog(path, digest)
    previous = read(DATA / "mapping.json", {})
    missing = read(DATA / "unmatched.json", {"entries": {}})["entries"]
    docs = build(pages, works, chars, digest, previous, corrections, year, missing)
    stats = docs["stats"]
    stats.update(archive=name, season=year, pageSizes=sizes, receipt=receipt)
    if stats["awardCards"] < old.get("awardCards", 0):
        raise ValueError("award coverage decreased")
    for y, counts in old.get("groups", {}).items():
        if y.isdigit() and sum(stats["groups"].get(y, {}).values()) < sum(counts.values()):
            raise ValueError("award identity loss")
    if not offline:
        (CACHE / "active.json").write_text(encode([name, digest]), "utf8")
    manifest = {"schema": 1, "files": {}}
    for name, doc in docs.items():
        raw = encode(doc).encode()
        manifest["files"][name + ".json"] = hashlib.sha256(raw).hexdigest()
        (DATA / (name + ".json")).write_bytes(raw)
    (DATA / "manifest.json").write_bytes(encode(manifest).encode())
    print(encode(stats["groups"]["all"]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--year", type=int, help="Require this active season")
    args = parser.parse_args()
    update(args.offline, args.year)
