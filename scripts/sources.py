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


def latest():
    r = requests.get(LATEST, timeout=30)
    r.raise_for_status()
    info = r.json()
    name = info["name"]
    if not re.fullmatch(r"dump-\d{4}-\d\d-\d\d\.\d+Z\.zip", name):
        raise ValueError("unexpected archive")
    if not re.fullmatch("sha256:[0-9a-f]{64}", info["digest"]) or info["size"] <= 0:
        raise ValueError("invalid archive metadata")
    return info


def archive(info=None):
    info = info or latest()
    name = info["name"]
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


def gallery_members(name_field):
    # Each displayed primary label begins a member, with any following alias
    # spans belonging to that member. Keep primary labels first for stable keys.
    labels = []
    for label in name_field.select(".alt-name-text, .alt-alias"):
        value = label.get_text(strip=True)
        if not value:
            raise ValueError("empty gallery name")
        if "alt-name-text" in label.get("class", []):
            labels.append([value])
        elif labels:
            labels[-1].append(value)
        else:
            raise ValueError("gallery alias without primary name")
    return labels or [[name.strip()] for name in name_field.get_text().strip().split(" & ")]


def extract(b, path):
    rows = []
    if path == "/gallery":
        for card in b.select("article.gallery-hall-card"):
            index = card.select_one(".honor-card-index")
            name = card.select_one(".winner_name")
            work = card.select_one(".honor-card-work")
            link = card.select_one("a[data-lightbox][href]")
            if not all((index, name, work, link)):
                raise ValueError("missing gallery card field")
            num, series = index.get_text(strip=True), work.get_text(strip=True)
            asset = re.match(r"^\d{4}_([0-9_]+)", link["href"].split("/")[-1])
            if not asset:
                raise ValueError("invalid gallery asset " + num)
            ids = asset[1].strip("_").split("_")
            members = gallery_members(name)
            if len(members) != len(ids) or not all(member[0] for member in members):
                raise ValueError("team mismatch " + num)
            for i, member in enumerate(members):
                rows.append([num + "/" + str(i), member, series, ids[i], link["data-lightbox"]])
    elif "nomination_period" in path:
        for t, table in enumerate(b.select("table")):
            for i, tr in enumerate(table.select("tr")):
                cells = tr.select("td")
                if cells:
                    # The official tables now include an avatar column. The
                    # original four data fields retain their semantic classes.
                    fields = [tr.select_one("td.col-" + key) for key in
                              ("rank", "name", "series", "ballots")]
                    if all(fields):
                        rank, name, series, ballots = [x.get_text(strip=True) for x in fields]
                    elif not any(fields) and len(cells) == 4:
                        rank, name, series, ballots = [x.get_text(strip=True) for x in cells]
                    else:
                        raise ValueError("missing nomination row field")
                    if path.endswith("/couples"):
                        # A couple is one source record, but has two people.
                        # The official separator and (when available) paired
                        # avatar IDs establish the same member order in both
                        # languages. Never infer IDs from the paired label.
                        member_field = fields[1] if all(fields) else cells[1]
                        members = list(member_field.stripped_strings)
                        if (len(member_field.select(".nom-cp-amp")) != 1 or
                                len(members) != 3 or members[1] != "&"):
                            raise ValueError("unrecognized couple nomination")
                        images = tr.select("td.col-avatar img.nom-chara-avatar")
                        assets = [re.search(r"/avatar/main/(\d+)\.", image["src"]) for image in images]
                        if images and (len(assets) != 2 or not all(assets)):
                            raise ValueError("unrecognized couple nomination avatars")
                        asset = "_".join(x[1] for x in assets) if assets else ""
                        rows.append([f"{t}/{i}/{rank}/{ballots}", members[::2], series, asset, ""])
                    else:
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

def season(home):
    # The active charter disambiguates links retained from older seasons.
    paths = [a["href"].split("?")[0] for a in home.select("a[href]")]
    def years(pattern):
        return {int(m[1]) for p in paths if (m := re.fullmatch(pattern, p))}
    rules = years(r"/rules/(20[0-9]{2})/charter/?")
    stats = years(r"/statistics/(20[0-9]{2})/[^/]+/default/?")
    active = rules & stats
    if len(active) != 1:
        raise ValueError("missing or ambiguous active season")
    return active.pop()


def links(b, start):
    return sorted({a["href"] for a in b.select("a[href]") if a["href"].startswith(start)
                   and "?" not in a["href"]})


def nomination_pages(default, fetch):
    # The roster menu is scoped to the selected league. Follow every official
    # nomination link (including empty/unpublished rosters), not just the
    # links visible on the default page; retain parsed CN rows for collection.
    base = default.removesuffix("default")
    queue = [default]
    seen = set()
    rows = {}
    while queue:
        path = queue.pop(0)
        if path in seen:
            continue
        seen.add(path)
        page = fetch(path, "zh_hans")
        queue.extend(p for p in links(page, base) if p not in seen and p not in queue)
        if path != default:
            rows[path] = extract(page, path)
    if not rows:
        raise ValueError("empty nomination navigation")
    return rows


def collect(year=None, resume=False, previous=None):
    robots = requests.get(HOST + "/robots.txt", timeout=30)
    robots.raise_for_status()
    policy = urllib.robotparser.RobotFileParser()
    policy.parse(robots.text.splitlines())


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

    home = fetch("/", "zh_hans")
    detected = season(home)
    if detected != season(fetch("/", "ja")) or year not in (None, detected):
        raise ValueError("season mismatch")
    if previous and detected not in (previous, previous + 1):
        raise ValueError("season rollback or gap")
    year = detected
    prefix = f"/statistics/{year}/"
    stages = links(home, prefix)
    if not stages:
        raise ValueError("season navigation missing")
    pages = ["/gallery"]
    nominations = {}
    for stage in stages:
        if stage.endswith("/nomination_period/default"):
            nominations = nomination_pages(stage, fetch)
            pages.extend(sorted(nominations))
        elif stage.endswith("/default"):
            children = [p for p in links(fetch(stage, "zh_hans"), stage[:-7]) if p != stage]
            if not children:
                raise ValueError("empty stage navigation")
            pages.extend(children)
    out = {}
    pending = CACHE / f"pending-{year}.json"
    if resume and pending.exists():
        out = json.loads(pending.read_text("utf8"))
    if not set(out) <= set(pages):
        raise ValueError("stale resume data")
    for path in dict.fromkeys(pages):
        if path in out:
            continue
        if path in nominations:
            cn = nominations[path]
        else:
            cn = extract(fetch(path, "zh_hans"), path)
        jp = extract(fetch(path, "ja"), path)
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
    if not any(rows for path, rows in out.items() if path != "/gallery"):
        raise ValueError("no participants yet")
    pending.replace(CACHE / f"season-{year}.json")
    return year


if __name__ == "__main__":
    import sys
    if sys.argv[1] == "archive":
        print(archive())
    else:
        collect(int(sys.argv[1]), "--resume" in sys.argv)
