# Project Overview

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
CSJ PDF Downloader is an automated tool that downloads official court decisions as PDFs from the Supreme Court of Justice of Moldova’s Penal Section database. It targets legal professionals, researchers, and developers who need reliable access to penal case decisions for analysis, reference, or archival purposes.

Key goals:
- Automate bulk retrieval of PDF decisions by enumerating internal IDs directly.
- Organize files intelligently using dossier numbers extracted from each PDF.
- Provide resumable runs via a manifest so progress survives interruptions.
- Offer parallel processing options to improve throughput while respecting server behavior.
- Include robust error handling and clear status reporting.

Why direct ID enumeration? The site’s grid interface does not work reliably for non-browser clients, always returning a single row regardless of filters. However, each decision is reachable through a stable URL pattern that accepts an internal numeric id and returns the PDF. Internal ids are sequential integers starting at 2, making enumeration practical and efficient.

High-level benefits:
- Automation: no manual browsing or pagination required.
- Efficiency: fast, targeted requests with optional concurrency.
- Organization: filenames reflect actual dossier numbers for easy lookup.
- Resilience: resume after interruption; skip already downloaded files.

**Section sources**
- [download_csj.py:1-39](file://download_csj.py#L1-L39)

## Project Structure
The project is intentionally minimal:
- download_csj.py: main script implementing enumeration, downloading, PDF parsing, naming, manifest tracking, and CLI arguments.
- requirements.txt: declares runtime dependencies (HTTP client and PDF library).

```mermaid
graph TB
A["download_csj.py"] --> B["requests (HTTP)"]
A --> C["PyMuPDF / fitz (PDF text extraction)"]
A --> D["_manifest.csv (resumability)"]
A --> E["Output folder (pdfs/)"]
```

**Diagram sources**
- [download_csj.py:41-79](file://download_csj.py#L41-L79)
- [download_csj.py:129-179](file://download_csj.py#L129-L179)
- [download_csj.py:185-265](file://download_csj.py#L185-L265)

**Section sources**
- [download_csj.py:1-39](file://download_csj.py#L1-L39)
- [requirements.txt:1-3](file://requirements.txt#L1-L3)

## Core Components
- Argument parser and configuration: controls output directory, id range, limit, workers, delay, overwrite behavior, year normalization, and unknown-file handling.
- HTTP client session: sets headers and performs GET requests to the PDF endpoint with timeouts and error handling.
- PDF content reader: opens bytes in memory, reads first pages, and extracts the dossier number using regex patterns.
- File naming utilities: sanitizes names for cross-platform compatibility and optionally expands two-digit years to four digits.
- Manifest tracker: records processed ids and outcomes to support resuming runs.
- Main loop: enumerates ids, applies limits and auto-detection of end-of-range, tracks counts, and logs progress.

**Section sources**
- [download_csj.py:41-79](file://download_csj.py#L41-L79)
- [download_csj.py:88-127](file://download_csj.py#L88-L127)
- [download_csj.py:129-179](file://download_csj.py#L129-L179)
- [download_csj.py:185-265](file://download_csj.py#L185-L265)

## Architecture Overview
The downloader follows a simple pipeline:
- Enumerate internal ids within a configured range.
- For each id, request the PDF endpoint.
- Validate that the response is a PDF.
- Extract the dossier number from the PDF text.
- Generate a safe filename and write the file atomically.
- Record progress in a manifest for resumption.

```mermaid
sequenceDiagram
participant User as "User"
participant CLI as "Argument Parser"
participant Loop as "Main Loop"
participant HTTP as "requests.Session"
participant PDF as "PyMuPDF/fitz"
participant FS as "Filesystem"
participant MAN as "_manifest.csv"
User->>CLI : Parse args
CLI-->>Loop : Configured settings
Loop->>MAN : Load done ids
Loop->>HTTP : GET search_col_penal.php?id=<N>
HTTP-->>Loop : Response bytes
Loop->>PDF : Open stream, read first pages
PDF-->>Loop : Dossier number or None
Loop->>FS : Write .part then replace to final name
Loop->>MAN : Append id,status,name
Loop-->>User : Progress and summary
```

**Diagram sources**
- [download_csj.py:103-127](file://download_csj.py#L103-L127)
- [download_csj.py:140-179](file://download_csj.py#L140-L179)
- [download_csj.py:185-265](file://download_csj.py#L185-L265)

## Detailed Component Analysis

### Sequential ID Enumeration and Auto-Detection
- Starts from a configurable start id and increments until either an explicit end id is reached or a consecutive run of missing responses indicates the end of the range.
- Supports a success-based limit to stop early once enough files are collected.
- Skips ids already present in the manifest unless overwrite is enabled.

```mermaid
flowchart TD
Start(["Start"]) --> Init["Initialize session, manifest, counters"]
Init --> CheckRange{"Within configured range?"}
CheckRange --> |No| End(["Exit"])
CheckRange --> |Yes| TryDownload["GET PDF by id"]
TryDownload --> IsPDF{"Is PDF?"}
IsPDF --> |No| Missing["Mark missing<br/>Update consecutive counter"]
IsPDF --> |Yes| Extract["Extract dossier number"]
Extract --> NameOK{"Dossier found?"}
NameOK --> |Yes| Sanitize["Sanitize + normalize year"]
NameOK --> |No| Unknown["Use unknown_id_<id> if allowed"]
Sanitize --> Save["Write .part then rename"]
Unknown --> Save
Save --> UpdateManifest["Append to manifest"]
Missing --> ConsecutiveCheck{"Consecutive misses >= threshold?"}
ConsecutiveCheck --> |Yes| End
ConsecutiveCheck --> |No| NextId["Next id"]
UpdateManifest --> NextId
NextId --> CheckRange
```

**Diagram sources**
- [download_csj.py:185-265](file://download_csj.py#L185-L265)

**Section sources**
- [download_csj.py:185-265](file://download_csj.py#L185-L265)

### Intelligent File Naming Based on Dossier Numbers
- Reads the first page(s) of the PDF and searches for a label indicating the dossier number.
- Uses a primary regex to capture the token following the label, with a fallback pattern for variations.
- Normalizes two-digit years to four digits when enabled, before sanitizing illegal characters.
- Produces clean, filesystem-safe names suitable across platforms.

```mermaid
flowchart TD
Read["Read first pages"] --> MatchPrimary{"Match primary label?"}
MatchPrimary --> |Yes| UsePrimary["Use captured token"]
MatchPrimary --> |No| MatchFallback{"Match fallback pattern?"}
MatchFallback --> |Yes| BuildName["Build 'prefix-number/year'"]
MatchFallback --> |No| NoMatch["Return None"]
UsePrimary --> Normalize{"Normalize year?"}
BuildName --> Normalize
Normalize --> |Yes| ExpandYear["Expand YY -> 20YY"]
Normalize --> |No| SkipYear["Keep as-is"]
ExpandYear --> Sanitize["Sanitize illegal chars"]
SkipYear --> Sanitize
Sanitize --> Final["Final filename stem"]
```

**Diagram sources**
- [download_csj.py:66-79](file://download_csj.py#L66-L79)
- [download_csj.py:88-127](file://download_csj.py#L88-L127)

**Section sources**
- [download_csj.py:66-79](file://download_csj.py#L66-L79)
- [download_csj.py:88-127](file://download_csj.py#L88-L127)

### Resumable Operations with Manifest Tracking
- Loads previously completed ids from _manifest.csv to skip them during re-runs.
- Appends entries for each processed id with its outcome and resulting filename.
- Ensures thread-safe writes to the manifest when used with multiple workers.

```mermaid
classDiagram
class Manifest {
+load(path) set
+append(id, status, name) void
}
class ProcessID {
+process_id(session, rid, args, manifest_fh) tuple
}
Manifest <.. ProcessID : "reads/writes"
```

**Diagram sources**
- [download_csj.py:129-179](file://download_csj.py#L129-L179)

**Section sources**
- [download_csj.py:129-179](file://download_csj.py#L129-L179)

### Parallel Processing Capabilities
- Accepts a --workers argument to control concurrency.
- Uses a print lock to avoid interleaved console output when multiple threads log simultaneously.
- Protects manifest writes with a dedicated lock to ensure consistency under concurrent access.

```mermaid
classDiagram
class Main {
+main() void
}
class Worker {
+process_id(...) tuple
}
class PrintLock {
+log(msg) void
}
class ManifestLock {
+write(...) void
}
Main --> Worker : "dispatches tasks"
Worker --> PrintLock : "thread-safe logging"
Worker --> ManifestLock : "thread-safe manifest writes"
```

**Diagram sources**
- [download_csj.py:80-86](file://download_csj.py#L80-L86)
- [download_csj.py:182-183](file://download_csj.py#L182-L183)
- [download_csj.py:185-265](file://download_csj.py#L185-L265)

**Section sources**
- [download_csj.py:80-86](file://download_csj.py#L80-L86)
- [download_csj.py:182-183](file://download_csj.py#L182-L183)
- [download_csj.py:185-265](file://download_csj.py#L185-L265)

### Robust Error Handling
- Validates HTTP responses and catches network errors.
- Detects non-PDF responses and marks them as missing.
- Handles cases where the dossier number cannot be read, with an option to keep such files under a generic name.
- Provides clear per-id error messages and aggregate statistics at the end of the run.

```mermaid
flowchart TD
Request["GET by id"] --> Status{"HTTP ok?"}
Status --> |No| ErrReq["Request error"]
Status --> |Yes| Content{"Content is PDF?"}
Content --> |No| Missing["Missing PDF"]
Content --> |Yes| Extract["Extract dossier"]
Extract --> Found{"Found?"}
Found --> |No| Unknown["Unknown id handling"]
Found --> |Yes| Save["Save file"]
ErrReq --> Log["Log error"]
Missing --> Log
Unknown --> Log
Save --> Done["Done"]
```

**Diagram sources**
- [download_csj.py:140-179](file://download_csj.py#L140-L179)

**Section sources**
- [download_csj.py:140-179](file://download_csj.py#L140-L179)

## Dependency Analysis
Runtime dependencies are declared in requirements.txt and imported conditionally with helpful exit messages if missing.

```mermaid
graph LR
Script["download_csj.py"] --> Req["requirements.txt"]
Script --> LibA["requests"]
Script --> LibB["PyMuPDF / fitz"]
```

**Diagram sources**
- [download_csj.py:48-59](file://download_csj.py#L48-L59)
- [requirements.txt:1-3](file://requirements.txt#L1-L3)

**Section sources**
- [download_csj.py:48-59](file://download_csj.py#L48-L59)
- [requirements.txt:1-3](file://requirements.txt#L1-L3)

## Performance Considerations
- Concurrency: Increase --workers to utilize multiple threads for I/O-bound downloads. Ensure your environment can handle concurrent connections without overwhelming the server.
- Delay: Adjust --delay to pace requests; lower values increase throughput but risk rate limiting or instability.
- Limit: Use --limit to cap successful downloads and avoid unnecessary scanning.
- Auto-end detection: When --end-id is not provided, the script stops after a consecutive run of missing responses, reducing wasted requests near the end of the dataset.
- Atomic writes: Files are written to a temporary .part file and renamed, minimizing partial downloads.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Missing dependencies: Install packages listed in requirements.txt. The script exits with a message if requests or PyMuPDF are not available.
- Network errors: Verify connectivity and consider increasing --delay or retrying later. Errors are logged per id.
- Non-PDF responses: Some ids may not have associated PDFs; these are counted as missing.
- Cannot extract dossier number: If --keep-unknown is not set, such files are skipped; otherwise they are saved as unknown_id_<id>.pdf.
- Resume after interruption: Re-run the same command; the manifest will skip already processed ids unless --overwrite is used.

**Section sources**
- [download_csj.py:48-59](file://download_csj.py#L48-L59)
- [download_csj.py:140-179](file://download_csj.py#L140-L179)
- [download_csj.py:185-265](file://download_csj.py#L185-L265)

## Conclusion
CSJ PDF Downloader provides a focused, resilient solution for automating the collection of penal decisions from the CSJ database. By leveraging direct ID enumeration, intelligent naming, resumable manifests, and optional parallelism, it delivers automation, efficiency, and organization for legal research and development workflows.

[No sources needed since this section summarizes without analyzing specific files]