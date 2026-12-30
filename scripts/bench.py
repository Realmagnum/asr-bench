"""Local RU/EN ASR scoring. No transcript or record ID in output."""

import argparse
import json
import random
import re
from collections import Counter
from pathlib import Path

from rapidfuzz.distance import Levenshtein as lev

WORD = re.compile("[a-zа-я0-9]+")


def load(path):
    rows = {}
    for line in Path(path).read_text(encoding="utf8").splitlines():
        r = json.loads(line)
        if not isinstance(r["id"], str) or not r["id"] or r["id"] in rows:
            raise ValueError("Missing or duplicate ID")
        if not isinstance(r["text"], str):
            raise TypeError("Expected text, use empty string for silence")
        rows[r["id"]] = r["text"]
    if not rows:
        raise ValueError("Empty corpus")
    return rows


def parse(text):
    text = text.lower().replace("ё", "е")
    matches = list(WORD.finditer(text))
    marks = {
        i: text[w.end()]
        for i, w in enumerate(matches)
        if w.end() < len(text) and text[w.end()] in ",.?!"
    }
    return [w.group() for w in matches], marks


def counts(ref, hyp):
    a, left = parse(ref)
    b, right = parse(hyp)
    edits = lev.editops(a, b)
    ops = Counter(x.tag for x in edits)
    tp = sum(
        left.get(block.a + i) == right.get(block.b + i) and block.a + i in left
        for block in edits.as_matching_blocks()
        for i in range(block.size)
    )
    chars = "".join(a)
    return [
        len(a),
        ops["replace"],
        ops["delete"],
        ops["insert"],
        len(chars),
        lev.distance(chars, "".join(b)),
        len(left),
        len(right),
        tp,
        int(not b),
    ]


def summarize(rows):
    if not rows or any(
        len(r) != 10
        or any(type(x) is not int or x < 0 for x in r)
        or r[1] + r[2] > r[0]
        or r[8] > min(r[6:8])
        or r[9] > 1
        for r in rows
    ):
        raise ValueError("Invalid count matrix")
    n, s, d, i, c, ce, p, h, tp, empty = map(sum, zip(*rows))
    if not n or not c:
        raise ValueError("No supported reference tokens")
    return {
        "items": len(rows),
        "words": n,
        "chars": c,
        "replace": s,
        "delete": d,
        "insert": i,
        "ce": ce,
        "WER": 100 * (s + d + i) / n,
        "CER": 100 * ce / c,
        "empty": empty,
        "exact": sum(not sum(r[1:4]) for r in rows),
        "punctF1": 200 * tp / (p + h) if p + h else None,
    }


def paired(x, y):
    if len(x) != len(y) or any((a[0], a[4]) != (b[0], b[4]) for a, b in zip(x, y)):
        raise ValueError("Unpaired inputs")
    pairs = [(sum(a[1:4]) - sum(b[1:4]), a[0]) for a, b in zip(x, y)]
    rng = random.Random(42)
    samples = []
    for _ in range(3000):
        delta, words = zip(*rng.choices(pairs, k=len(pairs)))
        if sum(words):
            samples.append(100 * sum(delta) / sum(words))
    samples.sort()
    return {
        "deltaCI": [
            samples[int(0.025 * len(samples))],
            samples[-1 - int(0.025 * len(samples))],
        ],
        "betterTieWorse": [
            sum((d > 0) - (d < 0) == s for d, _ in pairs) for s in (-1, 0, 1)
        ],
    }


def score(ref, hyp):
    if ref.keys() != hyp.keys():
        raise ValueError("Different ID sets; incomplete run")
    return [counts(ref[k], hyp[k]) for k in sorted(ref)]


def compile_terms(dictionary):
    def pattern(s):
        if not s.strip():
            raise ValueError("Empty pattern")

        def edge(ch):
            return "[a-z0-9]" if ch.isascii() and ch.isalnum() else "[а-яёa-z0-9]"

        return re.compile(
            "(?<!"
            + edge(s[0])
            + ")"
            + re.escape(s).replace(r"\ ", r"\s+")
            + "(?!"
            + edge(s[-1])
            + ")",
            re.IGNORECASE,
        )

    return [
        (
            pattern(t["canonical"]),
            [pattern(p) for p in t["patterns"] if len(p.strip()) >= 3],
        )
        for t in dictionary
    ]


def private(hyp, dictionary):
    terms = compile_terms(dictionary)
    totals = Counter(items=len(hyp))
    for text in hyp.values():
        words = re.findall(r"[a-zа-яё0-9]+(?:[-'][a-zа-яё0-9]+)*", text, re.IGNORECASE)
        canon = sum(len(c.findall(text)) for c, _ in terms)
        variants = sum(len(p.findall(text)) for _, ps in terms for p in ps)
        totals.update(
            words=len(words),
            empty=int(not words),
            canon=canon,
            patterns=variants,
            withCanon=int(bool(canon)),
            withPattern=int(bool(variants)),
        )
    return totals


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("hyp")
    group = cli.add_mutually_exclusive_group(required=True)
    group.add_argument("--ref")
    group.add_argument("--dictionary")
    cli.add_argument("--baseline")
    args = cli.parse_args()
    hyp = load(args.hyp)
    if args.ref:
        ref = load(args.ref)
        rows = score(ref, hyp)
        result = summarize(rows)
        if args.baseline:
            result.update(paired(rows, score(ref, load(args.baseline))))
    else:
        if args.baseline:
            cli.error("--baseline needs --ref")
        result = private(hyp, json.loads(Path(args.dictionary).read_text()))
    print(json.dumps(result, indent=2))
