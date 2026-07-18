#!/usr/bin/env python3
"""Bulk AI image generation from a prompt spreadsheet.

Reads a CSV of (sku, prompt, count), generates images through a pluggable
backend, and writes them to out/ named by SKU. Safe to re-run: rows whose
files already exist are skipped, so a crash or rate-limit never loses work.

Backends:
  mock (default)  — writes placeholder PNGs, no API key. Demonstrates the
                    queue/resume/manifest mechanics end to end.
  gemini          — Google Nano Banana (Gemini image API), GEMINI_API_KEY
  seedream        — Seedream via fal.ai, FAL_KEY

Usage:
  python3 bulk_image_runner.py prompts.csv            # dry-run cost estimate
  python3 bulk_image_runner.py prompts.csv --go       # generate
"""
import csv
import os
import struct
import sys
import time
import zlib
from pathlib import Path

OUT = Path(__file__).parent / "out"
MANIFEST = OUT / "manifest.csv"
COST_PER_IMAGE = {"mock": 0.0, "gemini": 0.039, "seedream": 0.03}  # USD, ballpark — verify current pricing
RATE_LIMIT_S = 1.0  # min seconds between API calls
RETRIES = 3


def png_bytes(rgb: tuple, size: int = 64) -> bytes:
    """Minimal solid-color PNG, stdlib only (mock backend)."""
    def chunk(tag, data):
        c = tag + data
        return struct.pack(">I", len(data)) + c + struct.pack(">I", zlib.crc32(c))
    row = b"\x00" + bytes(rgb) * size
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(row * size))
            + chunk(b"IEND", b""))


def generate_mock(prompt: str, seed: int) -> bytes:
    rgb = (hash(prompt) % 200 + 55, seed * 37 % 200 + 55, 120)
    return png_bytes(rgb)


def generate_gemini(prompt: str, seed: int) -> bytes:
    raise SystemExit("gemini backend: set GEMINI_API_KEY and install google-genai; "
                     "wired on request — mock mode demonstrates the pipeline.")


def generate_seedream(prompt: str, seed: int) -> bytes:
    raise SystemExit("seedream backend: set FAL_KEY; wired on request.")


BACKENDS = {"mock": generate_mock, "gemini": generate_gemini, "seedream": generate_seedream}


def load_rows(csv_path: str) -> list:
    with open(csv_path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        r["count"] = int(r.get("count", 1) or 1)
    return rows


def plan(rows: list, backend: str) -> list:
    """(sku, prompt, index, path) for every image not yet generated."""
    todo = []
    for r in rows:
        for i in range(1, r["count"] + 1):
            p = OUT / f"{r['sku']}_{i}.png"
            if not p.exists():
                todo.append((r["sku"], r["prompt"], i, p))
    return todo


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        sys.exit(__doc__)
    backend = os.environ.get("IMG_BACKEND", "mock")
    gen = BACKENDS[backend]
    rows = load_rows(args[0])
    todo = plan(rows, backend)
    total = sum(r["count"] for r in rows)
    est = len(todo) * COST_PER_IMAGE[backend]
    print(f"{total} images in sheet, {total - len(todo)} already done, "
          f"{len(todo)} to generate via '{backend}' (est. ${est:.2f})")
    if "--go" not in sys.argv:
        print("dry run — add --go to generate")
        return
    OUT.mkdir(exist_ok=True)
    new_manifest = not MANIFEST.exists()
    with open(MANIFEST, "a", newline="", encoding="utf-8") as mf:
        w = csv.writer(mf)
        if new_manifest:
            w.writerow(["file", "sku", "prompt", "backend", "ts"])
        for sku, prompt, i, path in todo:
            for attempt in range(1, RETRIES + 1):
                try:
                    data = gen(prompt, i)
                    break
                except SystemExit:
                    raise
                except Exception as e:  # network/API errors: back off and retry
                    if attempt == RETRIES:
                        print(f"FAIL {path.name}: {e} — skipped, re-run to retry")
                        data = None
                    else:
                        time.sleep(2 ** attempt)
            if data is None:
                continue
            path.write_bytes(data)
            w.writerow([path.name, sku, prompt, backend, int(time.time())])
            print(f"ok {path.name}")
            if backend != "mock":
                time.sleep(RATE_LIMIT_S)
    print(f"done — images in {OUT}/, log in {MANIFEST}")


if __name__ == "__main__":
    main()
