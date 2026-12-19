"""Resolve local identity or member list. No network."""
import argparse
import json
from pathlib import Path

from .match import identity


def resolve(index, kind, args):
    if kind == "bgm":
        keys = index["reverse"].get(args[0], [])
    elif kind == "team":
        keys = index["teams"].get(identity("team", "NO." + args[0]), [])
    elif kind == "key":
        keys = [args[0]]
    else:
        keys = index["lookup"].get(identity(kind, *args), [])
    return [{"key": key, **index["forward"].get(key, {"id": None})} for key in keys]


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("kind", choices=["label", "asset", "team", "key", "bgm"])
    parser.add_argument("values", nargs="+")
    args = parser.parse_args()
    if len(args.values) != (2 if args.kind == "label" else 1):
        parser.error("label needs name and series; other queries take one argument")
    print(json.dumps(resolve(json.loads(Path("data/mapping.json").read_bytes()),
                             args.kind, args.values), indent=2))
