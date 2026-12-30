---
kind: external_dependency
name: Moldova Supreme Court jurisprudence database (jurisprudenta.csj.md)
slug: csj-jurisprudenta-moldova
category: external_dependency
category_hints:
    - framework_behavior
    - client_constraint
scope:
    - '**'
source_files:
    - download_csj.py
---

### Role
The public jurisprudence database of the Penal Section of the Supreme Court of Justice of the Republic of Moldova; the project downloads its published decisions as PDFs.

### Durable integration shape
- Do NOT rely on the on-page results grid endpoint for scripted clients: it is broken server-side and always returns a single fixed row regardless of page/rows/filters/session cookie, so it cannot be enumerated programmatically.
- Instead, iterate the internal record ids, which are plain sequential integers, and fetch each decision through the per-record detail URL, which returns the PDF file itself rather than an HTML page.
- Because the grid cannot supply the authoritative display value, the dossier number used for file naming is read from the text inside each downloaded PDF (the "Dosarul nr." label), not from the site listing.
- Confirm the exact request parameters against the live site before relying on them.