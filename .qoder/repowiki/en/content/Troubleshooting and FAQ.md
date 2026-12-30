# Troubleshooting and FAQ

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
10. [Appendices](#appendices)

## Introduction
This document provides troubleshooting guidance and frequently asked questions for the CSJ PDF Downloader, a script that enumerates internal IDs to download PDF decisions from the Penal Section of the Supreme Court of Justice of the Republic of Moldova. It covers network connectivity issues, PDF parsing failures, file permission errors, performance tuning, interrupted downloads, manifest corruption recovery, error message interpretation, supported formats, ID ranges, rate limits, legal considerations, and diagnostic/logging tips.

## Project Structure
The project is minimal:
- A single Python entry point that performs HTTP requests, parses PDFs, writes files, and maintains a CSV manifest for resumability.
- A requirements file listing runtime dependencies.

```mermaid
graph TB
A["User"] --> B["download_csj.py<br/>CLI + main loop"]
B --> C["requests.Session<br/>HTTP client"]
B --> D["PyMuPDF (fitz)<br/>PDF text extraction"]
B --> E["Filesystem<br/>Output folder + _manifest.csv"]
C --> F["CSJ Server<br/>search_col_penal.php?id=<N>"]
```

**Diagram sources**
- [download_csj.py:41-63](file://download_csj.py#L41-L63)
- [download_csj.py:140-179](file://download_csj.py#L140-L179)
- [download_csj.py:185-265](file://download_csj.py#L185-L265)

**Section sources**
- [download_csj.py:1-39](file://download_csj.py#L1-L39)
- [requirements.txt:1-3](file://requirements.txt#L1-L3)

## Core Components
- CLI and argument handling: output directory, start/end IDs, limit, workers, delay, overwrite, year normalization, keep unknown.
- HTTP client: persistent session with headers; timeout on each request.
- PDF processing: validates PDF magic bytes, extracts dossier number via regexes, normalizes two-digit years, sanitizes filenames.
- Resumability: CSV manifest tracks processed IDs; safe partial writes using .part then atomic replace.
- Concurrency: optional worker threads; thread-safe logging and manifest writes.

Key responsibilities are implemented in:
- Argument parsing and orchestration: [download_csj.py:185-265](file://download_csj.py#L185-L265)
- Single-ID workflow: [download_csj.py:140-179](file://download_csj.py#L140-L179)
- PDF parsing helpers: [download_csj.py:103-127](file://download_csj.py#L103-L127)
- Manifest I/O: [download_csj.py:129-137](file://download_csj.py#L129-L137), [download_csj.py:165-179](file://download_csj.py#L165-L179)

**Section sources**
- [download_csj.py:41-79](file://download_csj.py#L41-L79)
- [download_csj.py:103-179](file://download_csj.py#L103-L179)
- [download_csj.py:185-265](file://download_csj.py#L185-L265)

## Architecture Overview
End-to-end flow for one ID:

```mermaid
sequenceDiagram
participant U as "User"
participant M as "main()"
participant P as "process_id()"
participant S as "requests.Session"
participant X as "PyMuPDF/fitz"
participant FS as "Filesystem"
U->>M : Run script with args
M->>FS : Ensure output dir, open _manifest.csv
loop For each id
M->>P : process_id(session, rid, args, manifest_fh)
P->>S : GET search_col_penal.php?id=rid
S-->>P : Response content or exception
alt Not a PDF
P-->>M : status="missing"
else Valid PDF
P->>X : fitz.open(stream=pdf_bytes)
X-->>P : Text from first pages
P->>P : Extract dossier number, normalize year, sanitize filename
P->>FS : Write .part then os.replace(path)
P->>FS : Append rid to _manifest.csv
P-->>M : status="ok"
end
M->>M : Update counts, log every 25 ids
end
M-->>U : Summary and output path
```

**Diagram sources**
- [download_csj.py:140-179](file://download_csj.py#L140-L179)
- [download_csj.py:185-265](file://download_csj.py#L185-L265)

## Detailed Component Analysis

### Download Loop and Resumability
- The main loop iterates IDs, respects --start-id/--end-id/--limit, skips already-processed IDs unless --overwrite, and auto-stops after consecutive missing responses when no explicit end ID is set.
- Progress is persisted per successful step into _manifest.csv. Interrupted runs resume from the last recorded ID.

```mermaid
flowchart TD
Start(["Start main()"]) --> Init["Create output dir<br/>Load manifest"]
Init --> Loop{"Next ID within range?"}
Loop --> |No| Finish(["Print summary"])
Loop --> |Yes| TryDownload["GET /search_col_penal.php?id=N"]
TryDownload --> IsPDF{"Content starts with %PDF- ?"}
IsPDF --> |No| Missing["status='missing'<br/>count consecutive_missing"]
IsPDF --> |Yes| Parse["Extract dossier number<br/>Normalize year if enabled<br/>Sanitize filename"]
Parse --> Exists{"File exists and not overwrite?"}
Exists --> |Yes| Skip["status='skip'"]
Exists --> |No| Save["Write .part then os.replace()<br/>Append to manifest"]
Save --> OK["status='ok'"]
Missing --> Next["Update counters, maybe stop"]
OK --> Next
Skip --> Next
Next --> Loop
```

**Diagram sources**
- [download_csj.py:185-265](file://download_csj.py#L185-L265)
- [download_csj.py:140-179](file://download_csj.py#L140-L179)

**Section sources**
- [download_csj.py:185-265](file://download_csj.py#L185-L265)
- [download_csj.py:129-137](file://download_csj.py#L129-L137)

### PDF Parsing and Naming Logic
- Validates PDF by checking magic bytes before attempting to parse.
- Uses PyMuPDF to read text from the first couple of pages and extract the dossier number using a primary label-based regex and a fallback pattern.
- Normalizes two-digit years to four digits unless disabled, then sanitizes illegal characters for filenames.

```mermaid
flowchart TD
Entry(["extract_dossier(pdf_bytes)"]) --> Open["fitz.open(stream=...)"]
Open --> ReadText["Concatenate text from first pages"]
ReadText --> MatchLabel{"Primary label match?"}
MatchLabel --> |Yes| ReturnLabel["Return matched token"]
MatchLabel --> |No| MatchFallback{"Fallback match?"}
MatchFallback --> |Yes| BuildToken["Build 'prefix-number/year' token"]
MatchFallback --> |No| None["Return None"]
ReturnLabel --> Exit(["Exit"])
BuildToken --> Exit
None --> Exit
```

**Diagram sources**
- [download_csj.py:103-127](file://download_csj.py#L103-L127)

**Section sources**
- [download_csj.py:64-79](file://download_csj.py#L64-L79)
- [download_csj.py:103-127](file://download_csj.py#L103-L127)

### Concurrency and Thread Safety
- Optional parallelism via workers; print statements and manifest writes are protected by locks to avoid interleaving and corruption.

**Section sources**
- [download_csj.py:80-86](file://download_csj.py#L80-L86)
- [download_csj.py:182-183](file://download_csj.py#L182-L183)

## Dependency Analysis
Runtime dependencies are declared in requirements.txt and imported at startup with clear exit messages if missing.

```mermaid
graph LR
RQ["requests>=2.28"] --> APP["download_csj.py"]
PM["PyMuPDF>=1.23"] --> APP
```

**Diagram sources**
- [requirements.txt:1-3](file://requirements.txt#L1-L3)
- [download_csj.py:48-59](file://download_csj.py#L48-L59)

**Section sources**
- [requirements.txt:1-3](file://requirements.txt#L1-L3)
- [download_csj.py:48-59](file://download_csj.py#L48-L59)

## Performance Considerations
- Network latency and server responsiveness:
  - Increase --delay to reduce load and avoid throttling.
  - Use --workers > 1 only if the server tolerates concurrency; otherwise keep default 1.
  - Adjust --timeout behavior by relying on the built-in per-request timeout; do not lower it below typical server response times.
- Disk I/O:
  - Prefer fast local storage for the output directory.
  - Avoid excessive concurrent writes; use moderate --workers.
- Memory:
  - Each PDF is fully loaded into memory for parsing; large batches may benefit from sequential processing (--workers=1).
- Auto-stop optimization:
  - When scanning a large ID space without --end-id, the script stops after a run of consecutive missing responses; tune this behavior by providing an explicit --end-id if you know the range.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide

### Common Error Messages and Solutions
- Missing dependency 'requests'. Install with: pip install requests
  - Cause: requests not installed.
  - Fix: Install dependencies listed in requirements.txt.
- Missing dependency 'PyMuPDF'. Install with: pip install pymupdf
  - Cause: PyMuPDF not installed.
  - Fix: Install PyMuPDF as specified in requirements.txt.
- request failed: <exception>
  - Cause: Network error, DNS failure, TLS issue, or server returned non-2xx.
  - Fix: Verify internet connectivity, proxy settings, firewall rules, and server availability. Retry later or increase --delay.
- no PDF for this id
  - Cause: Endpoint returned non-PDF content for the given ID.
  - Fix: Confirm the ID exists; skip or adjust your ID range.
- could not read dossier number from PDF
  - Cause: PDF text did not match expected patterns.
  - Fix: Enable --keep-unknown to save these files anyway, or inspect the PDF manually.
- Interrupted. Re-run to resume (progress is saved in _manifest.csv).
  - Cause: Script was stopped mid-run.
  - Fix: Re-run the same command; it will resume from the last recorded ID.

**Section sources**
- [download_csj.py:48-59](file://download_csj.py#L48-L59)
- [download_csj.py:140-179](file://download_csj.py#L140-L179)
- [download_csj.py:253-255](file://download_csj.py#L253-L255)

### Network Connectivity Problems
- Symptoms: Frequent "request failed" errors, timeouts, or slow progress.
- Actions:
  - Check DNS and outbound connectivity to the server domain.
  - If behind a proxy, configure your environment so requests uses it.
  - Increase --delay to be polite and reduce server-side throttling.
  - Reduce --workers to 1 if you see many connection resets.
  - Validate that the endpoint returns PDFs for known IDs.

**Section sources**
- [download_csj.py:140-147](file://download_csj.py#L140-L147)
- [download_csj.py:185-265](file://download_csj.py#L185-L265)

### PDF Parsing Failures
- Symptoms: "could not read dossier number from PDF" or files named unknown_id_<id>.pdf.
- Causes:
  - PDF does not contain the expected dossier label.
  - Corrupted or incomplete download.
- Actions:
  - Inspect the downloaded file to confirm integrity.
  - Use --keep-unknown to retain such files for manual review.
  - If many fail, suspect server-side changes; consider adjusting expectations or contacting maintainers.

**Section sources**
- [download_csj.py:103-127](file://download_csj.py#L103-L127)
- [download_csj.py:153-163](file://download_csj.py#L153-L163)

### File Permission Errors
- Symptoms: Cannot create output directory or write files.
- Actions:
  - Ensure the target --out directory exists and is writable by the user running the script.
  - On Windows, verify no antivirus or enterprise policies block writing to the folder.
  - If you see leftover .part files, remove them and re-run; the script uses atomic replace for final files.

**Section sources**
- [download_csj.py:172-179](file://download_csj.py#L172-L179)
- [download_csj.py:203-205](file://download_csj.py#L203-L205)

### Handling Interrupted Downloads
- Behavior:
  - The script logs interruption and persists progress in _manifest.csv.
  - Re-running resumes from the last recorded ID unless --overwrite is used.
- Recovery steps:
  - Re-run the exact same command to continue.
  - If you want to force redownload, add --overwrite.
  - If the manifest appears corrupted, back it up and truncate invalid lines; the loader ignores malformed entries.

**Section sources**
- [download_csj.py:129-137](file://download_csj.py#L129-L137)
- [download_csj.py:253-255](file://download_csj.py#L253-L255)

### Manifest Corruption Recovery
- Symptoms: Unexpected skips or duplicate work.
- Actions:
  - Back up _manifest.csv.
  - Remove or comment out malformed rows; the loader splits on comma and reads the first field.
  - Re-run; the script appends new entries safely.

**Section sources**
- [download_csj.py:129-137](file://download_csj.py#L129-L137)

### Supported PDF Formats and Maximum ID Ranges
- Supported format: Standard PDFs recognized by magic bytes and readable by PyMuPDF.
- ID ranges:
  - Internal IDs are sequential integers starting near 2.
  - The script can auto-detect the end of the range by stopping after consecutive missing responses when --end-id is not provided.
  - You can explicitly bound the scan with --start-id and --end-id.

**Section sources**
- [download_csj.py:1-39](file://download_csj.py#L1-L39)
- [download_csj.py:185-265](file://download_csj.py#L185-L265)

### Server Rate Limits and Best Practices
- The script includes a default delay between requests and supports --workers and --delay.
- Recommendations:
  - Keep --workers=1 unless you confirm the server handles concurrency.
  - Increase --delay to be respectful of server capacity.
  - Monitor for HTTP errors indicating throttling; back off further if needed.

**Section sources**
- [download_csj.py:185-265](file://download_csj.py#L185-L265)

### Legal Considerations for Bulk Downloading
- Always comply with applicable laws and terms of service of the source website.
- Respect copyright and data protection regulations in your jurisdiction.
- Use bulk downloading responsibly; avoid aggressive scraping that may disrupt services.

[No sources needed since this section provides general guidance]

### Diagnostic Commands and Logging Interpretation
- Basic diagnostics:
  - Verify dependencies: ensure requests and PyMuPDF are installed as per requirements.txt.
  - Test connectivity to the server domain from your machine.
  - Confirm the output directory is writable.
- Interpreting logs:
  - Periodic summaries show counts of ok, skip, missing, and error per batch of 25 IDs.
  - Per-error lines include the failing ID and reason.
  - Final summary reports totals and the absolute path to the output folder.
- Useful flags:
  - --limit to cap runs during testing.
  - --no-normalize-year to preserve original two-digit years.
  - --keep-unknown to retain PDFs without recognizable dossier numbers.

**Section sources**
- [download_csj.py:185-265](file://download_csj.py#L185-L265)

## Conclusion
Use this guide to diagnose and resolve common issues with the CSJ PDF Downloader. For most problems, check network connectivity, permissions, and the manifest state. Tune performance with --workers and --delay based on your environment and server behavior. When in doubt, re-run to resume from the last recorded progress.

[No sources needed since this section summarizes without analyzing specific files]

## Appendices

### Quick Reference: Key Arguments
- --out: Output folder (default ./pdfs)
- --start-id: First internal ID (default 2)
- --end-id: Last ID to try (optional)
- --limit: Stop after N successful results
- --workers: Parallel downloads (default 1)
- --delay: Seconds between requests (default 0.2)
- --overwrite: Re-download existing files
- --no-normalize-year: Keep two-digit years as printed
- --keep-unknown: Save PDFs without a readable dossier number

**Section sources**
- [download_csj.py:185-201](file://download_csj.py#L185-L201)