"""Compare TinyASR with and without a hotword prompt. Prints aggregates only."""

import argparse
import json
import os
import re
from collections import Counter
from pathlib import Path

import bench
import fleurs
import slices
from report import data


def describe(hyp, dictionary):
    terms = bench.compile_terms(dictionary)
    unique = {entry["canonical"]: i for i, entry in enumerate(dictionary)}
    per = {name: 0 for name in unique}
    stats = Counter(n=len(hyp))
    for text in hyp.values():
        words = re.findall(r"[A-Za-zА-Яа-яЁё0-9]+(?:[-'][A-Za-zА-Яа-яЁё0-9]+)*", text)
        found = set()
        for i, (canonical, patterns) in enumerate(terms):
            hits = len(canonical.findall(text))
            stats["canon"] += hits
            stats["patterns"] += sum(len(p.findall(text)) for p in patterns)
            if hits:
                name = dictionary[i]["canonical"]
                found.add(name)
                if unique[name] == i:
                    per[name] += hits
        stats.update(
            words=len(words),
            empty=int(not words),
            latin=sum(bool(re.search("[a-zA-Z]", w)) for w in words),
            withCanon=int(bool(found)),
            withPattern=int(any(p.search(text) for _, ps in terms for p in ps)),
        )
    stats["dedup"] = sum(per.values())
    stats["distinct"] = sum(bool(v) for v in per.values())
    return dict(stats), per


def contrast(before, after, dictionary, targets=()):
    if before.keys() != after.keys():
        raise ValueError("Unpaired hypotheses")
    a, ca = describe(before, dictionary)
    b, cb = describe(after, dictionary)
    terms = bench.compile_terms(dictionary)
    targeted = set(targets)
    unique = {entry["canonical"]: i for i, entry in enumerate(dictionary)}

    def per_record(hyp):
        terms = bench.compile_terms(dictionary)
        return {
            key: sum(
                len(c.findall(text))
                for i, (c, _) in enumerate(terms)
                if unique[dictionary[i]["canonical"]] == i
            )
            for key, text in hyp.items()
        }

    ra, rb = per_record(before), per_record(after)
    result = {
        "before": a,
        "after": b,
        "changedRecords": sum(before[k] != after[k] for k in before),
        "moreRecords": sum(rb[k] > ra[k] for k in ra),
        "lessRecords": sum(rb[k] < ra[k] for k in ra),
        "moreTerms": sum(b > a for a, b in zip(ca.values(), cb.values(), strict=True)),
        "lessTerms": sum(b < a for a, b in zip(ca.values(), cb.values(), strict=True)),
        "gainedTerms": sum(
            y > x == 0 for x, y in zip(ca.values(), cb.values(), strict=True)
        ),
        "lostTerms": sum(
            x > 0 and y == 0 for x, y in zip(ca.values(), cb.values(), strict=True)
        ),
    }
    if targets:
        missing = targeted - ca.keys()
        if missing:
            raise ValueError(
                "Target absent from dictionary: " + ", ".join(sorted(missing))
            )
        pick = [dictionary[i]["canonical"] in targeted for i in range(len(dictionary))]
        result["target"] = {
            "n": len(targeted),
            "before": sum(
                len(c.findall(text))
                for flag, (c, _) in zip(pick, terms, strict=True)
                if flag
                for text in before.values()
            ),
            "after": sum(
                len(c.findall(text))
                for flag, (c, _) in zip(pick, terms, strict=True)
                if flag
                for text in after.values()
            ),
        }
    return result


def public(before, after):
    ref = fleurs.load(fleurs.manifest)
    x, y = bench.score(ref, before), bench.score(ref, after)
    meta = data("fleurs-groups")
    groups = {}
    for i, (group, _) in enumerate(meta):
        groups.setdefault(group, []).append(i)
    pairs = [
        (
            sum(sum(y[i][1:4]) - sum(x[i][1:4]) for i in g),
            sum(x[i][0] for i in g),
        )
        for g in groups.values()
    ]
    return {
        "before": bench.summarize(x),
        "after": bench.summarize(y),
        "paired": bench.paired(y, x),
        "clusterCI": slices.interval(pairs),
    }


if __name__ == "__main__":
    os.umask(0o077)
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("kind", choices=["public", "compare"])
    cli.add_argument("--before", type=Path, required=True)
    cli.add_argument("--after", type=Path, required=True)
    cli.add_argument("--dictionary", type=Path)
    cli.add_argument(
        "--targets", type=Path, help="Optional hotword file for target aggregates"
    )
    args = cli.parse_args()
    before, after = bench.load(args.before), bench.load(args.after)
    if args.kind == "public":
        result = public(before, after)
    else:
        if not args.dictionary:
            cli.error("--dictionary required")
        targets = args.targets.read_text().splitlines() if args.targets else ()
        result = contrast(
            before, after, json.loads(args.dictionary.read_text()), targets
        )
    print(json.dumps(result, indent=2))
