"""Recompute FLEURS digit slices and paired intervals by reference text."""

import argparse
import hashlib
import json
import random
import re
from pathlib import Path

from fleurs import hashes
from report import data


def metadata(tsv):
    raw = tsv.read_bytes()
    if hashlib.sha256(raw).hexdigest() != hashes["dev.tsv"]:
        raise ValueError("Unexpected FLEURS dev.tsv")
    refs = sorted(
        (line.split("\t") for line in raw.decode().splitlines()), key=lambda r: r[1]
    )
    groups = {}
    return [
        [groups.setdefault(t, len(groups)), int(bool(re.search("[0-9]", t)))]
        for _, _, t, *_ in refs
    ]


def interval(groups):
    rng = random.Random(42)
    values = []
    for _ in range(10000):
        errors, words = zip(*rng.choices(groups, k=len(groups)))
        values.append(100 * sum(errors) / sum(words))
    values.sort()
    return [values[250], values[9749]]


def analyse(
    meta,
    models,
    comparisons=(("TinyASR", "stock_v4"), ("TinyASR", "dev"), ("dev", "stock_v4")),
):
    result = {"digits": {}, "intervals": {}}
    groups = {}
    for i, (group, flag) in enumerate(meta):
        groups.setdefault(group, []).append(i)
    for name, rows in models.items():
        if len(rows) != len(meta):
            raise ValueError("Mismatched corpus")
        result["digits"][name] = {}
        for flag, label in enumerate(["without", "with"]):
            indexes = [i for i, (_, digit) in enumerate(meta) if digit == flag]
            words = sum(rows[i][0] for i in indexes)
            errors = sum(sum(rows[i][1:4]) for i in indexes)
            result["digits"][name][label] = {
                "n": len(indexes),
                "texts": len({meta[i][0] for i in indexes}),
                "words": words,
                "errors": errors,
                "wer": 100 * errors / words,
            }
    for a, b in comparisons:
        x, y = models[a], models[b]
        if any(i[0] != j[0] for i, j in zip(x, y, strict=True)):
            raise ValueError("Reference lengths differ")
        pairs = [
            (sum(sum(x[i][1:4]) - sum(y[i][1:4]) for i in g), sum(x[i][0] for i in g))
            for g in groups.values()
        ]
        result["intervals"][a + "_vs_" + b] = interval(pairs)
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--metadata",
        type=Path,
        help="Build group and digit labels from the original public dev.tsv",
    )
    args = cli.parse_args()
    result = (
        metadata(args.metadata)
        if args.metadata
        else analyse(data("fleurs-groups"), data("fleurs-counts"))
    )
    print(json.dumps(result, indent=None if args.metadata else 2))
