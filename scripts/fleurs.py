"""Prepare verified FLEURS ru_ru dev and run a local recognizer."""

import argparse
import hashlib
import json
import os
import struct
import subprocess as sp
import tarfile
import time
from pathlib import Path

from bench import load, score, summarize

base = Path(".local").resolve()
manifest = base / "ref.jsonl"
hashes = {
    "dev.tsv": "25d9dc88a7533fc0f303354a8e6d3c8186c557229c9a0024487090a11226171e",
    "dev.tar.gz": "4dc533cd0f312f749bd6d0fe968f3183288d938e07ed97dc141d9f10570457f9",
}


def write(path, texts):
    with path.open("w", encoding="utf8") as f:
        for key, text in texts.items():
            print(json.dumps({"id": key, "text": text}, ensure_ascii=False), file=f)


def prepare():
    for name, digest in hashes.items():
        with (base / name).open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != digest:
                raise ValueError("Check download: " + name)
    refs = sorted(
        [s.split("\t") for s in (base / "dev.tsv").read_text().splitlines()],
        key=lambda r: r[1],
    )
    if len(refs) != 356 or len({r[1] for r in refs}) != 356:
        raise ValueError("Unexpected dataset")
    with tarfile.open(base / "dev.tar.gz") as tar:
        members = {m.name: m for m in tar if m.isfile()}
        for i, row in enumerate(refs):
            with tar.extractfile(members["dev/" + row[1]]) as audio:
                sp.run(
                    [
                        "ffmpeg",
                        "-v",
                        "error",
                        "-y",
                        "-i",
                        "pipe:0",
                        "-ar",
                        "16000",
                        "-ac",
                        "1",
                        "-c:a",
                        "pcm_s16le",
                        base / f"{i:04}.wav",
                    ],
                    input=audio.read(),
                    check=True,
                )
    write(manifest, {f"{i:04}": r[2] for i, r in enumerate(refs)})


def pcm(path):
    return sp.check_output(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-i",
            path,
            "-ar",
            "16000",
            "-ac",
            "1",
            "-af",
            "aformat=sample_fmts=s16",
            "-f",
            "f32le",
            "-",
        ]
    )


def tiny(paths, *, transform=None, runtime=base, args=()):
    result = {}
    with sp.Popen(
        ["./tiny", *map(str, args)], cwd=runtime, stdin=sp.PIPE, stdout=sp.PIPE
    ) as p:
        for path in paths:
            data = pcm(path)
            if not data or path.stem in result:
                raise ValueError("Empty audio or duplicate filename stem")
            if transform:
                data = transform(data)
            p.stdin.write(struct.pack("<I", len(data) // 4) + data)
            p.stdin.flush()
            words = []
            while True:
                line = p.stdout.readline()
                if not line:
                    raise RuntimeError("Incomplete TinyASR response")
                if line.startswith(b"#"):
                    break
                words.extend(json.loads(line))
            result[path.stem] = " ".join(w["text"].strip() for w in words).strip()
        p.stdin.close()
        if p.wait():
            raise RuntimeError("TinyASR failed")
    return result


def giga(paths, cli, model):
    listing = base / "batch.txt"
    listing.write_text("".join(str(p) + "\n" for p in paths))
    output = sp.check_output(
        [
            cli,
            "-m",
            model,
            "--timestamps",
            "none",
            "--batch",
            listing,
            "--batch-jsonl",
            "--batch-size",
            "4",
        ],
        text=True,
    )
    result = {}
    for row in map(json.loads, output.splitlines()):
        if row.get("type") == "batch_header":
            continue
        key = Path(row["file"]).stem
        if key in result or not isinstance(row["text"], str):
            raise ValueError("Invalid batch output")
        result[key] = row["text"]
    return result


if __name__ == "__main__":
    os.umask(0o077)
    base.mkdir(exist_ok=True)
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=["prepare", "tiny", "giga"])
    cli.add_argument("--cli", default="transcribe-cli")
    cli.add_argument("--model")
    cli.add_argument(
        "--runtime",
        type=Path,
        default=base,
        help="TinyASR binary and weights directory",
    )
    cli.add_argument("--out", default="hyp.jsonl")
    cli.add_argument(
        "--phrases", type=Path, help="UTF-8 hotword list, one phrase per line"
    )
    cli.add_argument(
        "--score", default="0", help="Hotword bonus; 0 uses runtime default"
    )
    args = cli.parse_args()
    if args.phrases and args.action != "tiny":
        cli.error("--phrases requires tiny")
    if args.action == "prepare":
        prepare()
    else:
        if args.action == "giga" and not args.model:
            cli.error("Specify --model")
        dest = base / args.out
        if dest.parent != base or dest.suffix != ".jsonl" or dest.exists():
            cli.error("Choose an unused .jsonl filename inside .local")
        ref = load(manifest)
        paths = [base / (k + ".wav") for k in sorted(ref)]
        start = time.monotonic()
        hyp = (
            tiny(
                paths,
                runtime=args.runtime,
                args=(args.phrases.resolve(), args.score) if args.phrases else (),
            )
            if args.action == "tiny"
            else giga(paths, args.cli, args.model)
        )
        elapsed = time.monotonic() - start
        result = summarize(score(ref, hyp))
        write(dest, hyp)
        print(json.dumps(dict(result, pipeline_seconds=elapsed), indent=2))
