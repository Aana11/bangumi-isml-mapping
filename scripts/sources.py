"""Read public result pages. Never persist HTML or submit ballots."""
import hashlib
import json
import re
import time
import urllib.robotparser
from pathlib import Path

import requests
from bs4 import BeautifulSoup

HOST = "https://internationalsaimoe.moe"
CACHE = Path(".cache")
CACHE.mkdir(exist_ok=True)
LATEST = "https://raw.githubusercontent.com/bangumi/Archive/master/aux/latest.json"


def archive():
    r = requests.get(LATEST, timeout=30)
    r.raise_for_status()
    info = r.json()
    name = info["name"]
    if not re.fullmatch(r"dump-\d{4}-\d\d-\d\d\.\d+Z\.zip", name):
        raise ValueError("unexpected archive")
    target = CACHE / name
    if not target.exists():
        with requests.get("https://github.com/bangumi/Archive/releases/download/archive/" + name,
                          stream=True, timeout=90) as response:
            response.raise_for_status()
            with target.with_suffix(".part").open("wb") as f:
                for chunk in response.iter_content(1024 * 1024):
                    f.write(chunk)
    path = target if target.exists() else target.with_suffix(".part")
    with path.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    if path.stat().st_size != info["size"] or "sha256:" + digest != info["digest"]:
        raise ValueError("archive integrity failure")
    if path != target:
        path.replace(target)
    return target, digest


def extract(b, path):
    rows = []
    if path == "/gallery":
        for card in b.select("article.gallery-hall-card"):
            num, name, series, _ = card.stripped_strings
            asset = card.a["href"].split("/")[-1]
            ids = re.match(r"^\d{4}_([0-9_]+)", asset)[1].strip("_").split("_")
            members = name.split(" & ")
            if len(members) != len(ids):
                raise ValueError("team mismatch " + num)
            for i, member in enumerate(members):
                rows.append([num + "/" + str(i), [member], series, ids[i], card.a["data-lightbox"]])
    elif "nomination_period" in path:
        for t, table in enumerate(b.select("table")):
            for i, tr in enumerate(table.select("tr")):
                cells = [x.get_text(strip=True) for x in tr.select("td")]
                if cells:
                    rank, name, series, ballots = cells
                    rows.append([f"{t}/{i}/{rank}/{ballots}", [name], series, "", ""])
    else:
        for i, tag in enumerate(b.select(".contestantName")):
            image = tag.parent.parent.select_one('img[src*="/avatar/"]')
            match = re.search(r"/avatar/main/(\d+)\.", image["src"]) if image else None
            arena = tag.find_parent(attrs={"data-chart-key": True})
            rows.append([str(i) + "/" + (arena["data-chart-key"] if arena else ""),
                         list(tag.stripped_strings), tag.parent.select_one(".contestantSeries").get_text(strip=True),
                         match[1] if match else "", ""])
    return rows


def collect(year, resume=False):
    robots = requests.get(HOST + "/robots.txt", timeout=30)
    robots.raise_for_status()
    policy = urllib.robotparser.RobotFileParser()
    policy.parse(robots.text.splitlines())
    prefix = f"/statistics/{year}/"

    def fetch(path, lang):
        url = HOST + path + "?lang=" + lang
        if not policy.can_fetch("*", url):
            raise ValueError("robots restriction")
        time.sleep(1.2)
        for attempt in range(3):
            try:
                r = requests.get(url, timeout=35, allow_redirects=False)
                if r.status_code not in (502, 503, 504):
                    break
            except (requests.Timeout, requests.ConnectionError):
                if attempt == 2:
                    raise
            if attempt < 2:
                time.sleep(5 * (attempt + 1))
        if r.status_code != 200:
            raise ValueError(f"HTTP {r.status_code} on {path}")
        return BeautifulSoup(r.content, "html.parser", from_encoding="utf-8")

    def links(b, start):
        return sorted({a["href"] for a in b.select("a[href]") if a["href"].startswith(start)
                       and "?" not in a["href"]})

    stages = links(fetch("/", "zh_hans"), prefix)
    if not stages:
        raise ValueError("season navigation missing")
    pages = ["/gallery"]
    for stage in stages:
        if stage.endswith("/default"):
            pages.extend(p for p in links(fetch(stage, "zh_hans"), stage[:-7]) if p != stage)
    out = {}
    pending = CACHE / f"pending-{year}.json"
    if resume and pending.exists():
        out = json.loads(pending.read_text("utf8"))
    for path in dict.fromkeys(pages):
        if path in out:
            continue
        cn, jp = [extract(fetch(path, lang), path) for lang in ("zh_hans", "ja")]
        if not cn and "nomination_period" not in path:
            raise ValueError("empty " + path)
        if len(cn) != len(jp) or any(a[0] != b[0] or a[3:] != b[3:] for a, b in zip(cn, jp)):
            raise ValueError("language mismatch " + path)
        if "nomination_period" in path:
            for x in cn + jp:
                x[0] = "/".join(x[0].split("/")[:2])
        out[path] = list(zip(cn, jp))
        pending.write_text(json.dumps(out, ensure_ascii=False), "utf8")
        print(path.split("/")[-1], len(cn), flush=True)
    pending.replace(CACHE / f"season-{year}.json")


if __name__ == "__main__":
    import sys
    if sys.argv[1] == "archive":
        print(archive())
    else:
        collect(int(sys.argv[1]), "--resume" in sys.argv)
