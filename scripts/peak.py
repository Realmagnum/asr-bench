"""Local TinyASR peak normalization study. Print aggregate counts only."""

import argparse
import json
import re
import sys
from array import array
from pathlib import Path
from statistics import median

from fleurs import base, tiny


def empty(text):
    return not re.search("[a-zа-яё0-9]", text, re.IGNORECASE)


def normalize(data):
    if sys.byteorder != "little":
        raise RuntimeError("Expected little-endian PCM")
    samples = array("f", data)
    peak = max(map(abs, samples))
    gain = 10 ** (-3 / 20) / peak if peak else 1
    return array("f", (x * gain for x in samples)).tobytes(), peak


def select(rows):
    silent, controls = [], []
    for row in rows:
        path = Path(row["file"]).expanduser().resolve(strict=True)
        (silent if empty(row["text"]) else controls).append(path)
    n = len(silent)
    if not n or len(controls) < n:
        raise ValueError("Need empty results and at least as many controls")
    return silent, [controls[int((i + 0.5) * len(controls) / n)] for i in range(n)]


def measure(rows, runtime=None):
    silent, controls = select(rows)
    paths = silent + controls
    peaks = []

    def adjust(data):
        normalized, peak = normalize(data)
        peaks.append(peak)
        return normalized

    runtime = runtime or base
    before = tiny(paths, runtime=runtime)
    after = tiny(paths, transform=adjust, runtime=runtime)
    result = {}
    for label, group, levels in [
        ("empty", silent, peaks[: len(silent)]),
        ("control", controls, peaks[len(silent) :]),
    ]:
        pairs = [(before[p.stem], after[p.stem]) for p in group]
        if any(empty(a) != (label == "empty") for a, b in pairs):
            raise ValueError("Baseline empty status changed; review selection")
        result[label] = {
            "n": len(group),
            "empty_before": sum(empty(a) for a, b in pairs),
            "empty_after": sum(empty(b) for a, b in pairs),
            "changed": sum(a != b for a, b in pairs),
            "median_peak": median(levels),
        }
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("manifest", type=Path)
    cli.add_argument(
        "--runtime", type=Path, help="TinyASR working directory; default .local"
    )
    args = cli.parse_args()
    with args.manifest.open() as f:
        result = measure(
            map(json.loads, f), args.runtime.resolve() if args.runtime else None
        )
    print(json.dumps(result, indent=2))
