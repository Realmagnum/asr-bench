#!/usr/bin/env python3
"""Word-level confidence of TinyASR: does the model's per-token log-probability flag wrong words?

Needs a local tinyasr-server build whose `verbose_json` words carry `lp_mean`, `lp_min`, `lp_last`,
`lp_alpha` and `lp_n`. Every clip is sent twice, without and with the hotword prompt. Each recognized word is
labelled correct or wrong by aligning it to the reference, and each signal is measured by how well it
separates the two groups. Values are natural-log probabilities: the closer to 0, the more confident the
model; a word is flagged when the value is below a threshold.

Only numeric aggregates go to the results file, merged under `--name`. Per-word rows with text are written
to the private file given with `--dump`.
"""

import argparse
import http.client
import json
import math
import random
import re
import statistics
import uuid
from pathlib import Path
from urllib.parse import urlparse

import bench
from rapidfuzz.distance import Levenshtein as lev

SIGNALS = ("mean", "min", "last", "alpha")
FLAG_RATES = {"r5": 0.05, "r10": 0.1, "r20": 0.2}
THRESHOLDS = {"t0_5": -0.5, "t1": -1.0, "t2": -2.0, "t3": -3.0}
MODES = ("plain", "hints")


class Client:
    def __init__(self, url):
        parsed = urlparse(url)
        if parsed.hostname not in ("127.0.0.1", "localhost"):
            raise ValueError("only local servers are supported")
        self.host = parsed.hostname
        self.port = parsed.port or 80
        self.base = parsed.path.rstrip("/")

    def words(self, path, prompt):
        boundary = "----logp-eval-" + uuid.uuid4().hex
        parts = [f'--{boundary}\r\nContent-Disposition: form-data; name="response_format"\r\n\r\nverbose_json\r\n'.encode()]
        if prompt:
            parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="prompt"\r\n\r\n{prompt}\r\n'.encode())
        parts.append(
            (
                f'--{boundary}\r\nContent-Disposition: form-data; name="file"; '
                f'filename="clip{path.suffix}"\r\nContent-Type: application/octet-stream\r\n\r\n'
            ).encode()
            + path.read_bytes()
            + b"\r\n"
        )
        parts.append(f"--{boundary}--\r\n".encode())
        conn = http.client.HTTPConnection(self.host, self.port, timeout=300)
        conn.request(
            "POST",
            self.base + "/v1/audio/transcriptions",
            b"".join(parts),
            {"Content-Type": f"multipart/form-data; boundary={boundary}"},
        )
        response = conn.getresponse()
        raw = response.read()
        conn.close()
        if response.status != 200:
            raise RuntimeError(f"HTTP {response.status}: {raw[:200]!r}")
        return json.loads(raw)["words"]


def tokens(text):
    """The benchmark's words: lowercase, without punctuation."""
    return bench.WORD.findall(text.lower().replace("ё", "е"))


def pct(part, whole):
    return round(100.0 * part / whole, 2) if whole else None


def auroc(suspicious_wrong, suspicious_correct):
    """Chance that a wrong word looks at least as suspicious as a correct one; ties count half."""
    if not suspicious_wrong or not suspicious_correct:
        return None
    ranked = sorted([(value, 1) for value in suspicious_wrong] + [(value, 0) for value in suspicious_correct])
    rank_sum, i = 0.0, 0
    while i < len(ranked):
        j = i
        while j < len(ranked) and ranked[j][0] == ranked[i][0]:
            j += 1
        rank_sum += (i + 1 + j) / 2.0 * sum(label for _, label in ranked[i:j])
        i = j
    n1, n0 = len(suspicious_wrong), len(suspicious_correct)
    return round((rank_sum - n1 * (n1 + 1) / 2.0) / (n1 * n0), 4)


def rounded(value):
    return round(value, 3) if value is not None else None


def flag_counts(flagged, words):
    """Precision and recall of a flag among the words that have a label."""
    hit = sum(1 for r in flagged if r["label"])
    wrong = sum(1 for r in words if r["label"])
    base = pct(wrong, len(words))
    precision = pct(hit, len(flagged))
    return {
        "flagged": pct(len(flagged), len(words)),
        "precision": precision,
        "recall": pct(hit, wrong),
        "lift": round(precision / base, 2) if precision and base else None,
    }


def thresholds(words):
    """Flags from a share of the most suspicious words and from fixed log-probability cut-offs."""
    out = {"atFlagRate": {}, "atThreshold": {}}
    for signal in SIGNALS:
        ranked = sorted(words, key=lambda r: r["lp_" + signal])
        for name, share in FLAG_RATES.items():
            cut = ranked[max(0, math.ceil(share * len(ranked)) - 1)]["lp_" + signal]
            out["atFlagRate"].setdefault(name, {})[signal] = flag_counts([r for r in ranked if r["lp_" + signal] <= cut], words)
        for name, value in THRESHOLDS.items():
            out["atThreshold"].setdefault(name, {})[signal] = flag_counts([r for r in ranked if r["lp_" + signal] < value], words)
    return out


def per_clip_flags(clips, words, share):
    """The least confident share of every clip's words, flagged one clip at a time, as a dictation client would."""
    flagged = []
    for rows in clips.values():
        ranked = sorted((r for r in rows if r["label"] is not None), key=lambda r: r["lp_alpha"])
        if ranked:
            flagged.extend(ranked[: max(1, math.ceil(share * len(ranked)))])
    return flag_counts(flagged, words)


def interval(clips, resamples=300):
    """95% interval of the alpha AUROC when clips are resampled with replacement (fixed seed)."""
    groups = [[r for r in rows if r["label"] is not None] for rows in clips.values()]
    groups = [group for group in groups if group]
    if len(groups) < 2:
        return None
    rng, values = random.Random(1), []
    for _ in range(resamples):
        sample = [r for group in (rng.choice(groups) for _ in groups) for r in group]
        value = auroc([-r["lp_alpha"] for r in sample if r["label"]], [-r["lp_alpha"] for r in sample if not r["label"]])
        if value is not None:
            values.append(value)
    if not values:
        return None
    values.sort()
    return {"low": values[int(0.025 * len(values))], "high": values[min(len(values) - 1, int(0.975 * len(values)))]}


def measure(rows, clips, ref_words, errors):
    """Aggregates for one dataset and mode."""
    words = [r for r in rows if r["label"] is not None]
    wrong = [r for r in words if r["label"]]
    correct = [r for r in words if not r["label"]]
    out = {
        "clips": len(clips),
        "refWords": ref_words,
        **errors,
        "wer": pct(sum(errors.values()), ref_words),
        "hypWords": len(words),
        "wrong": len(wrong),
        "wrongRate": pct(len(wrong), len(words)),
        "auroc": {s: auroc([-r["lp_" + s] for r in wrong], [-r["lp_" + s] for r in correct]) for s in SIGNALS},
        "median": {
            s: {
                "correct": rounded(statistics.median(r["lp_" + s] for r in correct)) if correct else None,
                "wrong": rounded(statistics.median(r["lp_" + s] for r in wrong)) if wrong else None,
            }
            for s in SIGNALS
        },
    }
    out.update(thresholds(words))
    out["perClip"] = {name: per_clip_flags(clips, words, share) for name, share in FLAG_RATES.items() if name != "r5"}
    out["ci95"] = interval(clips)
    terms = [r for r in words if r["term"]]
    out["termWords"] = {"n": len(terms)}
    if terms:
        out["termWords"].update(
            wrong=len([r for r in terms if r["label"]]),
            auroc={s: auroc([-r["lp_" + s] for r in terms if r["label"]], [-r["lp_" + s] for r in terms if not r["label"]]) for s in SIGNALS},
            atThreshold={name: {s: flag_counts([r for r in terms if r["lp_" + s] < value], terms) for s in SIGNALS} for name, value in THRESHOLDS.items()},
        )
    scored = []
    for clip_rows in clips.values():
        labelled = [r for r in clip_rows if r["label"] is not None]
        if labelled:
            scored.append((min(r["lp_alpha"] for r in labelled), any(r["label"] for r in labelled)))
    with_error = [value for value, bad in scored if bad]
    out["clip"] = {
        "n": len(scored),
        "withWrong": len(with_error),
        "aurocMinAlpha": auroc([-v for v in with_error], [-v for v, bad in scored if not bad]),
    }
    return out


def label_clip(reference, words, patterns, dataset, clip, mode):
    """One row per recognized word, the reference's word count and the error counts of the clip."""
    hyp, owner = [], []
    for index, word in enumerate(words):
        found = tokens(word["word"])
        hyp.extend(found)
        owner.extend([index] * len(found))
    ref = tokens(reference)
    edits = lev.editops(ref, hyp)
    wrong_words = {owner[edit.dest_pos] for edit in edits if edit.tag != "delete"}
    text, spans, start = " ".join(word["word"] for word in words), [], 0
    for word in words:
        spans.append((start, start + len(word["word"])))
        start += len(word["word"]) + 1
    term_words = set()
    for pattern in patterns:
        for match in pattern.finditer(text):
            term_words.update(i for i, (a, b) in enumerate(spans) if a < match.end() and b > match.start())
    rows = []
    for index, word in enumerate(words):
        rows.append(
            {
                "dataset": dataset,
                "clip": clip,
                "mode": mode,
                "word": index,
                "label": int(index in wrong_words) if owner.count(index) else None,
                "term": int(index in term_words),
                "text": word["word"],
                **{"lp_" + s: word.get("lp_" + s) for s in SIGNALS},
                "lp_n": word.get("lp_n"),
            }
        )
    return rows, len(ref), {tag: sum(1 for edit in edits if edit.tag == tag) for tag in ("replace", "delete", "insert")}


def occurrences(text, patterns):
    return [len(pattern.findall(text)) for pattern in patterns]


def run(client, name, clips, prompt, patterns, dump):
    result, texts = {}, {}
    for mode, hotwords in zip(MODES, (None, prompt)):
        rows, by_clip, ref_words = [], {}, 0
        errors = {tag: 0 for tag in ("replace", "delete", "insert")}
        for clip, (path, reference) in enumerate(clips):
            words = client.words(path, hotwords)
            new, count, found = label_clip(reference, words, patterns, name, clip, mode)
            rows.extend(new)
            by_clip[clip] = new
            ref_words += count
            for tag in errors:
                errors[tag] += found[tag]
            texts[mode, clip] = " ".join(word["word"] for word in words)
            for row in new:
                dump.write(json.dumps(row, ensure_ascii=False) + "\n")
        result[mode] = measure(rows, by_clip, ref_words, errors)
    added = kept = 0
    for clip, (_, reference) in enumerate(clips):
        for base, hinted, truth in zip(occurrences(texts["plain", clip], patterns), occurrences(texts["hints", clip], patterns), occurrences(reference, patterns)):
            added += max(0, hinted - base)
            kept += min(max(0, hinted - base), truth)
    # Term occurrences the prompt added, and how many of them the reference has: the earlier review's numbers.
    result["hints"]["hintAdded"], result["hints"]["hintKept"] = added, kept
    return result


def compact(value):
    """Drop `None` (not applicable): the public results hold numbers only."""
    if isinstance(value, dict):
        return {k: compact(v) for k, v in value.items() if v is not None}
    if isinstance(value, list):
        return [compact(v) for v in value]
    return value


def first_nonnumeric(value, path=""):
    """Path of the first value or key that may not be published, if any."""
    if isinstance(value, dict):
        for key, item in value.items():
            if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*", key):
                return f"{path}.{key} (key)"
            found = first_nonnumeric(item, f"{path}.{key}")
            if found:
                return found
        return None
    if isinstance(value, list):
        return next((found for i, item in enumerate(value) if (found := first_nonnumeric(item, f"{path}[{i}]"))), None)
    return None if type(value) in (float, int) else f"{path} ({type(value).__name__})"


def datasets_of(args):
    datasets = {}
    if args.fleurs:
        reference = bench.load(args.fleurs / "ref.jsonl")
        datasets["fleurs"] = [(args.fleurs / f"{key}.wav", text) for key, text in sorted(reference.items())]
    if args.review:
        audio = json.loads((args.review / "data" / "audio.json").read_text(encoding="utf8"))
        notes = json.loads((args.review / "annotations" / "review.json").read_text(encoding="utf8"))
        datasets["review"] = [
            (Path(audio[key]), note["text"])
            for key, note in sorted(notes.items())
            if note["status"] == "verified" and note["text"].strip()
        ]
        recordings = args.review / "recordings"
        datasets["terms"] = [
            (recordings / row["file"], row["term"])
            for row in map(json.loads, recordings.joinpath("recordings.jsonl").read_text(encoding="utf8").splitlines())
            if row["file"]
        ]
    if args.limit:
        datasets = {name: clips[: args.limit] for name, clips in datasets.items()}
    return datasets


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--name", required=True, help="label of the model, a key in the results file")
    parser.add_argument("--fleurs", type=Path, help="directory with ref.jsonl and NNNN.wav")
    parser.add_argument("--review", type=Path, help="review directory: data/, annotations/, recordings/")
    parser.add_argument("--prompt-file", type=Path, required=True, help="hotwords, one per line")
    parser.add_argument("--out", type=Path, default=Path("results/word-confidence.json"))
    parser.add_argument("--dump", type=Path, required=True, help="private per-word JSONL with text")
    parser.add_argument("--limit", type=int, help="clips per dataset, for a smoke run")
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*", args.name):
        raise SystemExit("--name must be a plain identifier")
    here, local = Path.cwd().resolve(), Path(".local").resolve()
    if args.dump.resolve().is_relative_to(here) and not args.dump.resolve().is_relative_to(local):
        raise SystemExit("--dump must stay outside the repository or under .local")
    datasets = datasets_of(args)
    if not datasets:
        raise SystemExit("nothing to run: give --fleurs and/or --review")
    terms = [line.strip() for line in args.prompt_file.read_text(encoding="utf8").splitlines() if line.strip()]
    prompt = ", ".join(terms)
    patterns = [canonical for canonical, _ in bench.compile_terms([{"canonical": term, "patterns": []} for term in terms])]
    client, result = Client(args.base_url), {}
    args.dump.parent.mkdir(parents=True, exist_ok=True)
    with args.dump.open("w", encoding="utf8") as dump:
        for name, clips in datasets.items():
            result[name] = run(client, name, clips, prompt, patterns, dump)
    data = json.loads(args.out.read_text(encoding="utf8")) if args.out.exists() else {}
    data[args.name] = compact(result)
    offending = first_nonnumeric(data)
    if offending:
        raise SystemExit("the results must hold numbers only, found " + offending)
    args.out.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    for name, part in result.items():
        for mode in MODES:
            cell = part[mode]
            print(name, mode, {k: cell[k] for k in ("clips", "hypWords", "wrong", "wer")}, "auroc", cell["auroc"])


if __name__ == "__main__":
    main()
