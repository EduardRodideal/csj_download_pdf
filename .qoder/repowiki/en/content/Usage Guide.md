# Usage Guide

<cite>
**Referenced Files in This Document**
- [download_csj.py](file://download_csj.py)
- [requirements.txt](file://requirements.txt)
</cite>

## Table of Contents
1. [Introduction](#introduction)
2. [Project Structure](#project-structure)
3. [Core Components](#core-components)
4. [Architecture Overview](#architecture-overview)
5. [Detailed Component Analysis](#detailed-component-analysis)
6. [Dependency Analysis](#dependency-analysis)
7. [Performance Considerations](#performance-considerations)
8. [Troubleshooting Guide](#troubleshooting-guide)
9. [Conclusion](#conclusion)

## Introduction
This guide explains how to use the CSJ PDF Downloader CLI tool to download penal section decisions from the Supreme Court of Justice of Moldova as PDFs. It documents all command-line arguments, provides practical examples, describes expected output and progress reporting, and explains the manifest file system used for resumable downloads.

The tool enumerates internal numeric IDs, fetches each PDF, extracts a dossier number from the document text, and saves files named after that number. A manifest records processed IDs so you can resume interrupted runs safely.

## Project Structure
At the root of the repository there is:
- The main CLI script that implements argument parsing, downloading, PDF processing, and manifest handling.
- A requirements file listing runtime dependencies.

```mermaid
graph TB
A["download_csj.py<br/>CLI entry point"] --> B["requests<br/>HTTP client"]
A --> C["PyMuPDF (fitz)<br/>PDF text extraction"]
A --> D["_manifest.csv<br/>Resumable state"]
A --> E["Output folder<br/>(default ./pdfs)"]
```

**Diagram sources**
- [download_csj.py:41-59](file://download_csj.py#L41-L59)
- [download_csj.py:129-179](file://download_csj.py#L129-L179)
- [download_csj.py:185-201](file://download_csj.py#L185-L201)

**Section sources**
- [download_csj.py:1-39](file://download_csj.py#L1-L39)
- [requirements.txt:1-3](file://requirements.txt#L1-L3)

## Core Components
- Command-line interface: Parses options such as output directory, ID range, limit, workers, delay, overwrite behavior, year normalization, and unknown-file handling.
- HTTP client: Uses a shared session with headers to request PDFs by internal id.
- PDF processor: Opens downloaded bytes, reads the first pages, and extracts the dossier number using regex patterns.
- File writer: Writes temporary files then atomically replaces them; writes manifest entries for each processed id.
- Progress reporter: Prints periodic status lines and final summary.

Key responsibilities are implemented in the main function, process_id, extract_dossier, sanitize_filename, normalize_year, and manifest helpers.

**Section sources**
- [download_csj.py:83-123](file://download_csj.py#L83-L123)
- [download_csj.py:129-179](file://download_csj.py#L129-L179)
- [download_csj.py:185-261](file://download_csj.py#L185-L261)

## Architecture Overview
The CLI orchestrates a simple pipeline: parse arguments, open or load the manifest, iterate over ids, download and validate PDFs, extract metadata, write files, update the manifest, and report progress.

```mermaid
sequenceDiagram
participant User as "User"
participant CLI as "main()"
participant Session as "requests.Session"
participant Server as "CSJ endpoint"
participant PDF as "PyMuPDF"
participant FS as "Filesystem + _manifest.csv"
User->>CLI : Run with args
CLI->>FS : Create output dir, open _manifest.csv
loop For each id
CLI->>Session : GET /search_col_penal.php?id=<id>
Session->>Server : HTTP request
Server-->>Session : Response (PDF or error)
Session-->>CLI : Content bytes
alt Valid PDF
CLI->>PDF : Open stream, read first pages
PDF-->>CLI : Text
CLI->>CLI : Extract dossier number
CLI->>FS : Write .part then rename to .pdf
CLI->>FS : Append row to _manifest.csv
else Not PDF or missing
CLI->>FS : Append skip/error row
end
CLI->>CLI : Update counters, print progress
end
CLI-->>User : Final summary
```

**Diagram sources**
- [download_csj.py:185-261](file://download_csj.py#L185-L261)
- [download_csj.py:140-179](file://download_csj.py#L140-L179)

## Detailed Component Analysis

### Command-Line Arguments
All arguments are defined in the argument parser. Defaults and behaviors are described below.

- --out
  - Purpose: Output folder where PDFs and the manifest are saved.
  - Default: pdfs
  - Behavior: Created if it does not exist.

- --start-id
  - Purpose: First internal id to try.
  - Default: 2
  - Type: integer

- --end-id
  - Purpose: Last internal id to try.
  - Default: None (auto-detect end based on consecutive missing responses).

- --limit
  - Purpose: Stop after this many successful downloads (ok + skip count).
  - Type: integer

- --workers
  - Purpose: Parallel downloads.
  - Default: 1
  - Note: The current implementation processes one id at a time despite accepting this option.

- --delay
  - Purpose: Seconds between requests.
  - Default: 0.2
  - Type: float

- --overwrite
  - Purpose: Re-download existing files even if present.
  - Behavior: When false, existing files are skipped and recorded in the manifest.

- --no-normalize-year
  - Purpose: Keep two-digit years as printed in the PDF.
  - Default: True (normalize), set via flag to False.

- --keep-unknown
  - Purpose: Save PDFs whose dossier number cannot be read as unknown_id_<id>.pdf.
  - Behavior: Without this flag, unreadable dossiers cause an error status and no file is written.

Practical usage examples:
- Basic usage (downloads up to N successful results):
  - python download_csj.py --limit 300
- Range-specific downloads:
  - python download_csj.py --start-id 27000 --end-id 27400 --out pdfs
- Parallel-style configuration (note: currently single-threaded):
  - python download_csj.py --workers 4 --delay 0.2

Expected output and progress:
- Periodic status line every 25 processed ids:
  - [id=...] ok=N skip=M missing=P error=Q
- Error details per id:
  - id=...: ERROR <reason>
- Final summary:
  - Downloaded: N | Skipped: M | Missing (no PDF): P | Errors: Q
  - Files are in: <absolute path to output folder>

Manifest behavior:
- On start, already-processed ids are loaded from _manifest.csv and skipped unless --overwrite is set.
- Each processed id appends a row to _manifest.csv.

**Section sources**
- [download_csj.py:185-201](file://download_csj.py#L185-L201)
- [download_csj.py:215-261](file://download_csj.py#L215-L261)

### Manifest File System
The manifest is stored as _manifest.csv in the output folder. It supports resuming by recording which ids have been processed.

Format:
- One CSV row per processed id.
- Columns:
  - Internal id
  - Status: ok, skip, missing, or error
  - Filename stem (or placeholder for errors)

Interpretation:
- ok: Successfully downloaded and saved.
- skip: Already existed and was skipped (unless overwritten).
- missing: No PDF found for this id.
- error: Request failed or could not read dossier number (unless --keep-unknown).

Resume semantics:
- On restart, rows are loaded into memory; those ids are skipped unless --overwrite is provided.
- Interrupted runs can be resumed by re-running the same command; progress is preserved.

Example rows (illustrative):
- 27001,ok,1ra-439-2013
- 27002,skip,1ra-440-2013
- 27003,missing,-
- 27004,error,could not read dossier number from PDF

**Section sources**
- [download_csj.py:129-137](file://download_csj.py#L129-L137)
- [download_csj.py:165-179](file://download_csj.py#L165-L179)
- [download_csj.py:203-208](file://download_csj.py#L203-L208)
- [download_csj.py:228-230](file://download_csj.py#L228-L230)

### Download and Processing Logic
The core logic handles fetching, validation, metadata extraction, naming, writing, and manifest updates.

```mermaid
flowchart TD
Start(["Start process_id"]) --> Fetch["GET /search_col_penal.php?id=<rid>"]
Fetch --> CheckValid{"Response valid?"}
CheckValid --> |No| ReturnError["Return ('error', reason)"]
CheckValid --> |Yes| IsPDF{"Content starts with %PDF- ?"}
IsPDF --> |No| ReturnMissing["Return ('missing', 'no PDF')"]
IsPDF --> |Yes| Extract["Extract dossier number from PDF text"]
Extract --> HasDossier{"Dossier found?"}
HasDossier --> |Yes| Normalize{"Normalize year?"}
Normalize --> |Yes| ExpandYear["Expand /YY to /20YY"]
ExpandYear --> Sanitize["Sanitize filename"]
Normalize --> |No| Sanitize
Sanitize --> BuildPath["Build output path"]
HasDossier --> |No| Unknown{"Keep unknown?"}
Unknown --> |No| ReturnUnknownErr["Return ('error', 'could not read dossier number')"]
Unknown --> |Yes| UsePlaceholder["Use stem = unknown_id_<rid>"]
UsePlaceholder --> BuildPath
BuildPath --> Exists{"File exists and not overwrite?"}
Exists --> |Yes| SkipWrite["Append skip row to manifest"]
Exists --> |No| WriteTmp["Write .part then rename to .pdf"]
WriteTmp --> AppendOK["Append ok row to manifest"]
SkipWrite --> End(["Return status"])
AppendOK --> End
ReturnError --> End
ReturnMissing --> End
ReturnUnknownErr --> End
```

**Diagram sources**
- [download_csj.py:140-179](file://download_csj.py#L140-L179)
- [download_csj.py:88-123](file://download_csj.py#L88-L123)

Key behaviors:
- Validation: Checks for PDF magic bytes before processing.
- Extraction: Reads the first page(s) and uses label-based and fallback regex patterns to find the dossier number.
- Naming: Normalizes two-digit years when enabled, sanitizes illegal characters, collapses multiple hyphens, and trims edge characters.
- Atomicity: Writes to a temporary .part file and renames to avoid partial files.
- Manifest: Appends rows for both skipped and successfully written files.

**Section sources**
- [download_csj.py:88-123](file://download_csj.py#L88-L123)
- [download_csj.py:140-179](file://download_csj.py#L140-L179)

### Progress Reporting and Auto-Detection
- Periodic status: Every 25 processed ids, prints counts of ok, skip, missing, and error.
- Per-error logging: Prints detailed error messages for each failing id.
- Auto-detection: If no end-id is specified, the tool stops after a run of consecutive missing responses, assuming the id range has ended.
- Limit: Stops once the requested number of successful outcomes (ok + skip) is reached.

**Section sources**
- [download_csj.py:215-261](file://download_csj.py#L215-L261)

## Dependency Analysis
Runtime dependencies are declared in the requirements file and imported at startup.

- requests: Used for HTTP requests with a configured session and headers.
- PyMuPDF (imported as fitz): Used to open PDF streams and extract text.

```mermaid
graph LR
A["download_csj.py"] --> B["requests"]
A --> C["PyMuPDF (fitz)"]
```

**Diagram sources**
- [download_csj.py:41-59](file://download_csj.py#L41-L59)
- [requirements.txt:1-3](file://requirements.txt#L1-L3)

**Section sources**
- [download_csj.py:41-59](file://download_csj.py#L41-L59)
- [requirements.txt:1-3](file://requirements.txt#L1-L3)

## Performance Considerations
- Concurrency: The --workers argument is accepted but the current implementation processes one id at a time. Increase throughput by reducing --delay if acceptable to the remote server.
- I/O: Files are written atomically via .part renaming to avoid corruption.
- Network: A shared requests.Session is reused across requests to reduce overhead.
- Auto-stop: The consecutive-missing heuristic avoids scanning far beyond the actual id range.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:

- Missing dependency errors
  - Symptom: Script exits early due to missing packages.
  - Resolution: Install dependencies listed in requirements.txt.

- No PDF for an id
  - Symptom: Status shows missing for certain ids.
  - Resolution: These ids do not map to PDFs; adjust your range or rely on auto-detection.

- Could not read dossier number
  - Symptom: Status shows error with message about reading the dossier number.
  - Resolution: Use --keep-unknown to save these files as unknown_id_<id>.pdf.

- Existing files not overwritten
  - Symptom: Files remain unchanged on re-run.
  - Resolution: Add --overwrite to force re-downloads.

- Resuming interrupted runs
  - Symptom: You stopped mid-run and want to continue.
  - Resolution: Re-run the same command; _manifest.csv will skip already-processed ids unless --overwrite is set.

- Excessive network errors
  - Symptom: Many error statuses.
  - Resolution: Increase --delay to reduce request rate.

**Section sources**
- [download_csj.py:48-59](file://download_csj.py#L48-L59)
- [download_csj.py:140-179](file://download_csj.py#L140-L179)
- [download_csj.py:215-261](file://download_csj.py#L215-L261)

## Conclusion
The CSJ PDF Downloader CLI provides a straightforward way to enumerate and download penal section decisions by internal id, name files by extracted dossier numbers, and resume interrupted work via a manifest. Use --start-id and --end-id to scope ranges, --limit to cap results, --delay to control pacing, and --overwrite/--keep-unknown/--no-normalize-year to tailor behavior. Inspect _manifest.csv to understand what was processed and why.

[No sources needed since this section summarizes without analyzing specific files]