"""Durable membership and completeness checks. No source labels leave the runner."""
import hashlib
import json
from pathlib import Path


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def rules():
    return fingerprint([Path("scripts", n + ".py").read_text("utf8") for n in
                        ("catalog", "sources", "match", "history", "update")])


def guard(year, pages, previous):
    old = previous.get("season", year)
    if year not in (old, old + 1):
        raise ValueError("season rollback or gap")
    prefix = f"/statistics/{year}/"
    if any(not p.startswith(prefix) for p in pages if p != "/gallery"):
        raise ValueError("mixed seasons")
    sizes = {fingerprint(p): len(rows) for p, rows in pages.items() if p != "/gallery"}
    if not sum(sizes.values()) or not pages.get("/gallery"):
        raise ValueError("incomplete season")
    if any(not rows and "nomination_period" not in p for p, rows in pages.items()):
        raise ValueError("missing result rows")
    if year == old:
        if len(pages) < previous.get("pages", 0) or any(
                sizes.get(k, -1) < n for k, n in previous.get("pageSizes", {}).items()):
            raise ValueError("same-season source regression")
    elif not previous.get("pageSizes"):
        raise ValueError("seed historical membership before rollover")
    return sizes


def history(people, previous, missing, year):
    # Each entry is a set of participant fingerprints; awards remain a separate source.
    seasons = dict(previous.get("seasons", {}))
    present = {k for k, v in people.items() if v["groups"] & {"results", "nominations"}}
    if set(seasons.get(str(year), [])) - present:
        raise ValueError("participant disappeared within season")
    seasons[str(year)] = sorted(present)
    retained = {k for y, keys in seasons.items() if int(y) < year for k in keys}
    retired = (set(previous.get("forward", {})) | set(missing)) - people.keys()
    if retired - retained:
        raise ValueError("previous identity disappeared outside rollover")
    return seasons, retired


def check_manifest(directory):
    manifest = json.loads((directory / "manifest.json").read_bytes())
    if set(manifest["files"]) != {"stats.json", "mapping.json", "unmatched.json"}:
        raise ValueError("invalid manifest")
    for name, digest in manifest["files"].items():
        if hashlib.sha256((directory / name).read_bytes()).hexdigest() != digest:
            raise ValueError("previous snapshot damaged")
