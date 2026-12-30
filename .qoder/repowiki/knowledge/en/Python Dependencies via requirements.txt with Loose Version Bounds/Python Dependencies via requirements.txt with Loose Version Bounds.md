---
kind: dependency_management
name: Python Dependencies via requirements.txt with Loose Version Bounds
category: dependency_management
scope:
    - '**'
source_files:
    - requirements.txt
---

## System / Approach

This repository is a small Python CLI (`download_csj.py`) and uses the standard `pip` dependency management workflow. There is no virtual-environment bootstrap script, no lockfile, and no vendoring — dependencies are declared in a single `requirements.txt` at the repository root.

## Key Files

- `requirements.txt` — the only manifest of third-party packages.

## Conventions Observed

- **Single flat manifest**: All dependencies are listed in one file at the repo root; there are no per-package or per-directory requirement files.
- **Minimum-version bounds only**: Each line uses `>=` lower bounds (e.g. `requests>=2.28`, `PyMuPDF>=1.23`). No upper bounds, no exact pinning, and no hash/`--hash` verification lines are present.
- **No lockfile**: There is no `requirements.lock`, `Pipfile.lock`, `poetry.lock`, `uv.lock`, or equivalent. The resolved versions are not committed to the repository, so installs can yield different transitive graphs across machines/time.
- **No private registry configuration**: There is no `setup.cfg`, `pyproject.toml`, `pip.conf`, or environment-variable hints pointing at an internal index; all packages are expected to come from PyPI.
- **No vendoring**: No `vendor/`, `third_party/`, or checked-in wheels/sdists exist.
- **Runtime usage**: `download_csj.py` imports `requests` for HTTP calls and `fitz` (the runtime import name of `PyMuPDF`) for PDF parsing; these two packages are the entire external surface.

## Constraints Enforced by the Codebase

- The project has no build step, CI job, or lint rule that pins or validates versions — version drift is therefore unenforced beyond what `pip` itself does when resolving `>=` constraints.
- Because `PyMuPDF` is a package with native extensions, its install behavior depends on the host platform/toolchain; nothing in the repo constrains this further.