"""Review staged files, including content already in the Git index."""

import json
import re
import subprocess
from pathlib import Path

ALLOWED = re.compile(
    r"(?:[\w-]+\.md|scripts/(?:[\w-]+\.py|tiny\.c|requirements\.txt|README\.md)|\.gitignore|docs/(?:[\w-]+/)*[\w-]+\.md|results/(?:[\w-]+\.json|README\.md)|\.github/workflows/check\.yml)"
)
SENSITIVE = re.compile(
    r"/(?:Users|home|private/var)/|\bses_[\w-]{10,}|\b[\da-f]{8}-(?:[\da-f]{4}-){3}[\da-f]{12}\b|\b(?:ghp_|github_pat_|sk-)[\w-]{12,}|-----BEGIN [A-Z ]*PRIVATE KEY|\b[\w.+-]+@[\w.-]+\.[a-z]{2,}\b",
    re.IGNORECASE,
)


def numeric(value):
    if isinstance(value, dict):
        return all(
            re.fullmatch("[a-zA-Z][a-zA-Z0-9_-]*", k) and numeric(v)
            for k, v in value.items()
        )
    if isinstance(value, list):
        return all(map(numeric, value))
    return type(value) in (float, int) or value in ("TinyASR", "v4", "Dev", "Dev-10K")


def git(*args):
    return subprocess.check_output(["git", *args])


if __name__ == "__main__":
    files = git("ls-files", "-z", "--stage").decode().split("\0")[:-1]
    for entry in files:
        meta, name = entry.split("\t", 1)
        if not meta.startswith("100644 ") or not ALLOWED.fullmatch(name):
            raise SystemExit("Unexpected path or mode: " + name)
        text = git("show", ":" + name).decode()
        if SENSITIVE.search(text) or "\x00" in text:
            raise SystemExit("Review sensitive content: " + name)
        if Path(name).suffix == ".json" and not numeric(json.loads(text)):
            raise SystemExit("Review nonnumeric result: " + name)
    print(f"{len(files)} indexed files checked. Manual review still required.")
