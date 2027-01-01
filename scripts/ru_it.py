"""Compare TinyASR weights. Only FLEURS has independent reference text."""

import argparse
import json
import os
import random
import re
import sys
import tempfile
import wave
from array import array
from collections import Counter
from pathlib import Path

import bench
import fleurs
import peak
import slices
from report import data


def public(rows):
    old = data("fleurs-counts")
    comparisons = [("RU_IT", name) for name in old]
    parts = slices.analyse(data("fleurs-groups"), {**old, "RU_IT": rows}, comparisons)
    return {
        "summary": bench.summarize(rows),
        "digits": parts["digits"]["RU_IT"],
        "intervals": parts["intervals"],
        "betterTieWorse": {
            name: bench.paired(rows, other)["betterTieWorse"]
            for name, other in old.items()
        },
    }


def archive(path):
    with path.open() as f:
        rows = list(map(json.loads, f))
    ids = [Path(row["file"]).stem for row in rows]
    if not ids or len(set(ids)) != len(ids):
        raise ValueError("Missing recordings or duplicate stems")
    return rows, ids


def unique_entries(dictionary):
    return {entry["canonical"]: i for i, entry in enumerate(dictionary)}.values()


def dedup(hyp, dictionary):
    terms = bench.compile_terms(dictionary)
    counts = [sum(len(c.findall(text)) for text in hyp.values()) for c, _ in terms]
    return {
        "n": len(hyp),
        "canon": sum(counts),
        "dedup": sum(counts[i] for i in unique_entries(dictionary)),
    }


def features(text, terms):
    words = re.findall(r"[A-Za-zА-Яа-яЁё0-9]+(?:[-'][A-Za-zА-Яа-яЁё0-9]+)*", text)
    hits = {i: len(c.findall(text)) for i, (c, _) in enumerate(terms) if c.search(text)}
    variants = sum(len(p.findall(text)) for _, ps in terms for p in ps)
    return Counter(
        n=1,
        words=len(words),
        empty=int(not words),
        latin=sum(bool(re.search("[a-zA-Z]", w)) for w in words),
        canon=sum(hits.values()),
        withCanon=int(bool(hits)),
        patterns=variants,
        withPattern=int(bool(variants)),
    ), hits


def compare(rows, ids, hyp, dictionary):
    if set(ids) != hyp.keys():
        raise ValueError("Unpaired archive")
    terms = bench.compile_terms(dictionary)
    unique = unique_entries(dictionary)
    groups = {
        k: {m: Counter() for m in ["stock", "RU_IT", "changes"]}
        for k in ["all", "short", "long"]
    }
    seen = {}
    for row, key in zip(rows, ids, strict=True):
        a, b = row["text"], hyp[key]
        x, left = features(a, terms)
        y, right = features(b, terms)
        for label in ["all"] + (
            ["short"] if row["sec"] <= 26 else ["long"] if row["sec"] > 30 else []
        ):
            g = groups[label]
            for name, stats, hits in [("stock", x, left), ("RU_IT", y, right)]:
                g[name].update(stats)
                # The historical dictionary counts matches per entry, but
                # measures vocabulary breadth by unique canonical spelling.
                seen.setdefault((label, name), set()).update(
                    dictionary[i]["canonical"] for i in hits
                )
            g["changes"].update(
                stockDedup=sum(left.get(i, 0) for i in unique),
                ruItDedup=sum(right.get(i, 0) for i in unique),
                recovered=int(x["empty"] > y["empty"]),
                lost=int(y["empty"] > x["empty"]),
                moreCanon=int(y["canon"] > x["canon"]),
                lessCanon=int(y["canon"] < x["canon"]),
                sameWords=int(bench.parse(a)[0] == bench.parse(b)[0]),
            )
    for (label, name), values in seen.items():
        groups[label][name]["distinct"] = len(values)
    return groups


def rescue(rows, ids, hyp):
    if set(ids) != hyp.keys():
        raise ValueError("Unpaired archive")
    silent, controls = peak.select(
        [dict(r, text=hyp[k]) for r, k in zip(rows, ids, strict=True)]
    )
    patched = fleurs.tiny(silent + controls, runtime=fleurs.base / "patched")
    return {
        name: {
            "n": len(paths),
            "empty": sum(peak.empty(patched[p.stem]) for p in paths),
            "changed": sum(patched[p.stem] != hyp[p.stem] for p in paths),
        }
        for name, paths in [("empty", silent), ("control", controls)]
    }


def noise_control():
    rng = random.Random(42)
    with tempfile.TemporaryDirectory(dir=fleurs.base) as tmp:
        paths = []
        for seconds in (1, 2, 4):
            for peak_value in (0, 32, 328, 3277):
                path = Path(tmp) / f"{seconds}-{peak_value}.wav"
                with wave.open(str(path), "wb") as stream:
                    stream.setparams((1, 2, 16000, 0, "NONE", ""))
                    samples = array(
                        "h",
                        (
                            rng.randint(-peak_value, peak_value)
                            for _ in range(seconds * 16000)
                        ),
                    )
                    if sys.byteorder != "little":
                        samples.byteswap()
                    stream.writeframes(samples.tobytes())
                paths.append(path)
        result = {"n": len(paths)}
        for name in ["ru-it", "patched"]:
            output = fleurs.tiny(paths, runtime=fleurs.base / name)
            result[name] = sum(not peak.empty(t) for t in output.values())
        return result


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action", choices=["public", "infer", "compare", "rescue", "noise"]
    )
    parser.add_argument("--archive", type=Path)
    parser.add_argument("--dictionary", type=Path)
    parser.add_argument("--runtime", type=Path, default=fleurs.base / "ru-it")
    parser.add_argument("--phrases", type=Path, help="UTF-8 list, one hotword per line")
    parser.add_argument(
        "--score", default="0", help="Hotword bonus; 0 uses runtime default"
    )
    parser.add_argument(
        "--hyp", type=Path, help="Existing hypotheses for compare or rescue"
    )
    parser.add_argument("--out", type=Path, help="New local hypothesis JSONL")
    args = parser.parse_args()
    base = fleurs.base
    out = args.out or base / "private-ru-it.jsonl"
    if args.action == "noise":
        result = noise_control()
    elif args.action == "public":
        rows = bench.score(
            bench.load(fleurs.manifest), bench.load(args.hyp or base / "ru-it.jsonl")
        )
        result = dict(rows=rows, **public(rows))
    else:
        if not args.archive:
            parser.error("--archive required")
        rows, ids = archive(args.archive)
        if args.action == "infer":
            if out.exists() or out.suffix != ".jsonl" or out.resolve().parent != base:
                parser.error("Choose an unused .jsonl filename inside .local")
            paths = [Path(r["file"]).expanduser().resolve(strict=True) for r in rows]
            flags = (args.phrases.resolve(), args.score) if args.phrases else ()
            hyp = fleurs.tiny(paths, runtime=args.runtime, args=flags)
            fleurs.write(out, hyp)
            result = {"n": len(rows)}
        elif args.action == "rescue":
            result = rescue(rows, ids, bench.load(args.hyp or out))
        else:
            if not args.dictionary:
                parser.error("--dictionary required")
            result = compare(
                rows,
                ids,
                bench.load(args.hyp or out),
                json.loads(args.dictionary.read_text()),
            )
    print(json.dumps(result, indent=None if args.action == "public" else 2))
