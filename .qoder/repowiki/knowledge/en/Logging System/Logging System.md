---
kind: logging_system
name: Logging System
category: logging_system
scope:
    - '**'
source_files:
    - download_csj.py
---

## What system/approach is used

The repository uses **no logging framework**. There is no `logging` module import, no logger configuration, and no dedicated log package. All output goes to standard output via a single local helper function `log(msg)` defined in `download_csj.py`.

## Key files and packages

- `download_csj.py` — the only source file; contains the entire logging mechanism:
  - `_print_lock = threading.Lock()` (line 80) protects stdout from concurrent writers.
  - `def log(msg): with _print_lock: print(msg, flush=True)` (lines 83–85).
  - A second lock `manifest_fh_lock` (line 182) protects the manifest file handle, not stdout.

## Architecture and conventions

- **Single sink**: every message is written to `sys.stdout` through `print(..., flush=True)`. There are no alternative sinks (files, stderr, structured formats).
- **No log levels**: there is no distinction between DEBUG/INFO/WARNING/ERROR. The same `log()` function is used for progress updates, error reporting, completion summaries, and user-facing messages.
- **Thread-safety**: because the script supports `--workers > 1`, all `log()` calls are wrapped in `_print_lock` so that interleaved worker output does not corrupt lines.
- **Message shape**: messages are plain human-readable strings. Progress lines embed structured-looking key=value pairs (e.g. `[id=rid] ok=N skip=N missing=N error=N`) but these are ad-hoc string formatting, not structured records.
- **Error handling**: errors are reported by returning `("error", detail)` tuples from `process_id` and then calling `log(f"  id={rid}: ERROR {detail}")`; there is no exception propagation to a central handler.
- **Resilience**: on `KeyboardInterrupt`, the `finally` block closes the manifest file and logs a resume hint.

## Conventions and constraints

Observed conventions (descriptive):
- Every piece of user-visible output goes through `log()`, never a bare `print()` call elsewhere in the file.
- Progress reporting is throttled: a full status line is emitted only when the total processed count is a multiple of 25 (`if total % 25 == 0`).
- Completion output always prints a summary block with counts for `ok`, `skip`, `missing`, and `error` statuses, plus the absolute path to the output directory.
- Manifest entries use a CSV-like format `rid,status,dossier` written directly from the processing loop; this is separate from stdout logging.

Enforced rules (source-backed):
- Stdout access is serialized: `_print_lock` is acquired before every `print` inside `log()`, which is the only place `print` appears in the codebase. This enforces that concurrent workers cannot interleave stdout lines.
- `flush=True` is always passed to `print`, ensuring log lines appear immediately rather than being buffered.

There is no configuration file, environment variable, or CLI flag controlling verbosity, level filtering, or output destination.