"""Compact, local-only projection of a verified Bangumi Archive."""
import json
import re
import zipfile
from collections import defaultdict
from pathlib import Path


def labels(row):
    wiki = row.get("infobox") or ""
    result = [row["name"], row.get("name_cn", "")]
    result += re.findall(r"(?m)^\|\s*(?:简体中文名|中文名)\s*=\s*([^\r\n|}]+)", wiki)
    group = re.search(r"\|别名\s*=\s*\{([^}]*)\}", wiki)
    if group:
        result += [s.split("|")[-1] for s in re.findall(r"\[([^\]]+)\]", group[1])]
    return list(dict.fromkeys(s.strip() for s in result if s.strip()))


def catalog(path, digest):
    cache = Path(".cache") / ("catalog-v1-" + digest + ".json")
    if cache.exists():
        return json.loads(cache.read_text("utf8"))
    with zipfile.ZipFile(path) as z:
        def rows(name):
            with z.open(name + ".jsonlines") as f:
                for line in f:
                    yield json.loads(line)
        works = {str(x["id"]): labels(x) for x in rows("subject")
                 if x["type"] in (2, 4) and not x.get("nsfw")}
        links = defaultdict(list)
        for x in rows("subject-characters"):
            sid = str(x["subject_id"])
            if sid in works:
                links[str(x["character_id"])].append(sid)
        characters = {str(x["id"]): [labels(x), links.get(str(x["id"]), [])]
                      for x in rows("character") if not x.get("nsfw")}
    if not works or not links or not characters:
        raise ValueError("empty Archive table")
    temp = cache.with_suffix(".part")
    temp.write_text(json.dumps([works, characters], ensure_ascii=False), "utf8")
    temp.replace(cache)
    return works, characters
