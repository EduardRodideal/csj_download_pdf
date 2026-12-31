#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Sorteaza automat PDF-uri cu hotarari de recurs (procedura "Recurs impotriva
hotararii instantei de apel") in foldere, in functie de solutionarea recursului
din partea dispositiva.

Cum functioneaza
----------------
Pentru fiecare PDF din folderul sursa se extrage textul si se cauta, in zona
finala a hotararii (dispozitivul), verbul care guverneaza recursul:

    "Admite recursul ..."                -> recurs ADMIS
    "Admite in parte recursul ..."       -> ADMIS IN PARTE
    "Respinge recursul ..."              -> recurs RESPINS

Semnatura este data de fraza care leaga verbul (a admite / a respinge) direct
de cuvantul "recurs", asa cum apare imediat dupa "COMPLETUL, CU UNANIMITATE DE
VOTURI,". Textul este normalizat (accentele si spatiile albe sunt ignorate),
astfel incat "Ã", "â", "î" etc. nu afecteaza identificarea.

Daca niciun astfel de tipar nu este gasit, fisierul ajunge in "necunoscute"
pentru verificare manuala.

Utilizare
---------
    python sort_recurs.py                        # sursa ./pdfs, copiere
    python sort_recurs.py --src C:\\CSJ\\recurs --move
    python sort_recurs.py --src ./pdfs --dry-run # previzualizare, fara mutare

Reguli de siguranta:
  * implicit fisierele sunt COPIATE (originalele raman neatinger);
  * foloseste --move pentru a le MUTA efectiv;
  * foloseste --dry-run pentru a vedea mai intai clasificarea.
"""

import argparse
import os
import re
import shutil
import sys
import unicodedata

try:
    import pymupdf
except ImportError:
    sys.exit("Dependenta 'pymupdf' lipseste. Instaleaza cu: uv pip install pymupdf")

# Consola Windows foloseste adesea o pagina de cod moștenita (cp437/cp850) care
# nu poate coda diacriticele romanesti; fortam UTF-8 ca afisarea sa nu crapeze.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8")
    except Exception:
        pass

# Subfolderele de destinatie (clasele de solutionare).
CATEGORIES = {
    "admis": "recurs_admis",
    "partial": "admis_in_parte",
    "respins": "recurs_respins",
    "retras": "recursuri_retrase",
    "nepublicata": "decizii_nepublicate",
    "revizuire_admis": "cereri_revizuire/admis",
    "revizuire_respins": "cereri_revizuire/respins",
    "necunoscut": "necunoscute",
}

# Semnatura unei decizii NEPUBLICATA: instanta dispune ca hotararea sa nu fie
# facuta publica (art. 18 alin. (2) CPP - protectia minorilor / date sexuale).
# Atentie: trimiterea la "pagina web a instantei" trebuie conditionata de o
# NEGATIE LA TIMP VIITOR/IMPERATIV ("nu va fi ... pe pagina web"), altfel se
# capteaza si narațiunea la timp trecut despre hotararea instantei de apel
# ("decizia instantei de apel nu a fost plasata pe pagina web a instantei"),
# care NU este o dispoziție de nepublicare a prezentei hotarari.
_NEPUBLICATA_RE = re.compile(
    r"nu (?:va fi|vor fi|urma\w* a fi)[^.;]{0,80}?"
    r"(?:pagina web|publicat|plasat|facut\w* public)"
    r"|art. ?18 alin. ?\(?2\)?"
)

# Textul de lucru are accentele eliminate, literele mici si spatiile reduse la
# unul singur. Marcatorii de mai jos sunt cautati in aceasta forma.

# Antetul sectiunii de opinie separata/concurenta este SCRIS CU LITERE SPATIATE
# in PDF-urile CSJ ("O p i n i e   s e p a r a t a"), spre deosebire de
# simpla mentionare din motive ("opinie separata a fost formulata..."), care
# NU are literele spatiate. Doar antetul taie sectiunea care NU e solutia.
_OPINION_RE = re.compile(
    r"o\s+p\s+i\s+n\s+i\s+e\s+"
    r"(?:s\s+e\s+p\s+a\s+r\s+a\s+t|c\s+o\s+n\s+c\s+u\s+r\s+e\s+n\s+t"
    r"|a\s+l\s+a\s+t\s+u\s+r\s+a\s+t|c\s+o\s+m\s+u\s+n\s+a)"
)

# Marcatori care semnaleaza inceputul dispozitivului (solutia propriu-zisa).
_MARKERS = [
    "d e c i d e", "decide:", "d e c i z i e", "decizie:",
    "pentru aceste motive", "unanim",
    "hotaraste:", "hotarasti:", "in urmatoarea", "completul, cu",
]

# Solutie de RETRAGERE/INCETARE: recurentul isi retrage recursul, iar instanta
# inceteaza procedura. Nu e nici admitere, nici respingere pe fond.
_RETRAS_RE = re.compile(
    r"incetarea procedurii|inceta procedura|s?a incetat procedura"
    r"|retragerea recursului|renuntarea (?:la )?recurs|renuntat la recurs"
)

# Radacini verbale/nominale care indica solutionarea recursului.
_ADMIT_ROOTS = ["admit"]                 # admite, se admit, admiterea, admitem
_CASARE_ROOT = ["caseaza", "casar", "cazar"]  # casare/casarea => recurs primit
_REJECT_ROOTS = [                        # respins / inadmisibil / nefondat
    "resping", "inadmisib", "nefondat",
    "fara obiect", "restitui", "lasa fara", "lipsit",
]

# Semnatura legala a solutiei, citata in dispozitiv: art. 435 Cod procedura
# penala. Instanta isi intemeiaza solutia pe un alineat/punct anume:
#   alin. (1) pct. 1) = respinge recursul, cu mentinerea hotararii -> respins
#   alin. (1) pct. 2) = admite recursul, cazeaza (lit. a-d)          -> admis
# Aceasta semnatura e mai sigura decat radacinile verbale (care pot capta
# „casarea" din cererea recurentului, nu din solutia instantei).
_ART435_START = [
    "pentru aceste motive", "in temeiul", "in conformitate cu", "unanim",
    "completul, cu", "d e c i d e", "d e c i z i e", "hotaraste", "hotarasti",
]
_ART435_RESPINS_RE = re.compile(r"435\s*alin\.\s*\(1\)\s*pct\.\s*1\)")
_ART435_ADMIS_RE = re.compile(r"435\s*alin\.\s*\(1\)\s*pct\.\s*2\)")


def _art435_outcome(norm):
    """Solutia dedusa din trimiterea la art. 435 CPP in zona dispozitivului.

    Returneaza "respins", "admis" sau None (fara o trimitere concludenta).
    """
    start = max((norm.rfind(m) for m in _ART435_START), default=-1)
    # Fereastra operaționala: de la ultimul marker, dar niciodata mai sus de
    # ultimele ~2000 caractere (dispozitivul + semnaturile sunt la final).
    win = norm[max(start, len(norm) - 2000):] if start >= 0 else norm[-2000:]
    respins = bool(_ART435_RESPINS_RE.search(win))
    admis = bool(_ART435_ADMIS_RE.search(win))
    if respins and not admis:
        return "respins"
    if admis and not respins:
        return "admis"
    return None


def strip_accents(text):
    return "".join(
        c for c in unicodedata.normalize("NFD", text)
        if unicodedata.category(c) != "Mn"
    )


def _extract_pdfminer(path):
    """Extragere de rezerva cu pdfminer (esueaza lin if nu e instalat)."""
    try:
        from pdfminer.high_level import extract_text as _pm
    except Exception:
        return ""
    try:
        return _pm(path) or ""
    except Exception:
        return ""


# Semnatura unei CERERI DE REVIZUIRE: instanta soluționeaza o cerere de
# revizuire, nu un recurs. Semnatura legala este art. 462 Cod procedura penala
# ("Hotararea instantei de revizuire"), dar art. 462 poate fi citat si intr-un
# recurs (ex. ca temei pentru casare/remitere), deci NU e suficient singur.
# Cerem SI verbul de dispozitiv care guverneaza direct "cererea de revizuire"
# ("admite/respinge cererea de revizuire"), nu o simpla mentionare.
_REVIZUIRE_ART_RE = re.compile(r"art. ?462|articolul ?462")
_REVIZUIRE_OP_RE = re.compile(
    r"(admite|respinge|admitem|restituie|lasa fara obiect)\w*[^.;]{0,30}?"
    r"(?:cererea|cerere) de revizuire"
)

# Sub acest numar de caractere extrase, PDF-ul e aproape sigur „gol" pentru
# pymupdf (encodare defecta a fontului: intoarce doar numarul de pagina).
_MIN_TEXT = 200


def extract_text(path):
    """Returneaza tot textul PDF-ului ca sir unic (UTF-8).

    Unele PDF-uri CSJ au fonturi cu encodare defecta (Identity-H fara
    ToUnicode) pe care pymupdf le rateaza complet. Cand pymupdf intoarce
    prea putin text, recurgem la pdfminer, care le decodifica corect.
    """
    with pymupdf.open(path) as doc:
        text = "".join(page.get_text() for page in doc)
    if len(text.strip()) < _MIN_TEXT:
        text = _extract_pdfminer(path) or text
    return text


def _first_pos(text, roots):
    """Indexul primei aparitii dintre mai multe radacini (sau None)."""
    positions = [text.find(r) for r in roots]
    positions = [p for p in positions if p >= 0]
    return min(positions) if positions else None


def classify(text):
    """Returneaza (cheie_clasa, fraza_gasita).

    Mai intai elimina sectiunea de opinie separata/concurenta (antetul cu
    litere spatiate), care apare DUPA dispozitiv si poate contine
    "inadmisibilitate"/"nefondat", dar NU reprezinta solutitia instantei.
    Apoi cauta dispozitivul (ultimul marker "D E C I D E" / "PENTRU ACESTE
    MOTIVE" / "CU UNANIMITATE") si decide dupa radacina verbala care apare
    prima in dispozitiv.
    """
    norm = re.sub(r"\s+", " ", strip_accents(text)).lower()

    # Decizie nepublicata: instanta dispune ca hotararea sa nu fie facuta
    # publica (art. 18 alin. (2) CPP). Aceasta clasa are prioritate absoluta,
    # indiferent de solutia de fond a recursului.
    if _NEPUBLICATA_RE.search(norm):
        return "nepublicata", None

    # Cerere de revizuire: se judeca "cererea de revizuire" in temeiul
    # art. 462 CPP, nu un recurs. Conditionam art. 462 de verbul de dispozitiv
    # care guverneaza "cererea de revizuire", ca sa nu captam recursuri care
    # doar citaza art. 462 ca temei secundar. Verbul decide admis vs. respins.
    if _REVIZUIRE_ART_RE.search(norm):
        m_rev = _REVIZUIRE_OP_RE.search(norm)
        if m_rev:
            label = ("revizuire_admis" if m_rev.group(1).startswith("admit")
                     else "revizuire_respins")
            return label, m_rev.group(0)[:40]

    # Taiem de la antetul (spatiat) al unei opinii separate/concurente.
    cut = _OPINION_RE.search(norm)
    if cut:
        norm = norm[:cut.start()]

    marker = max((norm.rfind(m) for m in _MARKERS), default=-1)
    # Dispozitivul; daca nu gasim un marker, luam finalul sectiuni ramase.
    op = norm[marker:] if marker >= 0 else norm[-600:]

    # Sanitate: o hotarare de recurs trebuie sa mentioneze "recurs" in
    # dispozitiv. Altfel (ex. cerere de revizuire, alta procedura) nu putem
    # decide solutionarea recursului -> ramane pentru verificare manuala.
    if "recurs" not in op:
        return "necunoscut", None

    # Solutie de retragere/incetare: are prioritate in fata admiterii/
    # respingerii, pentru ca dispozitivul nu solutioneaza fondul recursului.
    m_retras = _RETRAS_RE.search(op)
    if m_retras:
        return "retras", op[m_retras.start():m_retras.start() + 40].strip()

    # Semnatura legala art. 435 CPP: semnatura principala a solutiei. Ea e mai
    # sigura decat verbele, pentru ca verbele pot aparea in motive/cerere.
    art = _art435_outcome(norm)
    if art == "respins":
        return "respins", "art. 435 alin.(1) pct.1)"
    if art == "admis":
        if (re.search(r"admit\w*\s+in parte", op)
                or re.search(r"in parte\s+(din\s+)?recurs", op)):
            return "partial", "art. 435 alin.(1) pct.2) in parte"
        return "admis", "art. 435 alin.(1) pct.2)"

    candidates = []
    for roots, label in ((_ADMIT_ROOTS, "admis"),
                         (_CASARE_ROOT, "admis"),
                         (_REJECT_ROOTS, "respins")):
        pos = _first_pos(op, roots)
        if pos is not None:
            candidates.append((pos, label))
    if not candidates:
        return "necunoscut", None

    pos, label = min(candidates)
    if label == "admis" and (
        re.search(r"admit\w*\s+in parte", op)
        or re.search(r"in parte\s+(din\s+)?recurs", op)
    ):
        label = "partial"
    return label, op[pos:pos + 40].strip()


def unique_dest(dest_dir, filename):
    """Evita coliziunile de nume in folderul destinatie."""
    target = os.path.join(dest_dir, filename)
    if not os.path.exists(target):
        return target
    stem, ext = os.path.splitext(filename)
    i = 1
    while True:
        target = os.path.join(dest_dir, f"{stem}__{i}{ext}")
        if not os.path.exists(target):
            return target
        i += 1


def list_pdfs(src):
    files = [
        os.path.join(src, f) for f in sorted(os.listdir(src))
        if f.lower().endswith(".pdf") and os.path.isfile(os.path.join(src, f))
    ]
    return files


def _cat_dir(dest_root, sub):
    """Construieste calea unui folder de categorie, suportand subfoldere.

    Unii predictor de categorie pot fi pe mai multe niveluri, separate prin
    "/" (ex. "cereri_revizuire/admis").
    """
    return os.path.join(dest_root, *sub.split("/"))


def remove_empty_dirs(dest_root):
    """Sterge subfolderele de categorie ramase goale dupa sortare.

    Folosim os.rmdir, care esueaza daca folderul nu e gol, deci nu pierdem
    niciodata fisiere din greseala. Curata si parintii ramasi goale (ex.
    "cereri_revizuire" daca nici admis, nici respins nu au continut).
    """
    removed = []
    parents = []
    for sub in CATEGORIES.values():
        path = _cat_dir(dest_root, sub)
        parents.append(os.path.dirname(path))
        try:
            if os.path.isdir(path) and not os.listdir(path):
                os.rmdir(path)
                removed.append(sub)
        except OSError:
            pass
    # Curata parintii intermediari ramasi goale (ex. cereri_revizuire).
    root_norm = os.path.normpath(dest_root)
    for parent in dict.fromkeys(parents):
        if not parent or os.path.normpath(parent) == root_norm:
            continue
        try:
            if os.path.isdir(parent) and not os.listdir(parent):
                os.rmdir(parent)
                removed.append(os.path.relpath(parent, dest_root))
        except OSError:
            pass
    return removed


def rename_dirs_with_counts(dest_root):
    """Adauga numarul de fisiere la numele fiecarui folder-frunza de categorie.

    Exemplu: "recurs_admis" devine "recurs_admis_329", iar
    "cereri_revizuire/admis" devine "cereri_revizuire/admis_3". Intoarce lista
    perechilor (cale_veche, cale_noua) pentru folderele redenumite efectiv.
    """
    renamed = []
    for sub in CATEGORIES.values():
        path = _cat_dir(dest_root, sub)
        if not os.path.isdir(path):
            continue
        n = len([f for f in os.listdir(path) if os.path.isfile(os.path.join(path, f))])
        leaf = os.path.basename(path)
        new_path = os.path.join(os.path.dirname(path), f"{leaf}_{n}")
        if os.path.exists(new_path):
            continue
        try:
            os.rename(path, new_path)
            renamed.append((sub, os.path.relpath(new_path, dest_root)))
        except OSError:
            pass
    return renamed


def main():
    ap = argparse.ArgumentParser(
        prog="csj-sort",
        description="Clasifica PDF-uri cu hotarari de recurs in foldere "
                    "in functie de solutionare (admis / in parte / respins).")
    ap.add_argument("folder", nargs="?", default=None,
                    help="folderul cu PDF-uri de sortat (poate inlocui --src)")
    ap.add_argument("--src", default=None,
                    help="folderul cu PDF-uri de clasificat (default: ./pdfs)")
    ap.add_argument("--dest", default=None,
                    help="folderul de baza pentru subfolderele de clasificare "
                         "(default: <src>/sortate)")
    ap.add_argument("--move", action="store_true",
                    help="MUTA fisierele in loc sa le copieze")
    ap.add_argument("--dry-run", action="store_true",
                    help="doar afiseaza clasificarea, fara a copia/muta")
    args = ap.parse_args()

    # Argumentul pozitional "folder" are prioritate fata de --src.
    chosen = args.folder or args.src or "pdfs"
    src = chosen.strip().strip('"').strip("'")
    if not os.path.isdir(src):
        sys.exit(f"Folderul sursa nu exista: {os.path.abspath(src)}")

    dest_root = args.dest.strip().strip('"').strip("'") if args.dest \
        else os.path.join(src, "sortate")

    pdfs = list_pdfs(src)
    if not pdfs:
        print(f"Niciun PDF gasit in: {os.path.abspath(src)}")
        return

    action = "MUTARE" if args.move else "COPIERE"
    if args.dry_run:
        action = "PREVIZUALIZARE"
    print(f"Folder sursa : {os.path.abspath(src)}")
    print(f"Folder destin.: {os.path.abspath(dest_root)}")
    print(f"Mod          : {action} ({len(pdfs)} PDF-uri gasite)\n")

    if not args.dry_run:
        for sub in CATEGORIES.values():
            os.makedirs(_cat_dir(dest_root, sub), exist_ok=True)

    counts = {k: 0 for k in CATEGORIES}
    for path in pdfs:
        name = os.path.basename(path)
        try:
            text = extract_text(path)
        except Exception as exc:
            print(f"  [ERORE] {name}: nu pot citi PDF-ul ({exc})")
            counts["necunoscut"] += 1
            continue

        label, phrase = classify(text)
        counts[label] += 1
        sub = CATEGORIES[label]
        shown = f'"{phrase}..."' if phrase else "fara dispozitiv de recurs"

        if args.dry_run:
            print(f"  [{sub:<14}] {name}  <- {shown}")
            continue

        target = unique_dest(_cat_dir(dest_root, sub), name)
        if args.move:
            shutil.move(path, target)
        else:
            shutil.copy2(path, target)
        print(f"  [{sub:<14}] {name}  <- {shown}")

    removed = [] if args.dry_run else remove_empty_dirs(dest_root)
    renamed = [] if args.dry_run else rename_dirs_with_counts(dest_root)

    print("\n==== Rezumat ====")
    print(f"  Recurs admis       : {counts['admis']}")
    print(f"  Admis in parte     : {counts['partial']}")
    print(f"  Recurs respins     : {counts['respins']}")
    print(f"  Recurs retras      : {counts['retras']}")
    print(f"  Decizii nepublicate: {counts['nepublicata']}")
    rev_total = counts["revizuire_admis"] + counts["revizuire_respins"]
    print(f"  Cereri de revizuire: {rev_total} "
          f"(admis: {counts['revizuire_admis']}, respins: {counts['revizuire_respins']})")
    print(f"  Necunoscute        : {counts['necunoscut']}  (de verificat manual)")
    if not args.dry_run:
        print(f"\nFisierele sunt in: {os.path.abspath(dest_root)}")
        if renamed:
            print("Foldere redenumite cu numarul de fisiere:")
            for old, new in renamed:
                print(f"  {old} -> {new}")
        if removed:
            print("Foldere goale sterse: " + ", ".join(removed))
    else:
        print("\n(Previzualizare - niciun fisier nu a fost copiat sau mutat.)")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nIntrerupt de utilizator.")
        sys.exit(130)
