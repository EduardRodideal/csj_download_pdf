#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Adauga numarul de pagini PDF la numele fiecarui folder dintr-o structura sortata.

Pornind de la un folder rădăcină (de obicei "sortate"), numără paginile din
fiecare PDF și redenumște fiecare folder adăugând sufixul "_pag_<N>", unde N e
numărul total de pagini din acel folder (recursiv, inclusiv subfolderele).

Exemple:
    sortate                      -> sortate_pag_12987
    recurs_admis_329             -> recurs_admis_329_pag_5673
    cereri_revizuire/respins_1   -> cereri_revizuire_pag_X/respins_1_pag_Y

Re-rularea este sigura: un sufix "_pag_<N>" existent este inlocuit, nu adaugat
de doua ori.

Utilizare
---------
    python count_pages.py C:\\CSJ\\sortate            # redenumeste efectiv
    python count_pages.py C:\\CSJ\\sortate --dry-run  # doar raporteaza
"""

import argparse
import os
import re
import sys
from collections import defaultdict

try:
    import pymupdf
except ImportError:
    sys.exit("Dependenta 'pymupdf' lipseste. Instaleaza cu: uv pip install pymupdf")

# Consola Windows foloseste adesea o pagina de cod mostenita (cp437/cp850);
# fortam UTF-8 ca afisarea numerelor/solutiilor sa nu crapeze.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8")
    except Exception:
        pass

# Sufixul de pagini pe care il punem/înlocuim la finalul numelui de folder.
_PAG_SUFFIX = re.compile(r"_pag_\d+$")


def _pdf_page_count(path, cache):
    """Numarul de pagini al unui PDF (with cache)."""
    if path in cache:
        return cache[path]
    n = 0
    try:
        with pymupdf.open(path) as doc:
            n = doc.page_count
    except Exception as exc:
        print(f"  [AVERTISMENT] nu pot numara paginile pentru {os.path.basename(path)}: {exc}")
    cache[path] = n
    return n


def count_pages_by_dir(root):
    """Intoarce (count_recursiv_per_folder, total_pagini).

    count_recursiv_per_folder[folder] = suma paginilor tuturor PDF-urilor din
    folderul respectiv, inclusiv cele din subfoldere.
    """
    counts = defaultdict(int)
    cache = {}
    root_norm = os.path.normpath(root)
    for dirpath, _dirs, files in os.walk(root):
        for f in files:
            if not f.lower().endswith(".pdf"):
                continue
            pages = _pdf_page_count(os.path.join(dirpath, f), cache)
            if pages <= 0:
                continue
            # Rasucim paginile in sus, pe tot lantul de parinti pana la radacina.
            d = os.path.normpath(dirpath)
            while True:
                counts[d] += pages
                if d == root_norm:
                    break
                parent = os.path.dirname(d)
                if not parent or parent == d:
                    break
                d = parent
    return counts, counts.get(root_norm, 0)


def collect_dirs(root):
    """Toate folderele din arbore (radacina inclusiv), cele adanci primele."""
    dirs = [root]
    for dirpath, subdirs, _files in os.walk(root):
        dirs.extend(os.path.join(dirpath, d) for d in subdirs)
    # Adancime descrescatoare: redenumim mai intai frunzele, apoi parintii, ca
    # caile parintilor sa ramana valide pana le procesam.
    dirs.sort(key=lambda p: p.count(os.sep), reverse=True)
    return dirs


def plan_renames(root, counts):
    """Perechi (cale_veche, cale_noua, pagini) pentru folderele de redenumit."""
    plan = []
    for d in collect_dirs(root):
        pages = counts.get(os.path.normpath(d), 0)
        base = os.path.basename(os.path.normpath(d))
        stem = _PAG_SUFFIX.sub("", base)
        new_base = f"{stem}_pag_{pages}"
        if new_base == base:
            continue
        new_path = os.path.join(os.path.dirname(d), new_base)
        if os.path.exists(new_path):
            print(f"  [SARIRE] exista deja: {new_path}")
            continue
        plan.append((d, new_path, pages))
    return plan


def main():
    ap = argparse.ArgumentParser(
        prog="csj-pages",
        description="Adauga numarul de pagini PDF la numele fiecarui folder dintr-o "
                    "structura sortata (ex. recurs_admis_329 -> "
                    "recurs_admis_329_pag_5673).")
    ap.add_argument("folder", help="folderul radacina (de obicei 'sortate')")
    ap.add_argument("--dry-run", action="store_true",
                    help="doar afiseaza numararea si redenumirile, fara a redenumi")
    args = ap.parse_args()

    root = args.folder.strip().strip('"').strip("'")
    if not os.path.isdir(root):
        sys.exit(f"Folderul nu exista: {os.path.abspath(root)}")

    print(f"Folder radacina: {os.path.abspath(root)}")
    print("Numar pagini PDF (recursiv per folder)...\n")

    counts, total = count_pages_by_dir(root)

    # Raport per folder, in ordinea din arbore (radacina primul).
    print("==== Pagini per folder ====")
    for d in sorted(collect_dirs(root), key=lambda p: p.count(os.sep)):
        pages = counts.get(os.path.normpath(d), 0)
        rel = os.path.relpath(d, os.path.dirname(os.path.normpath(root)))
        print(f"  {pages:>8}  {rel}")
    print(f"\n  TOTAL in {os.path.basename(os.path.normpath(root))}: {total} pagini\n")

    plan = plan_renames(root, counts)
    if not plan:
        print("Nu e nimic de redenumit (toate folderele au deja sufixul corect).")
        return

    print("==== Redenumiri ====")
    if args.dry_run:
        for old, new, _ in plan:
            print(f"  {os.path.basename(old)} -> {os.path.basename(new)}")
        print("\n(Previzualizare - niciun folder nu a fost redenumit.)")
        return

    renamed = 0
    for old, new, _ in plan:
        try:
            os.rename(old, new)
            renamed += 1
            print(f"  {os.path.basename(old)} -> {os.path.basename(new)}")
        except OSError as exc:
            print(f"  [ERORE] {old}: {exc}")
    print(f"\nRedenumite: {renamed} foldere.")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nIntrerupt de utilizator.")
        sys.exit(130)
