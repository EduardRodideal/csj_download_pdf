#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Automated downloader for the PDF decisions in the database of the Penal
Section of the Supreme Court of Justice of the Republic of Moldova:

    https://jurisprudenta.csj.md/db_col_penal.php

You tell it WHICH procedure, WHICH year and HOW MANY decisions to fetch:

    python download_csj.py --procedure 4 --year 2023 --count 50
    python download_csj.py --procedure "Cerere de str\u0103mutare" --year 2024 --all
    python download_csj.py --procedure 1 --year 2026 --count 100 --out pdfs

For a given procedure + year it downloads the most recent decisions first
(from the end of the year backwards to the start of the year).

How it works
------------
The site's grid is powered by an AJAX endpoint (col_penal_grid.php). It only
returns real data when called exactly the way the browser does:
  * over HTTPS,
  * with header  X-Requested-With: XMLHttpRequest,
  * with the grouping sort  sidx="data_pronuntare desc, data_pronuntare".
Once reproduced, we can filter server-side by "Procedura" and by the
pronouncement date, and page through the results (rows=500).

Each grid row already carries the internal id and the "Num\u0103rul dosarului"
exactly as displayed on the site, so:
  * the PDF is downloaded from search_col_penal.php?id=<id>,
  * the file is named after the dossier number, with "/" (and any other
    character illegal on Windows) replaced by "-".
No text extraction from the PDF is needed and no year is guessed.
"""

import argparse
import json
import os
import re
import sys
import threading
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor, as_completed

try:
    import requests
except ImportError:
    sys.exit("Missing dependency 'requests'. Install with: pip install requests")

# Windows consoles often default to a legacy code page (cp437/cp850) that
# cannot encode Romanian diacritics; force UTF-8 so printing never crashes.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8")
    except Exception:
        pass

BASE_URL = "https://jurisprudenta.csj.md"
GRID_ENDPOINT = f"{BASE_URL}/col_penal_grid.php"
PDF_ENDPOINT = f"{BASE_URL}/search_col_penal.php"

# The 8 procedure types shown in the "Procedura" column of the site.
PROCEDURES = [
    "Admisibilitatea recursului",
    "Cerere de reabilitare",
    "Cerere de revizuire",
    "Cerere de strămutare",
    "Examinarea altor cereri",
    "Recurs în anulare",
    "Recurs împotriva hotărârii judecătorești pentru care nu este "
    "prevăzută calea de atac apelul",
    "Recurs împotriva hotărârii instanței de apel",
]

_INVALID_FN_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
PAGE_ROWS = 500


def strip_accents(text):
    return "".join(
        c for c in unicodedata.normalize("NFD", text)
        if unicodedata.category(c) != "Mn"
    )


def make_session(proxy=None):
    s = requests.Session()
    s.headers.update({
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                      "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36",
        "Referer": f"{BASE_URL}/db_col_penal.php",
        "X-Requested-With": "XMLHttpRequest",
        "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
    })
    if proxy:
        # Applies to both http and https. For socks5:// proxies requests needs
        # the PySocks package (installed via 'requests[socks]').
        s.proxies = {"http": proxy, "https": proxy}
    return s


class ProxyPool:
    """Rotates through a list of proxy/VPN endpoints (or a single 'direct'
    connection when no proxies are configured)."""

    def __init__(self, proxies):
        self.proxies = list(proxies) if proxies else [None]
        self.index = 0

    @property
    def current(self):
        return self.proxies[self.index % len(self.proxies)]

    def rotate(self):
        self.index += 1
        return self.current

    @property
    def rotating(self):
        return len(self.proxies) > 1


def load_proxies(single, file_path):
    proxies = []
    if single:
        proxies.append(single.strip())
    if file_path:
        if not os.path.exists(file_path):
            sys.exit(f"Proxies file not found: {file_path}")
        with open(file_path, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.split("#", 1)[0].strip()
                if line:
                    proxies.append(line)
    return proxies


def resolve_procedure(value):
    """Accept a 1-based number, or a (possibly accent/case-insensitive) name."""
    value = value.strip()
    if value.isdigit() and 1 <= int(value) <= len(PROCEDURES):
        return PROCEDURES[int(value) - 1]
    norm = strip_accents(value).lower()
    matches = [p for p in PROCEDURES if strip_accents(p).lower() == norm]
    if not matches:
        matches = [p for p in PROCEDURES if norm in strip_accents(p).lower()]
    if len(matches) == 1:
        return matches[0]
    if len(matches) > 1:
        print("Ambiguous procedure. Matches:")
        for p in matches:
            print(f"  - {p}")
        sys.exit(1)
    print("Unknown procedure. Available procedures:")
    for i, p in enumerate(PROCEDURES, 1):
        print(f"  {i}. {p}")
    sys.exit(1)


def grid_page(session, filters, page, retries=4, timeout=60):
    body = {
        "_search": "true" if filters else "false",
        "nd": str(int(time.time() * 1000)),
        "rows": str(PAGE_ROWS),
        "page": str(page),
        "sidx": "data_pronuntare desc, data_pronuntare",
        "sord": "desc",
    }
    if filters:
        body["filters"] = json.dumps(filters, ensure_ascii=False)
    last = None
    for attempt in range(1, retries + 1):
        try:
            # Small connect timeout so a throttled/unreachable server fails
            # fast and we retry, instead of hanging on the full read timeout.
            resp = session.post(GRID_ENDPOINT, data=body, timeout=(15, timeout))
            resp.raise_for_status()
            return resp.json()
        except (requests.RequestException, ValueError) as exc:
            last = exc
            time.sleep(min(2 ** attempt, 15))
    raise RuntimeError(
        f"Grid request failed after {retries} attempts (page {page}): {last}. "
        "The CSJ server may be rate-limiting you; wait a few minutes and re-run."
    )


def build_filters(procedure, year):
    rules = [{"field": "procedura_examinare", "op": "cn", "data": procedure}]
    if year:
        rules.append({"field": "data_pronuntare", "op": "ge", "data": f"{year}-01-01"})
        rules.append({"field": "data_pronuntare", "op": "le", "data": f"{year}-12-31"})
    return {"groupOp": "AND", "search": True, "rules": rules}


def enumerate_decisions(session, procedure, year, limit):
    """Return list of dicts {id, dossier, date} sorted newest-first.

    Stops early once we have collected enough (when a limit is set)."""
    filters = build_filters(procedure, year)
    results = []
    seen_ids = set()
    page = 1
    while True:
        data = grid_page(session, filters, page)
        rows = data.get("rows", [])
        if not rows:
            break
        for row in rows:
            cell = row.get("cell", [])
            if len(cell) < 7:
                continue
            rid = str(row.get("id", "")).strip()
            dossier = cell[1].strip()
            date = cell[2].strip()
            proc = cell[6].strip()
            if not rid or rid in seen_ids:
                continue
            # Safety net: re-check the year locally (server filter is a
            # 'contains'/'ge/le' combo, but be strict about the year).
            if year and not date.startswith(str(year)):
                continue
            seen_ids.add(rid)
            results.append({"id": rid, "dossier": dossier, "date": date, "procedure": proc})
        if limit and len(results) >= limit:
            break
        if len(rows) < PAGE_ROWS:
            break
        page += 1

    # Ensure newest-first ordering (end of year -> start of year).
    results.sort(key=lambda r: r["date"], reverse=True)
    if limit:
        results = results[:limit]
    return results


def sanitize_filename(dossier):
    name = _INVALID_FN_CHARS.sub("-", dossier.strip())
    name = re.sub(r"\s+", "", name)          # drop inner whitespace
    name = re.sub(r"-{2,}", "-", name)       # collapse repeated dashes
    return name.strip(".-") or "unnamed"


class RateLimiter:
    """Ensure at least `min_interval` seconds between the START of successive
    requests. Makes --delay meaningful even with multiple parallel workers."""

    def __init__(self, min_interval):
        self.min_interval = max(0.0, float(min_interval))
        self.lock = threading.Lock()
        self.next_time = 0.0

    def wait(self):
        if self.min_interval <= 0:
            return
        with self.lock:
            now = time.time()
            scheduled = max(now, self.next_time)
            self.next_time = scheduled + self.min_interval
        sleep_for = scheduled - now
        if sleep_for > 0:
            time.sleep(sleep_for)


def download_one(session, item, out_dir, args, used_names, names_lock, limiter):
    rid = item["id"]
    stem = sanitize_filename(item["dossier"])
    # Deterministically claim a unique file name. Two different decisions can
    # share the same dossier number; without this the second would be silently
    # skipped (and its PDF lost), which is why a count of 717 produced 716 files.
    with names_lock:
        name = stem if stem not in used_names else f"{stem}__id{rid}"
        used_names.add(name)
    path = os.path.join(out_dir, f"{name}.pdf")
    if os.path.exists(path) and not args.overwrite:
        return ("skip", name)

    last_err = None
    for attempt in range(1, args.retries + 1):
        try:
            limiter.wait()   # pace the START of requests (works with any workers)
            # (connect, read) timeout: a stalled connection now fails fast
            # instead of hanging forever, then we retry with backoff.
            resp = session.get(PDF_ENDPOINT, params={"id": rid},
                               timeout=(10, args.timeout))
            resp.raise_for_status()
            content = resp.content
            if content[:5] != b"%PDF-":
                last_err = "response was not a PDF"
            else:
                tmp = path + ".part"
                with open(tmp, "wb") as fh:
                    fh.write(content)
                os.replace(tmp, path)
                return ("ok", name)
        except requests.RequestException as exc:
            last_err = str(exc)
        if attempt < args.retries:
            time.sleep(min(2 ** attempt, 10))
    return ("error", f"{name} (id={rid}): {last_err}")


def clean_path(p):
    """Trim whitespace and any surrounding quotes the user may have pasted."""
    p = (p or "").strip()
    while len(p) >= 2 and p[0] == p[-1] and p[0] in ('"', "'"):
        p = p[1:-1].strip()
    return p


def _ask_float(prompt, default):
    raw = input(prompt).strip()
    if not raw:
        return default
    try:
        return float(raw)
    except ValueError:
        print(f"  (not a number, keeping {default})")
        return default


def _ask_int(prompt, default):
    raw = input(prompt).strip()
    if not raw:
        return default
    try:
        return max(1, int(raw))
    except ValueError:
        print(f"  (not a number, keeping {default})")
        return default


def interactive_setup(default_delay, default_workers):
    print("Available procedures:")
    for i, p in enumerate(PROCEDURES, 1):
        print(f"  {i}. {p}")
    proc = input("\nProcedure (number or name): ").strip()
    year = input("Year (empty = all years): ").strip()
    cnt = input("How many decisions to download (empty = all): ").strip()
    out = input("Output folder WITHOUT quotes (e.g. C:\\CSJ\\2023; default 'pdfs'): ").strip()
    delay = _ask_float(f"Delay between downloads in seconds (Enter = {default_delay}): ",
                       default_delay)
    workers = _ask_int(f"Number of parallel workers (Enter = {default_workers}): ",
                       default_workers)
    return (proc, (int(year) if year else None), (int(cnt) if cnt else None),
            out, delay, workers)


def main():
    ap = argparse.ArgumentParser(
        prog="csj-download",
        description="Download CSJ (Moldova) Penal Section decisions filtered by "
                    "procedure and year.")
    ap.add_argument("--procedure", help="procedure: number 1-8 or (part of) its name")
    ap.add_argument("--year", type=int, help="pronouncement year (omit = all years)")
    ap.add_argument("--count", type=int, help="download only the most recent N decisions")
    ap.add_argument("--all", action="store_true", help="download ALL matching decisions")
    ap.add_argument("--out", default=None,
                    help="target folder for the PDFs (any relative or absolute "
                         "path; created if missing). Default: ./pdfs")
    ap.add_argument("--delay", type=float, default=1.5,
                    help="seconds between downloads (default 1.5, polite pace)")
    ap.add_argument("--workers", type=int, default=1, help="parallel downloads (default 1)")
    ap.add_argument("--timeout", type=float, default=60, help="read timeout per PDF (default 60s)")
    ap.add_argument("--retries", type=int, default=3, help="attempts per PDF (default 3)")
    ap.add_argument("--proxy", help="single proxy/VPN endpoint, e.g. socks5://127.0.0.1:1080 "
                                    "or http://user:pass@host:port")
    ap.add_argument("--proxies-file",
                    help="file with one proxy/VPN endpoint per line; the script "
                         "rotates through them when blocked")
    ap.add_argument("--block-threshold", type=int, default=4,
                    help="consecutive errors that trigger an IP switch (default 4)")
    ap.add_argument("--cooldown", type=float, default=20,
                    help="seconds to pause after switching IP on a block (default 20)")
    ap.add_argument("--overwrite", action="store_true", help="re-download existing files")
    ap.add_argument("--list-procedures", action="store_true", help="list procedures and exit")
    args = ap.parse_args()

    if args.list_procedures:
        for i, p in enumerate(PROCEDURES, 1):
            print(f"{i}. {p}")
        return

    if not args.procedure:
        proc, year, count, out, delay, workers = interactive_setup(
            args.delay, args.workers)
        args.procedure = proc
        args.year = year
        args.count = count
        args.delay = delay
        args.workers = workers
        if not args.out:
            args.out = out

    # Fall back to ./pdfs when no folder was given on the command line or prompt.
    if not args.out:
        args.out = "pdfs"
    # Strip accidental surrounding quotes/spaces (common when pasting a path).
    args.out = clean_path(args.out)

    procedure = resolve_procedure(args.procedure)
    limit = None if args.all else args.count

    pool = ProxyPool(load_proxies(args.proxy, args.proxies_file))
    if pool.proxies[0]:
        print(f"Using {len(pool.proxies)} proxy/VPN endpoint(s); "
              f"rotation {'enabled' if pool.rotating else 'off (single proxy)'}.")
    session = make_session(pool.current)
    print(f"Enumerating decisions for procedure: {procedure}")
    if args.year:
        print(f"Year: {args.year}")
    items = enumerate_decisions(session, procedure, args.year, limit)
    if not items:
        print("No decisions matched the given criteria.")
        return
    scope = f"the {len(items)} most recent" if limit else f"all {len(items)}"
    print(f"Found {len(items)} decision(s); will download {scope} "
          f"(newest first: {items[0]['date']} .. {items[-1]['date']}).")

    os.makedirs(args.out, exist_ok=True)
    counts = {"ok": 0, "skip": 0, "error": 0}
    errors = []
    used_names = set()
    names_lock = threading.Lock()
    consecutive_errors = 0

    def report(status, detail):
        counts[status] += 1
        if status == "error":
            errors.append(detail)
        done = sum(counts.values())
        print(f"[{done}/{len(items)}] {status:<5} {detail}", flush=True)

    def handle_status(status):
        """Update the consecutive-error streak and, on a block, switch IP."""
        nonlocal session, consecutive_errors
        if status == "error":
            consecutive_errors += 1
        elif status in ("ok", "skip"):
            consecutive_errors = 0
            return
        if consecutive_errors and consecutive_errors % args.block_threshold == 0:
            new_proxy = pool.rotate()
            session = make_session(new_proxy)
            label = new_proxy or "a fresh direct connection (reconnect your "\
                  "VPN/hotspot to get a new IP)"
            print(f"\n!! {consecutive_errors} consecutive errors -> likely IP block. "
                  f"Switching to: {label}. Cooling down {args.cooldown:g}s...\n",
                  flush=True)
            time.sleep(args.cooldown)

    limiter = RateLimiter(args.delay)

    if args.workers <= 1:
        for item in items:
            status, detail = download_one(session, item, args.out, args,
                                          used_names, names_lock, limiter)
            report(status, detail)
            handle_status(status)
    else:
        # With multiple workers IP rotation is not applied (a shared session is
        # used); prefer --workers 1 when relying on proxy rotation.
        with ThreadPoolExecutor(max_workers=args.workers) as ex:
            futs = {ex.submit(download_one, session, it, args.out, args,
                              used_names, names_lock, limiter): it for it in items}
            for fut in as_completed(futs):
                report(*fut.result())

    print("\n==== Finished ====")
    print(f"Downloaded: {counts['ok']} | Skipped (already present): {counts['skip']} "
          f"| Errors: {counts['error']}")
    print(f"Files are in: {os.path.abspath(args.out)}")
    if errors:
        print("First errors:")
        for e in errors[:20]:
            print("  -", e)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nInterrupted by user. Re-run to resume (existing files are skipped).")
        sys.exit(130)
