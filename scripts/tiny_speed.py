"""macOS: batch-1 wall time and internal TinyASR latency, with predecoded PCM."""

import json
import math
import os
import statistics
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from fleurs import base, pcm
from ru_it import archive


def measure(runtime, src, count, args=()):
    src.seek(0)
    with (
        tempfile.TemporaryFile(dir=base) as output,
        tempfile.TemporaryFile(dir=base) as log,
    ):
        start = time.monotonic()
        with subprocess.Popen(
            ["./tiny", *map(str, args)],
            cwd=runtime,
            stdin=src,
            stdout=output,
            stderr=log,
        ) as proc:
            _, status, usage = os.wait4(proc.pid, 0)
            wall = time.monotonic() - start
            proc.returncode = os.waitstatus_to_exitcode(status)
            if proc.returncode:
                raise RuntimeError("TinyASR failed")
        output.seek(0)
        log.seek(0)
        times = sorted(
            float(line.split()[1]) for line in output if line.startswith(b"#")
        )
        if len(times) != count:
            raise ValueError("Missing timing data")
        return {
            "wall": wall,
            "load": float(log.readline().split()[1]),
            "cpu": usage.ru_utime + usage.ru_stime,
            "rss": usage.ru_maxrss,
            "p50": statistics.median(times),
            "p95": times[math.ceil(0.95 * count) - 1],
        }


def run(rows):
    if not rows:
        raise ValueError("Empty sample")
    with tempfile.TemporaryFile(dir=base) as src:
        for r in rows:
            block = pcm(Path(r["file"]).expanduser().resolve(strict=True))
            if not block or len(block) != round(r["sec"] * 64000):
                raise ValueError("Duration mismatch")
            src.write(struct.pack("<I", len(block) // 4) + block)
        result = {
            "n": len(rows),
            "sec": sum(r["sec"] for r in rows),
            "stock": [],
            "RU_IT": [],
        }
        for key in ["stock", "RU_IT", "RU_IT", "stock"]:
            result[key].append(
                measure(base if key == "stock" else base / "ru-it", src, len(rows))
            )
        return result


if __name__ == "__main__":
    if sys.platform != "darwin":
        raise SystemExit("RSS units require macOS")
    rows = sorted(archive(Path(sys.argv[1]))[0], key=lambda r: r["sec"])
    if len(rows) < 60:
        raise ValueError("Need at least 60 recordings")
    sample = [rows[int((i + 0.5) * len(rows) / 60)] for i in range(60)]
    print(
        json.dumps(
            {
                "mixed": run(sample),
                "short": run([r for r in rows if 3 <= r["sec"] <= 4]),
            },
            indent=2,
        )
    )
