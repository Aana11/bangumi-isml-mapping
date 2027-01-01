"""Match only with both a character label and a related work."""
from collections import defaultdict
import hashlib
import re
import unicodedata


def norm(text):
    return "".join(c for c in unicodedata.normalize("NFKC", text).casefold() if c.isalnum())


def identity(kind, *fields):
    return kind + "-" + hashlib.sha256("\n".join(map(norm, fields)).encode()).hexdigest()[:32]


def roster(pages):
    people, teams = {}, defaultdict(list)
    for path, pairs in pages.items():
        if path.endswith("/nomination_period/couples"):
            # Keep the source row count and bilingual alignment intact, while
            # indexing members as individuals. Nomination avatar IDs verify
            # member order during collection; result/gallery identities own
            # public asset lookups, just as for other nomination participants.
            pairs = [([cn[0], [cn[1][i]], cn[2], "", cn[4]],
                      [jp[0], [jp[1][i]], jp[2], "", jp[4]])
                     for cn, jp in pairs for i in range(2)]
        for cn, jp in pairs:
            if not all(norm(x[2]) and norm(x[1][0]) for x in (cn, jp)):
                raise ValueError("missing name or work")
            key = identity("i", jp[1][0], jp[2], cn[1][0], cn[2])
            row = people.setdefault(key, dict(names=set(), titles=set(), aliases=set(), groups=set(),
                                               display=[cn[1][0], jp[1][0], cn[2], jp[2]]))
            for x in (cn, jp):
                row["names"].update(norm(s) for s in x[1] if norm(s))
                row["titles"].add(norm(x[2].removesuffix("系列").removesuffix("シリーズ")))
                row["aliases"].add(identity("label", x[1][0], x[2]))
            if cn[3]:
                row["aliases"].add(identity("asset", cn[3]))
            if path == "/gallery":
                row["groups"].add("honors")
                row["groups"].add(cn[4])
                teams[cn[0].split("/")[0]].append(key)
            else:
                row["groups"].add("nominations" if "nomination_period" in path else "results")
    return people, {identity("team", n): ids for n, ids in teams.items() if len(ids) > 1}


def carry_renamed(people, teams, previous):
    """Keep a canonical key across a confirmed official label correction.

    An existing avatar identity alone is not enough: at least one complete
    name+series label must also uniquely identify the same previous key.
    Only a single newly observed key may succeed a previous key per update.
    """
    lookup = previous.get("lookup", {})
    known = {key for keys in lookup.values() for key in keys}
    successors = defaultdict(list)
    for key, row in people.items():
        if key in known:
            continue
        assets = [alias for alias in row["aliases"] if alias.startswith("asset-")]
        if len(assets) != 1:
            continue
        targets = lookup.get(assets[0], [])
        if len(targets) != 1:
            continue
        target = targets[0]
        if not any(alias.startswith("label-") and lookup.get(alias) == [target]
                   for alias in row["aliases"]):
            continue
        # Do not hide a reassigned asset if the old label still points at a
        # different avatar in this batch.
        if target in people:
            target_assets = {a for a in people[target]["aliases"] if a.startswith("asset-")}
            if target_assets - set(assets):
                continue
        successors[target].append(key)
    renamed = {}
    for target, keys in successors.items():
        if len(keys) != 1:
            continue
        key = keys[0]
        row = people.pop(key)
        canonical = people.setdefault(target, row)
        for field in ("names", "titles", "aliases", "groups"):
            canonical[field].update(row[field])
        canonical["aliases"].update(
            alias for alias, keys in lookup.items()
            if alias.startswith("label-") and target in keys
        )
        renamed[key] = target
    teams = {team: [renamed.get(key, key) for key in members]
             for team, members in teams.items()}
    return people, teams


def title_match(target, title):
    base = re.sub(r"^(劇場版|剧场版|映画)", "", norm(title))
    return bool(target) and (base == target or (len(target) >= 4 and base.startswith(target)))


def candidates(people, works, chars):
    wanted = {n for row in people.values() for n in row["names"]}
    index = defaultdict(set)
    for cid, (labels, _) in chars.items():
        for label in labels:
            for part in [label, *re.split(r"[/／]", label)]:
                token = norm(part)
                if token in wanted:
                    index[token].add(cid)
    for key, row in people.items():
        ids = set().union(*(index[n] for n in row["names"]))
        hits = {}
        for cid in sorted(ids):
            subjects = [sid for sid in chars[cid][1] if any(
                title_match(t, w) for t in row["titles"] for w in works[sid])]
            if subjects:
                hits[cid] = subjects
        yield key, sorted(ids), hits


def decide(ids, hits, previous, override):
    """Explicit review wins. A changed inference never silently replaces an ID."""
    if override:
        return (override["id"], "manual") if override["id"] else (None, "blocked")
    if previous:
        cid = str(previous["id"])
        if previous["method"] == "manual":
            raise ValueError("replace manual override explicitly or block it")
        if set(hits) != {cid}:
            return previous["id"], "conflict"
    if len(hits) == 1:
        return int(next(iter(hits))), "auto"
    return None, "ambiguous" if hits else "work" if ids else "name"
