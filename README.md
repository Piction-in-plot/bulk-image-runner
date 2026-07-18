# bulk-image-runner

Drain a spreadsheet of prompts into AI-generated images, safely. Reads a CSV
of `(sku, prompt, count)`, generates through a pluggable backend, and writes
images named by SKU. Built for the real-world failure modes of bulk
generation: rate limits, crashes mid-batch, and accidental double-runs.

```bash
python3 bulk_image_runner.py prompts.csv        # dry run: shows count + cost estimate
python3 bulk_image_runner.py prompts.csv --go   # generate
```

```
5 images in sheet, 0 already done, 5 to generate via 'mock' (est. $0.00)
ok DRESS-001_1.png
...
5 images in sheet, 5 already done, 0 to generate    <- re-run: nothing lost, nothing doubled
```

## What it demonstrates

- **Resume after crash** — a row whose file exists is skipped; re-running is
  always safe. Kill it mid-batch and run again.
- **Cost estimate before spending** — dry run by default; `--go` is explicit.
- **Retry with backoff** on transient API errors; hard failures are logged
  and skipped, never silently retried forever.
- **Manifest log** (`out/manifest.csv`) — every generated file with its
  prompt, backend, and timestamp.

Backends: `mock` (placeholder PNGs, stdlib-only — runs anywhere, no key),
plus stubs for Google Gemini image API ("Nano Banana") and Seedream (fal.ai)
wired on request. The point of the demo is the pipeline mechanics; swapping
the `generate_*` function is the easy part.
