"""Compare uncached and cached TinyASR server builds over HTTP.

Uses only Python's standard library. Prints JSON (numeric values), never transcripts.
The two servers must already be running against the same model and settings.
"""

import argparse
import http.client
import json
import os
import statistics
import time
import uuid
import wave
from pathlib import Path
from urllib.parse import urlencode, urlparse


def multipart(path, prompt, boundary):
    audio = path.read_bytes()
    parts = [
        f'--{boundary}\r\nContent-Disposition: form-data; name="prompt"\r\n\r\n{prompt}\r\n'.encode(),
        (
            f'--{boundary}\r\nContent-Disposition: form-data; name="file"; '
            'filename="clip.wav"\r\nContent-Type: audio/wav\r\n\r\n'
        ).encode()
        + audio
        + b"\r\n",
        f"--{boundary}--\r\n".encode(),
    ]
    return b"".join(parts)


class Client:
    def __init__(self, url):
        parsed = urlparse(url)
        if parsed.hostname not in ("127.0.0.1", "localhost"):
            raise ValueError("only local servers are supported")
        self.host = parsed.hostname
        self.port = parsed.port or 80
        self.base = parsed.path.rstrip("/")

    def transcribe(self, path, prompt):
        boundary = "----cache-eval-" + uuid.uuid4().hex
        body = multipart(path, prompt, boundary)
        started = time.perf_counter()
        conn = http.client.HTTPConnection(self.host, self.port, timeout=120)
        conn.request(
            "POST",
            self.base + "/v1/audio/transcriptions",
            body,
            {"Content-Type": f"multipart/form-data; boundary={boundary}"},
        )
        response = conn.getresponse()
        raw = response.read()
        elapsed = time.perf_counter() - started
        conn.close()
        if response.status != 200:
            raise RuntimeError(f"HTTP {response.status}: {raw[:200]!r}")
        return elapsed, json.loads(raw)["text"]

    def stream(self, path, prompt):
        with wave.open(str(path), "rb") as source:
            if (
                source.getframerate(),
                source.getnchannels(),
                source.getsampwidth(),
            ) != (16000, 1, 2):
                raise ValueError("stream eval expects 16 kHz mono PCM16 WAV")
            pcm = source.readframes(source.getnframes())
        query = urlencode(
            {
                "lang": "ru",
                "format": "pcm_s16le",
                "sample_rate": 16000,
                "chunk_ms": 320,
                "prompt": prompt,
            }
        )
        conn = http.client.HTTPConnection(self.host, self.port, timeout=120)
        conn.request(
            "POST",
            self.base + "/v1/audio/stream?" + query,
            pcm,
            {
                "Content-Type": "application/octet-stream",
                "Content-Length": str(len(pcm)),
            },
        )
        response = conn.getresponse()
        raw = response.read()
        conn.close()
        if response.status != 200:
            raise RuntimeError(f"stream HTTP {response.status}: {raw[:200]!r}")
        lines = [json.loads(line) for line in raw.decode().splitlines() if line.strip()]
        return next(line["text"] for line in lines if line.get("type") == "done")


def synthetic_prompt(terms):
    if terms == 0:
        return ""
    return ", ".join(f"CacheTerm{i:05d}" for i in range(terms))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--baseline", required=True, help="URL of the uncached server")
    cli.add_argument("--cached", required=True, help="URL of the cached server")
    cli.add_argument("--wav", type=Path, required=True)
    cli.add_argument("--repeats", type=int, default=10)
    cli.add_argument(
        "--prompt-file", type=Path, help="Optional local hotword list, one per line"
    )
    cli.add_argument("--prompt-label", default="local")
    cli.add_argument(
        "--fleurs-dir",
        type=Path,
        help="Optional four-digit WAV directory for equality check",
    )
    args = cli.parse_args()
    baseline = Client(args.baseline)
    cached = Client(args.cached)
    for _ in range(2):
        baseline.transcribe(args.wav, "")
        cached.transcribe(args.wav, "")
    with wave.open(str(args.wav)) as stream:
        seconds = stream.getnframes() / stream.getframerate()
    cases = {
        "none": (0, synthetic_prompt(0)),
        "synthetic222": (222, synthetic_prompt(222)),
        "synthetic2000": (2000, synthetic_prompt(2000)),
        "synthetic10000": (10000, synthetic_prompt(10000)),
    }
    if args.prompt_file:
        text = args.prompt_file.read_text(encoding="utf8")
        terms = [line.strip() for line in text.splitlines() if line.strip()]
        if not terms:
            raise ValueError("empty prompt file")
        cases[args.prompt_label] = (len(terms), ", ".join(terms))
    result = {"audioSeconds": round(seconds, 3), "repeats": args.repeats, "cases": {}}
    for name, (count, prompt) in cases.items():
        base_times, base_text, cached_times, cached_text = [], [], [], []
        for _ in range(args.repeats):
            elapsed, text = baseline.transcribe(args.wav, prompt)
            base_times.append(elapsed)
            base_text.append(text)
            if len(base_text) == 1:
                # The cached server's first call is the cold miss for this key.
                first = cached.transcribe(args.wav, prompt)
                cached_times.append(first[0])
                cached_text.append(first[1])
            else:
                elapsed, text = cached.transcribe(args.wav, prompt)
                cached_times.append(elapsed)
                cached_text.append(text)
        same = int(len(set(base_text + cached_text)) == 1)
        result["cases"][name] = {
            "terms": count,
            "baselineFirst": round(base_times[0], 4),
            "baselineWarmMedian": round(statistics.median(base_times), 4),
            "cachedCold": round(cached_times[0], 4),
            "cachedWarmMedian": round(
                statistics.median(cached_times[1:] or cached_times), 4
            ),
            "identical": same,
        }
    if args.fleurs_dir:
        files = sorted(args.fleurs_dir.glob("[0-9][0-9][0-9][0-9].wav"))
        if not files:
            raise ValueError("no four-digit WAVs in FLEURS directory")
        prompt = cases[args.prompt_label][1] if args.prompt_label in cases else ""
        if not prompt and args.prompt_file:
            prompt = ", ".join(
                line.strip()
                for line in args.prompt_file.read_text(encoding="utf8").splitlines()
                if line.strip()
            )
        different = 0
        for path in files:
            if (
                baseline.transcribe(path, prompt)[1]
                != cached.transcribe(path, prompt)[1]
            ):
                different += 1
        result["fleursCompare"] = {"files": len(files), "different": different}
    # Alternate different dictionaries and an empty prompt in both APIs. A cached response must match an
    # uncached response for the same prompt, regardless of which prompt was used immediately before it.
    prompt_a = synthetic_prompt(222)
    prompt_b = synthetic_prompt(2000)
    file_sequence = [prompt_a, "", prompt_b, prompt_a, "", prompt_b]
    base_file = {p: baseline.transcribe(args.wav, p)[1] for p in set(file_sequence)}
    file_different = 0
    for prompt in file_sequence:
        file_different += int(
            cached.transcribe(args.wav, prompt)[1] != base_file[prompt]
        )
    stream_sequence = [prompt_a, "", prompt_b, prompt_a]
    stream_baseline = {p: baseline.stream(args.wav, p) for p in set(stream_sequence)}
    stream_different = 0
    for prompt in stream_sequence:
        stream_different += int(
            cached.stream(args.wav, prompt) != stream_baseline[prompt]
        )
    result["isolation"] = {
        "fileChecks": len(file_sequence),
        "fileDifferent": file_different,
        "streamChecks": len(stream_sequence),
        "streamDifferent": stream_different,
    }
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    os.umask(0o077)
    main()
