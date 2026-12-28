"""Check every public FLEURS row after local inference, without printing text."""

from bench import load, score
from report import data

if __name__ == "__main__":
    expected = data("fleurs-counts")
    ref = load(".local/ref.jsonl")
    failed = False
    for model, name in [
        ("stock_v3", "v3"),
        ("stock_v4", "v4"),
        ("dev", "dev"),
        ("dev10k", "dev10k"),
        ("TinyASR", "tiny"),
    ]:
        rows = score(ref, load(f".local/{name}.jsonl"))
        errors = sum(a != b for a, b in zip(rows, expected[model], strict=True))
        print(f"{model}: {errors} different rows / {len(rows)}")
        failed |= errors > 0
    raise SystemExit(int(failed))
