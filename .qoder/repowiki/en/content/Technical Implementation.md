# Technical Implementation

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
This document explains the technical implementation of the CSJ PDF Downloader, a script that enumerates internal IDs for the Penal Section decisions published by the Supreme Court of Justice of Moldova, downloads each decision as a PDF, extracts the dossier number from the PDF text, and saves files named after the normalized dossier number. It covers HTTP client management with persistent sessions, PDF processing using PyMuPDF, regex-based pattern matching for dossier extraction, file sanitization and year normalization, manifest-based progress tracking, and thread-safe concurrent operations. The document also details error handling, rate limiting, and the auto-detection algorithm for end-of-range detection.

## Project Structure
The project is minimal and focused:
- download_csj.py: Main application logic including CLI parsing, HTTP requests, PDF processing, filename generation, manifest I/O, and orchestration.
- requirements.txt: Declares runtime dependencies (requests and PyMuPDF).

```mermaid
graph TB
A["download_csj.py"] --> B["HTTP Client<br/>requests.Session"]
A --> C["PDF Engine<br/>PyMuPDF (fitz)"]
A --> D["Regex Patterns<br/>_LABEL_RE / _FALLBACK_RE / _YEAR_RE"]
A --> E["Filesystem<br/>sanitize_filename / normalize_year"]
A --> F["Manifest I/O<br/>_manifest.csv"]
A --> G["Concurrency<br/>threading.Lock"]
```

**Diagram sources**
- [download_csj.py:41-79](file://download_csj.py#L41-L79)
- [download_csj.py:88-100](file://download_csj.py#L88-L100)
- [download_csj.py:103-127](file://download_csj.py#L103-L127)
- [download_csj.py:129-179](file://download_csj.py#L129-L179)
- [download_csj.py:185-265](file://download_csj.py#L185-L265)

**Section sources**
- [download_csj.py:1-266](file://download_csj.py#L1-L266)
- [requirements.txt:1-3](file://requirements.txt#L1-L3)

## Core Components
- HTTP client management: A persistent requests.Session is created once and reused across all requests to benefit from connection pooling and header reuse. Headers include a browser-like User-Agent and Referer.
- PDF processing engine: Uses PyMuPDF (imported as fitz) to open PDFs from bytes and extract text from the first pages.
- Pattern matching system: Two regex patterns are used to extract the dossier number:
  - _LABEL_RE: Matches the token immediately following “Dosarul nr.” or similar labels.
  - _FALLBACK_RE: Matches any dossier-shaped token when the label is not found.
  - _YEAR_RE: Expands two-digit years at the end of the token to four digits.
- File management: Sanitizes filenames by removing invalid characters and normalizing whitespace; optionally expands two-digit years before sanitization.
- Manifest-based progress tracking: A CSV manifest records processed IDs and outcomes, enabling resumable runs.
- Thread-safe concurrent operations: A threading.Lock protects shared print output and manifest writes.

Key responsibilities and entry points:
- main(): Parses arguments, sets up session, orchestrates ID enumeration, manages counts and auto-detection, and prints summary.
- process_id(): Downloads a single PDF via the session, validates content, extracts dossier, generates filename, writes file atomically, and updates manifest.
- extract_dossier(): Opens PDF bytes with PyMuPDF and returns the extracted dossier string or None.
- sanitize_filename() and normalize_year(): Utility functions for safe naming and year expansion.
- load_manifest(): Reads previously completed IDs from the manifest.

**Section sources**
- [download_csj.py:41-79](file://download_csj.py#L41-L79)
- [download_csj.py:88-100](file://download_csj.py#L88-L100)
- [download_csj.py:103-127](file://download_csj.py#L103-L127)
- [download_csj.py:129-179](file://download_csj.py#L129-L179)
- [download_csj.py:185-265](file://download_csj.py#L185-L265)

## Architecture Overview
High-level flow:
- Parse CLI arguments and prepare output directory and manifest.
- Initialize a persistent HTTP session with headers.
- Enumerate IDs starting from --start-id, optionally bounded by --end-id or auto-detected end.
- For each ID:
  - Download PDF via GET to the endpoint with id parameter.
  - Validate that response is a PDF.
  - Extract dossier number from PDF text using regex patterns.
  - Normalize year if enabled, then sanitize filename.
  - Write file atomically and record outcome in manifest.
  - Track success/failure/missing counts and apply rate limiting delay.
- Auto-detect end-of-range based on consecutive missing responses.

```mermaid
flowchart TD
Start(["Start"]) --> ParseArgs["Parse CLI args<br/>--out, --start-id, --end-id,<br/>--limit, --workers, --delay,<br/>--overwrite, --no-normalize-year,<br/>--keep-unknown"]
ParseArgs --> Setup["Create output dir<br/>Load manifest<br/>Init requests.Session"]
Setup --> Loop{"Next ID?"}
Loop --> |Yes| Fetch["GET /search_col_penal.php?id=<rid><br/>timeout=120"]
Fetch --> ValidPDF{"Response is PDF?"}
ValidPDF --> |No| Missing["Mark missing<br/>Increment consecutive_missing"]
ValidPDF --> |Yes| Extract["extract_dossier()<br/>regex match _LABEL_RE / _FALLBACK_RE"]
Extract --> HasDossier{"Dossier found?"}
HasDossier --> |Yes| Normalize["normalize_year (optional)<br/>sanitize_filename"]
HasDossier --> |No| Unknown["stem = unknown_id_<rid><br/>skip unless --keep-unknown"]
Normalize --> Save["Write .part then os.replace<br/>Update manifest"]
Unknown --> SkipCheck{"--keep-unknown?"}
SkipCheck --> |Yes| Save
SkipCheck --> |No| Error["Return error status"]
Save --> UpdateCounts["Update counts<br/>Reset consecutive_missing"]
Missing --> CheckEnd{"Auto-detect end?"}
CheckEnd --> |Yes| End(["Stop"])
CheckEnd --> |No| Delay["time.sleep(--delay)"]
UpdateCounts --> Delay
Delay --> Loop
Loop --> |No| Summary["Print summary"]
```

**Diagram sources**
- [download_csj.py:185-265](file://download_csj.py#L185-L265)
- [download_csj.py:140-179](file://download_csj.py#L140-L179)
- [download_csj.py:103-127](file://download_csj.py#L103-L127)

## Detailed Component Analysis

### HTTP Client Management
- Persistent Session: A single requests.Session is created and reused throughout execution to maintain connection pooling and reduce overhead.
- Headers: User-Agent and Referer are set to mimic a browser request to avoid server-side filtering.
- Timeout: Each request uses a timeout to prevent hanging indefinitely.

```mermaid
sequenceDiagram
participant Main as "main()"
participant Session as "requests.Session"
participant Server as "CSJ Endpoint"
Main->>Session : GET /search_col_penal.php?id=<rid> (timeout=120)
Session->>Server : HTTP Request
Server-->>Session : Response (bytes)
Session-->>Main : Response object
```

**Diagram sources**
- [download_csj.py:209-213](file://download_csj.py#L209-L213)
- [download_csj.py:140-147](file://download_csj.py#L140-L147)

**Section sources**
- [download_csj.py:209-213](file://download_csj.py#L209-L213)
- [download_csj.py:140-147](file://download_csj.py#L140-L147)

### PDF Processing Engine (PyMuPDF)
- Opening PDFs from bytes: Uses fitz.open(stream=pdf_bytes, filetype="pdf") to avoid temporary files.
- Text extraction: Reads text from the first page(s) to locate the dossier label quickly.
- Resource cleanup: Ensures doc.close() is called even on exceptions.

```mermaid
flowchart TD
Entry(["extract_dossier(pdf_bytes)"]) --> Open["fitz.open(stream=pdf_bytes, filetype='pdf')"]
Open --> ReadPages["Read text from first min(2, page_count) pages"]
ReadPages --> MatchLabel["_LABEL_RE.search(text)"]
MatchLabel --> FoundLabel{"Match found?"}
FoundLabel --> |Yes| ReturnLabel["Return matched group(1)"]
FoundLabel --> |No| MatchFallback["_FALLBACK_RE.search(text)"]
MatchFallback --> FoundFallback{"Match found?"}
FoundFallback --> |Yes| BuildToken["Build token 'group1-group2/group3'"]
FoundFallback --> |No| NoneResult["Return None"]
BuildToken --> CloseDoc["doc.close()"]
ReturnLabel --> CloseDoc
NoneResult --> CloseDoc
CloseDoc --> Exit(["Exit"])
```

**Diagram sources**
- [download_csj.py:103-127](file://download_csj.py#L103-L127)

**Section sources**
- [download_csj.py:103-127](file://download_csj.py#L103-L127)

### Pattern Matching System
- _LABEL_RE: Captures the dossier token directly after “Dosarul nr.” or similar labels. Designed to handle variations like “dosar”, “nr.”, “no.”, and optional hyphen separators.
- _FALLBACK_RE: Matches any dossier-shaped token when the label is absent.
- _YEAR_RE: Detects trailing two-digit years and expands them to four digits during normalization.

```mermaid
flowchart TD
Input["PDF text"] --> LabelSearch["_LABEL_RE.search(text)"]
LabelSearch --> LabelFound{"Match?"}
LabelFound --> |Yes| UseLabel["Use group(1) as dossier"]
LabelFound --> |No| FallbackSearch["_FALLBACK_RE.search(text)"]
FallbackSearch --> FallbackFound{"Match?"}
FallbackFound --> |Yes| Assemble["Assemble 'g1-g2/g3'"]
FallbackFound --> |No| NoMatch["No dossier found"]
UseLabel --> YearCheck{"--normalize-year?"}
Assemble --> YearCheck
YearCheck --> |Yes| ExpandYear["Expand '/YY' -> '/20YY'"]
YearCheck --> |No| KeepYear["Keep original year"]
ExpandYear --> Output["Dossier string"]
KeepYear --> Output
NoMatch --> OutputNone["None"]
```

**Diagram sources**
- [download_csj.py:64-79](file://download_csj.py#L64-L79)
- [download_csj.py:96-100](file://download_csj.py#L96-L100)
- [download_csj.py:103-127](file://download_csj.py#L103-L127)

**Section sources**
- [download_csj.py:64-79](file://download_csj.py#L64-L79)
- [download_csj.py:96-100](file://download_csj.py#L96-L100)
- [download_csj.py:103-127](file://download_csj.py#L103-L127)

### File Management: Sanitization and Year Normalization
- sanitize_filename(): Removes inner spaces, replaces invalid filesystem characters with hyphens, collapses multiple hyphens, and trims leading/trailing punctuation.
- normalize_year(): Expands two-digit years at the end of the token to four digits prior to sanitization so that "/" remains intact during replacement.

```mermaid
flowchart TD
Start(["Input dossier string"]) --> Strip["Strip whitespace"]
Strip --> CollapseSpaces["Collapse inner spaces"]
CollapseSpaces --> ReplaceInvalid["Replace invalid chars with '-'"]
ReplaceInvalid --> CollapseHyphens["Collapse multiple '-'"]
CollapseHyphens --> TrimEdges["Trim leading/trailing '.' and '-'"]
TrimEdges --> YearNorm{"--normalize-year?"}
YearNorm --> |Yes| Expand["Expand '/YY' -> '/20YY'"]
YearNorm --> |No| Keep["Keep as-is"]
Expand --> Final["Final sanitized name"]
Keep --> Final
```

**Diagram sources**
- [download_csj.py:88-100](file://download_csj.py#L88-L100)

**Section sources**
- [download_csj.py:88-100](file://download_csj.py#L88-L100)

### Manifest-Based Progress Tracking
- Load: Reads existing _manifest.csv entries into a set of done IDs.
- Append: After successful processing, appends a line with rid, status, and stem.
- Resume: Skips already-processed IDs unless --overwrite is specified.

```mermaid
flowchart TD
Start(["Start run"]) --> LoadManifest["load_manifest('_manifest.csv')"]
LoadManifest --> DoneSet{"IDs already done?"}
DoneSet --> |Yes| Skip["Skip these IDs unless --overwrite"]
DoneSet --> |No| Process["Process ID"]
Process --> WriteLine["Append '<rid>,ok,<stem>'"]
WriteLine --> Continue["Continue enumeration"]
```

**Diagram sources**
- [download_csj.py:129-137](file://download_csj.py#L129-L137)
- [download_csj.py:165-179](file://download_csj.py#L165-L179)
- [download_csj.py:203-207](file://download_csj.py#L203-L207)

**Section sources**
- [download_csj.py:129-137](file://download_csj.py#L129-L137)
- [download_csj.py:165-179](file://download_csj.py#L165-L179)
- [download_csj.py:203-207](file://download_csj.py#L203-L207)

### Thread-Safe Concurrent Operations
- Print lock: A threading.Lock ensures log messages are printed atomically.
- Manifest lock: A separate threading.Lock protects writes to the manifest file.
- Note: While --workers is accepted, the current main loop is sequential; the locks provide readiness for future concurrency enhancements.

```mermaid
classDiagram
class LogLock {
+print(msg) void
}
class ManifestLock {
+write(line) void
}
LogLock : "threading.Lock"
ManifestLock : "threading.Lock"
```

**Diagram sources**
- [download_csj.py:80-86](file://download_csj.py#L80-L86)
- [download_csj.py:182](file://download_csj.py#L182)

**Section sources**
- [download_csj.py:80-86](file://download_csj.py#L80-L86)
- [download_csj.py:182](file://download_csj.py#L182)

### Data Flow: From ID Enumeration to File Storage
- Enumeration: Starts at --start-id, increments by 1, stops at --end-id or auto-detected end.
- Download: GET request to the endpoint with id parameter.
- Validation: Checks for PDF magic bytes.
- Extraction: Uses regex patterns to find dossier number.
- Naming: Normalizes year (optional), sanitizes filename.
- Storage: Writes to a temporary .part file, then atomically renames to final path.
- Manifest: Records outcome and stem for resume capability.

```mermaid
sequenceDiagram
participant Orchestrator as "main()"
participant Worker as "process_id()"
participant HTTP as "requests.Session"
participant FS as "Filesystem"
participant Manifest as "_manifest.csv"
Orchestrator->>Worker : process_id(session, rid, args, manifest_fh)
Worker->>HTTP : GET /search_col_penal.php?id=<rid>
HTTP-->>Worker : Response bytes
Worker->>Worker : looks_like_pdf(content)
alt PDF valid
Worker->>Worker : extract_dossier(content)
Worker->>Worker : normalize_year (optional)
Worker->>Worker : sanitize_filename(dossier)
Worker->>FS : write .part then os.replace(path)
Worker->>Manifest : append "<rid>,ok,<stem>"
else Not PDF
Worker->>Manifest : append "<rid>,missing,<stem>"
end
Worker-->>Orchestrator : (status, detail)
```

**Diagram sources**
- [download_csj.py:140-179](file://download_csj.py#L140-L179)
- [download_csj.py:103-127](file://download_csj.py#L103-L127)
- [download_csj.py:88-100](file://download_csj.py#L88-L100)

**Section sources**
- [download_csj.py:140-179](file://download_csj.py#L140-L179)
- [download_csj.py:103-127](file://download_csj.py#L103-L127)
- [download_csj.py:88-100](file://download_csj.py#L88-L100)

### Error Handling Mechanisms
- Network errors: Catches requests.RequestException and returns an error status with a message.
- Invalid PDF: If content does not start with "%PDF-", marks as missing.
- Missing dossier: If no dossier number can be extracted, either skips or saves as unknown_id_<rid>.pdf depending on --keep-unknown.
- KeyboardInterrupt: Graceful interruption with a message indicating resumption via manifest.

```mermaid
flowchart TD
Start(["process_id"]) --> TryRequest["Try session.get(...)"]
TryRequest --> NetError{"RequestException?"}
NetError --> |Yes| ReturnErr["Return ('error', msg)"]
NetError --> |No| CheckPDF{"looks_like_pdf?"}
CheckPDF --> |No| ReturnMissing["Return ('missing', ...)"]
CheckPDF --> |Yes| Extract["extract_dossier()"]
Extract --> HasDossier{"Dossier found?"}
HasDossier --> |No| KeepUnknown{"--keep-unknown?"}
KeepUnknown --> |Yes| SaveUnknown["Save as unknown_id_<rid>.pdf"]
KeepUnknown --> |No| ReturnErr2["Return ('error', ...)"]
HasDossier --> |Yes| Save["Write file and update manifest"]
Save --> ReturnOk["Return ('ok', stem)"]
```

**Diagram sources**
- [download_csj.py:140-179](file://download_csj.py#L140-L179)

**Section sources**
- [download_csj.py:140-179](file://download_csj.py#L140-L179)

### Rate Limiting Strategies
- Delay between requests: --delay controls time.sleep() between each ID attempt to avoid overwhelming the server.
- Consecutive missing threshold: When auto-detecting end-of-range, the script assumes the range ended after a configurable number of consecutive missing responses (MISSING_STOP).

```mermaid
flowchart TD
Start(["After each ID"]) --> Sleep["time.sleep(args.delay)"]
Sleep --> Count["Update counts"]
Count --> MissingCheck{"status == 'missing'?"}
MissingCheck --> |Yes| IncConsec["consecutive_missing += 1"]
IncConsec --> Threshold{"consecutive_missing >= MISSING_STOP?"}
Threshold --> |Yes| Stop["Break loop (end of range)"]
Threshold --> |No| NextID["rid += 1"]
MissingCheck --> |No| ResetConsec["consecutive_missing = 0"]
ResetConsec --> NextID
```

**Diagram sources**
- [download_csj.py:215-252](file://download_csj.py#L215-L252)

**Section sources**
- [download_csj.py:215-252](file://download_csj.py#L215-L252)

### Auto-Detection Algorithm for End-of-Range
- Tracks consecutive_missing count.
- If --end-id is not provided and consecutive_missing reaches MISSING_STOP, logs and breaks out of the loop assuming the end of the ID range.
- Resets consecutive_missing whenever a non-missing status occurs.

```mermaid
flowchart TD
Start(["Loop iteration"]) --> Status["status from process_id()"]
Status --> IsMissing{"status == 'missing'?"}
IsMissing --> |Yes| Inc["consecutive_missing += 1"]
Inc --> CheckLimit{"args.end_id is None AND<br/>consecutive_missing >= MISSING_STOP?"}
CheckLimit --> |Yes| Break["log('assuming end of range')<br/>break"]
CheckLimit --> |No| Continue["continue"]
IsMissing --> |No| Reset["consecutive_missing = 0"]
Reset --> Continue
```

**Diagram sources**
- [download_csj.py:215-252](file://download_csj.py#L215-L252)

**Section sources**
- [download_csj.py:215-252](file://download_csj.py#L215-L252)

## Dependency Analysis
External dependencies:
- requests: Used for HTTP requests with persistent sessions.
- PyMuPDF (pymupdf): Used for opening PDFs from bytes and extracting text.

```mermaid
graph TB
App["download_csj.py"] --> Req["requests>=2.28"]
App --> MuPDF["PyMuPDF>=1.23"]
```

**Diagram sources**
- [requirements.txt:1-3](file://requirements.txt#L1-L3)
- [download_csj.py:48-59](file://download_csj.py#L48-L59)

**Section sources**
- [requirements.txt:1-3](file://requirements.txt#L1-L3)
- [download_csj.py:48-59](file://download_csj.py#L48-L59)

## Performance Considerations
- Connection reuse: Using a persistent requests.Session reduces TCP handshake overhead.
- Atomic writes: Writing to a .part file and renaming avoids partial files on crash.
- Early text extraction: Reading only the first few pages minimizes I/O and CPU usage.
- Regex efficiency: Two targeted patterns minimize backtracking and false positives.
- Rate limiting: Adjustable delay prevents server overload and potential throttling.
- Resumability: Manifest allows restarting without reprocessing completed IDs.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Missing dependency errors: Ensure requests and PyMuPDF are installed per requirements.txt.
- Network timeouts: Increase timeout or adjust --delay; verify network connectivity and server availability.
- No PDF for ID: Indicates missing or invalid ID; consider adjusting --start-id and --end-id or relying on auto-detection.
- Dossier extraction failures: Some PDFs may not contain readable text; use --keep-unknown to retain files as unknown_id_<id>.pdf.
- Filename conflicts: Use --overwrite to re-download existing files; otherwise, they will be skipped.
- Interrupted runs: Re-run the script; progress is saved in _manifest.csv and will resume automatically.

**Section sources**
- [download_csj.py:48-59](file://download_csj.py#L48-L59)
- [download_csj.py:140-179](file://download_csj.py#L140-L179)
- [download_csj.py:253-261](file://download_csj.py#L253-L261)

## Conclusion
The CSJ PDF Downloader implements a robust pipeline for enumerating, downloading, and organizing penal decisions from the CSJ database. It leverages a persistent HTTP client, efficient PDF text extraction with PyMuPDF, precise regex-based dossier extraction, safe filename generation, and resilient manifest-based progress tracking. Error handling, rate limiting, and auto-detection ensure reliable operation even under variable network conditions and incomplete data ranges. The design balances simplicity with reliability, making it suitable for large-scale batch processing.

[No sources needed since this section summarizes without analyzing specific files]