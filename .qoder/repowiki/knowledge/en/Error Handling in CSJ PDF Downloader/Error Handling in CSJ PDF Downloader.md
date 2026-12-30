---
kind: error_handling
name: Error Handling in CSJ PDF Downloader
category: error_handling
scope:
    - '**'
source_files:
    - download_csj.py
---

## What system/approach is used

This is a small single-file Python CLI (`download_csj.py`) with no dedicated error-handling framework, library, or package. Errors are handled inline using:
- `try/except` blocks around individual operations (dependency import, network I/O, PDF parsing).
- Sentinel string status codes returned from `process_id()` and aggregated in a `counts` dict.
- `sys.exit(...)` for fatal startup failures (missing dependencies).
- A `KeyboardInterrupt` handler to make the run resumable via `_manifest.csv`.

There are no custom exception classes, no error-code constants module, no middleware, and no `panic`/`recover` equivalent (Python has none). The only structured error representation is the `(status, detail)` tuple returned by `process_id()`.

## Key files and packages

- `download_csj.py` — the entire application; all error handling lives here.
- `requirements.txt` — declares runtime dependencies (`requests`, `pymupdf`).

No `errors/` directory, no error types file, no middleware exists in this repository.

## Architecture and conventions

**1. Startup / dependency errors use `sys.exit`.**
At import time, missing optional dependencies cause immediate termination with an explanatory message:
- Missing `requests`: `sys.exit("Missing dependency 'requests'. Install with: pip install requests")`
- Missing `PyMuPDF` (tried both `pymupdf as fitz` and bare `fitz`): `sys.exit("Missing dependency 'PyMuPDF'. Install with: pip install pymupdf")`

**2. Network errors are caught per-request and converted to a sentinel status.**
In `process_id()`, the request is wrapped in `try/except requests.RequestException as exc:` and returns `("error", f"request failed: {exc}")`. This is the only place HTTP/network exceptions are surfaced; they never propagate out of `process_id()`.

**3. PDF parsing errors are swallowed and treated as "no dossier number".**
`extract_dossier(pdf_bytes)` wraps `fitz.open(...)` in `try/except Exception` returning `None`, so a corrupt or unreadable PDF degrades gracefully into the `unknown_id_<rid>` naming path rather than crashing the loop.

**4. Non-PDF responses are detected heuristically, not via HTTP status.**
`looks_like_pdf(content)` checks `content[:5] == b"%PDF-"`. If false, `process_id()` returns `("missing", "no PDF for this id")` — this is how the script distinguishes "id does not exist" from a genuine download.

**5. Status aggregation drives control flow.**
The main loop tracks `counts = {"ok": 0, "skip": 0, "missing": 0, "error": 0}` and uses `consecutive_missing` with `MISSING_STOP = 60` to auto-stop when it assumes the id range ended. Error counts are printed every 25 iterations and on each error event.

**6. Interruption is graceful and resumable.**
`main()` wraps the enumeration loop in `try/except KeyboardInterrupt:` that logs a resume hint, and closes the manifest file in `finally`. Progress is persisted line-by-line to `_manifest.csv` (format `rid,status,dossier`), so a re-run skips already-processed ids unless `--overwrite` is set.

**7. No global error propagation.**
Exceptions do not bubble up past `process_id()` except for `KeyboardInterrupt`, which is intentionally caught at the top level. There is no central error logger, formatter, or reporting pipeline.

## Conventions and constraints observed

- **Sentinel string statuses**: `process_id()` returns one of `"ok"`, `"skip"`, `"missing"`, `"error"`; callers branch on these strings rather than raising. This is the de-facto contract between the worker and the orchestrator.
- **Per-operation try/except**: Each potentially failing call (import, `session.get`, `fitz.open`) is individually guarded; there is no shared error wrapper function.
- **Fatal vs. recoverable split**: Import-time failures terminate immediately via `sys.exit`; runtime failures during enumeration are logged and the loop continues.
- **Manifest-driven recovery**: All durable state about progress lives in `_manifest.csv`; the script treats a missing file as "not yet processed" and a present file as "already done" (unless `--overwrite`).
- **No custom exception hierarchy**: No `class *Error(Exception)` definitions exist anywhere in the repo.
- **No logging framework**: Output goes through the local `log(msg)` helper (thread-safe `print` with a lock) rather than `logging`.