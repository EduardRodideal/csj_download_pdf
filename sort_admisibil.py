#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Sorteaza automat PDF-uri cu hotarari de recurs (procedura "Recurs impotriva
hotararii instantei de apel") in foldere, in functie de ADMISIBILITATEA
recursului (faza de filtrare prevazuta la art. 432 Cod procedura penala).

Cum functioneaza
----------------
Pentru fiecare PDF din folderul sursa se extrage textul si se cauta, in zona
finala a hotararii (dispozitivul), SEMNATURA TEXTUALA a solutiei, care trebuie
CONFIRMATA de ARTICOLUL DE LEGE corespunzator (verificare incrucisata):

    INADMISIBIL  = fraza "inadmisibilitatea recursului/recursurilor ..."
                   (sau "declarat inadmisibil")  SI  articol de filtrare:
                   art. 432 CPP (recurs ordinar) sau art. 455/456 CPP (in anulare)
    ADMISIBIL    = verbul de fond "admite/respinge/caseaza recursul"
                   SI  articol de solutionare: art. 435 CPP (impotriva
                   hotararii) sau art. 449 CPP (impotriva incheierii)

Semnatura cea sigura a INADMISIBILITATII este fraza de dispozitiv
"inadmisibilitatea recursului" (apare imediat dupa "d e c i d e"), iar a
solutionarii PE FOND este trimiterea la art. 435 CPP. Ambele semnale textuale
sunt conditionate de articolul de lege aferent: un semn textual fara articolul
de confirmare NU este clasificat automat, ci trimis la "necunoscute".
Textul este normalizat (accentele si spatiile albe sunt ignorate), astfel incat
"Ã", "â", "î" etc. nu afecteaza identificarea.

Daca nici o combinatie concludenta (semnal + articol) nu este gasita, fisierul
ajunge in "necunoscute" pentru verificare manuala.

Utilizare
---------
    python sort_admisibil.py                        # sursa ./pdfs, copiere
    python sort_admisibil.py --src C:\\CSJ\\recurs --move
    python sort_admisibil.py --src ./pdfs --dry-run # previzualizare, fara mutare

Reguli de siguranta:
  * implicit fisierele sunt COPIATE (originalele raman neatingeri);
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

# Consola Windows foloseste adesea o pagina de cod mostenita (cp437/cp850) care
# nu poate coda diacriticele romanesti; fortam UTF-8 ca afisarea sa nu crapeze.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8")
    except Exception:
        pass

# Subfolderele de destinatie (clasele de admisibilitate).
CATEGORIES = {
    "inadmisibil": "recurs_inadmisibil",
    "admisibil": "recurs_admisibil",
    "retras": "recurs_retras",
    "necunoscut": "necunoscute",
}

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

# Semnatura LEGALA a fazei de FILTRARE (admisibilitate). Instanta care declara
# recursul inadmisibil isi intemeiaza dispozitivul pe:
#   * art. 432 CPP - admisibilitatea RECURSULUI ORDINAR;
#   * art. 455 / 456 CPP - admisibilitatea RECURSULUI IN ANULARE (procedura
#     diferita, intalnita la dosarele 1re-*).
# Prezenta unuia dintre aceste articole CONFIRMA declararea de inadmisibilitate.
def _art_re(nums):
    r"""Regex pentru un numar de articol CPP in ORICE forma de citare:

      * cu prefix: "art. 432" / "articolul 432";
      * FARA prefix, intr-un sir de temeiuri: "in conformitate cu art. 431
        alin. (1), 432 alin. (2) pct. 4)" - aici "432" apare legat de
        "alin"/"pct"/"lit"/"(" (context juridic), nu ca simpla cifra de
        pagina/dosar.
    Lookaround-ul (?<!\d)/(?!\d) impiedica capturarea intr-un numar mai lung.
    """
    alt = "|".join(nums)
    return re.compile(
        rf"art(?:icolul)?\.?\s*(?<!\d)(?:{alt})(?!\d)"
        rf"|(?<!\d)(?:{alt})(?!\d)\s*(?:alin|pct|lit|\()"
    )


_ART_ADMISIB_RE = _art_re(["432", "455", "456"])

# Fraza de dispozitiv care declara recursul inadmisibil. Este semnatura cea mai
# sigura: apare imediat dupa "d e c i d e" ("Inadmisibilitatea recursului
# ordinar declarat de ... ca fiind vadit neintemeiat"). Cautam radacina
# "recursu" (fara desinenta), ca sa prindam atat singularul "recursului"
# (contine "recursul"), cat si pluralul "recursurilor" (contine "recursur",
# NU "recursul"); pluralul e frecvent cand multi recurenti sunt respinsi
# printr-o singura fraza de dispozitiv.
_INADMISIBIL_RE = re.compile(
    r"inadmisibilitatea recursu"
    r"|recursu\w* (?:este |sunt |ramane )?inadmisib"
    r"|declara\w*[ ,]+(?:mai sus)?[ ,]*inadmisib"
    r"|inadmisib\w* recursu"
)

# Solutie de RETRAGERE/INCETARE a procedurii de admisibilitate: recurentul isi
# retrage recursul, iar instanta inceteaza examinarea. Nu e nici admitere,
# nici inadmisibilitate. Frazele de mai jos sunt operative (titlul "incheiere
# cu privire la cererea de retragere a recursului" / dispozitivul "incetarea
# procedurii") si NU apar intr-o decizie obisnuita de inadmisibilitate.
_RETRAS_RE = re.compile(
    r"incetarea procedurii|a incetat procedura|inceta procedura"
    r"|retragere a recursului|retragerea recursului|cererile de retragere"
    r"|renuntarea (?:la )?recurs"
)

# Semnatura solutiei PE FOND (recursul a fost ADMIS spre examinare si judecat
# in meritii): un ARTICOL DE SOLUTIONARE + verbul de dispozitiv care guverneaza
# direct "recurs". Ambele sunt cerute, ca verificare incrucisata: doar prezenta
# articolului dovedeste ca faza de filtrare a fost depasita si instanta a
# solutionat recursul in fond. Articolul de solutionare depinde de procedura:
#   * art. 435 CPP - decizia instantei de recurs (RECURS IMPOTRIVA HOTARARII);
#   * art. 449 CPP - decizia instantei de recurs (RECURS IMPOTRIVA INCHEIERII,
#     dosare cu prefix "1r-"); p.ex. "respinge ca nefondat recursul ... in
#     temeiul art. 449 alin. (1) pct. 1) lit. a)".
_ART_FOND_RE = _art_re(["435", "449"])
_FOND_RE = re.compile(
    r"(admite|respinge|admitem|resing|caseaza)\w*[^.;]{0,30}?recurs"
    r"|recursu\w* (?:se )?(admite|respinge|caseaza)"
)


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


def classify(text):
    """Returneaza (cheie_clasa, fraza_gasita).

    Mai intai elimina sectiunea de opinie separata/concurenta (antetul cu
    litere spatiate), care apare DUPA dispozitiv si poate contine
    "inadmisibil", dar NU reprezinta solutia instantei. Apoi cauta
    dispozitivul (ultimul marker "D E C I D E" / "PENTRU ACESTE MOTIVE").

    Verificare incrucisata semnal textual + ARTICOL DE LEGE (ceruta explicit):
      * INADMISIBIL = fraza "inadmisibilitatea recursului" in dispozitiv
                      SI invocarea unui articol de filtrare (432/455/456 CPP);
      * ADMISIBIL   = verbul de fond ("admite/respinge/caseaza recursul")
                      SI invocarea art. 435 CPP ("Decizia instantei de recurs");
      * altfel      = NECUNOSCUT (de verificat manual).
    Articolul se cauta in tot textul, caci temeiul legal ("in temeiul art. 432
    ... d e c i d e") precede cuvantul "decide" si ar ramane in afara ferestrei.
    """
    norm = re.sub(r"\s+", " ", strip_accents(text)).lower()

    # Taiem de la antetul (spatiat) al unei opinii separate/concurente.
    cut = _OPINION_RE.search(norm)
    if cut:
        norm = norm[:cut.start()]

    marker = max((norm.rfind(m) for m in _MARKERS), default=-1)
    # Dispozitivul; daca nu gasim un marker, luam finalul sectiuni ramase.
    op = norm[marker:] if marker >= 0 else norm[-1500:]

    # Articolul de temei se cauta in tot textul (nu doar in dispozitiv),
    # pentru ca fraza "in temeiul art. ..." precede imediat "d e c i d e".
    art_admisib = bool(_ART_ADMISIB_RE.search(norm))
    art_fond = bool(_ART_FOND_RE.search(norm))

    # INADMISIBIL: fraza de dispozitiv + confirmare prin articol de filtrare.
    # Fraza singura, fara articol, NU e suficienta (ar putea fi o simpla
    # discutie despre admisibilitate in motive) -> ramane pentru revizuire.
    m_inad = _INADMISIBIL_RE.search(op) or _INADMISIBIL_RE.search(norm[-1200:])
    if m_inad and art_admisib:
        return "inadmisibil", f"{m_inad.group(0)[:28]} + art. 432/455/456"

    # ADMISIBIL: solutie pe fond + confirmare prin articol de solutionare
    # (art. 435 pentru recursul impotriva hotararii, art. 449 pentru cel
    # impotriva incheierii).
    m_fond = _FOND_RE.search(op)
    if m_fond and art_fond:
        return "admisibil", f"{m_fond.group(0)[:28]} + art. 435/449"

    # RETRAGERE/INCETARE: recurentul isi retrage recursul, instanta inceteaza
    # examinarea. Verificat DUPA solutiile confirmate (un retrase nu trebuie sa
    # mascheze o solutie reala), dar INAINTE de fallback-ul "fara articol".
    m_retras = _RETRAS_RE.search(op) or _RETRAS_RE.search(norm[:600])
    if m_retras:
        return "retras", m_retras.group(0)[:30]

    # Semnal textual present dar fara articolul de lege aferent: NU clasificam
    # automat; trimitem la verificare manuala (aceasta e verificarea ceruta).
    if m_inad:
        return "necunoscut", "fraza 'inadmisibil' fara art. 432/455/456"
    if m_fond:
        return "necunoscut", "dispozitiv de fond fara art. 435/449"

    return "necunoscut", None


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


def list_pdfs(src, recursive=False, exclude=None):
    """Aduna fisierele .pdf din <src>.

    recursive=False: doar nivelul radacina (comportamentul initial).
    recursive=True : urca in tot arborele (util cand PDF-urile sunt deja
                     imprastiate in subfoldere, p.ex. la o re-sortare).
    exclude        : o subcopac (de regula folderul de destinatie) care NU
                     trebuie strabatut, ca scriptul sa nu-si reciteasca
                     niciodata propriul output.
    """
    if not recursive:
        return [
            os.path.join(src, f) for f in sorted(os.listdir(src))
            if f.lower().endswith(".pdf") and os.path.isfile(os.path.join(src, f))
        ]
    excl = os.path.normcase(os.path.abspath(exclude)) if exclude else None
    out = []
    for root, dirs, files in os.walk(src):
        if excl:
            # taie din coborare orice subfolder egal cu destinatia
            dirs[:] = [d for d in dirs
                       if os.path.normcase(os.path.abspath(os.path.join(root, d))) != excl]
        for f in files:
            if f.lower().endswith(".pdf"):
                out.append(os.path.join(root, f))
    return sorted(out)


def _cat_dir(dest_root, sub):
    """Construieste calea unui folder de categorie, suportand subfoldere."""
    return os.path.join(dest_root, *sub.split("/"))


def remove_empty_dirs(dest_root):
    """Sterge subfolderele de categorie ramase goale dupa sortare.

    Folosim os.rmdir, care esueaza daca folderul nu e gol, deci nu pierdem
    niciodata fisiere din greseala.
    """
    removed = []
    for sub in CATEGORIES.values():
        path = _cat_dir(dest_root, sub)
        try:
            if os.path.isdir(path) and not os.listdir(path):
                os.rmdir(path)
                removed.append(sub)
        except OSError:
            pass
    return removed


def rename_dirs_with_counts(dest_root):
    """Adauga numarul de fisiere la numele fiecarui folder de categorie.

    Exemplu: "recurs_inadmisibil" devine "recurs_inadmisibil_329". Intoarce
    lista perechilor (cale_veche, cale_noua) pentru folderele redenumite efectiv.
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
        prog="csj-sort-admisibil",
        description="Clasifica PDF-uri cu hotarari de recurs in foldere "
                    "in functie de admisibilitate (inadmisibil / admisibil).")
    ap.add_argument("folder", nargs="?", default=None,
                    help="folderul cu PDF-uri de sortat (poate inlocui --src)")
    ap.add_argument("--src", default=None,
                    help="folderul cu PDF-uri de clasificat (default: ./pdfs)")
    ap.add_argument("--dest", default=None,
                    help="folderul de baza pentru subfolderele de clasificare "
                         "(default: <src>/sortate_admisibilitate)")
    ap.add_argument("--move", action="store_true",
                    help="MUTA fisierele in loc sa le copieze")
    ap.add_argument("--recursive", action="store_true",
                    help="strabate si subfolderele lui --src (p.ex. pentru a "
                         "re-sorta un folder deja sortat); nu coboara niciodata "
                         "in folderul de destinatie")
    ap.add_argument("--dry-run", action="store_true",
                    help="doar afiseaza clasificarea, fara a copia/muta")
    args = ap.parse_args()

    # Argumentul pozitional "folder" are prioritate fata de --src.
    chosen = args.folder or args.src or "pdfs"
    src = chosen.strip().strip('"').strip("'")
    if not os.path.isdir(src):
        sys.exit(f"Folderul sursa nu exista: {os.path.abspath(src)}")

    dest_root = args.dest.strip().strip('"').strip("'") if args.dest \
        else os.path.join(src, "sortate_admisibilitate")

    pdfs = list_pdfs(src, recursive=args.recursive, exclude=dest_root)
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
        shown = f'"{phrase}..."' if phrase else "fara dispozitiv de admisibilitate"

        if args.dry_run:
            print(f"  [{sub:<18}] {name}  <- {shown}")
            continue

        target = unique_dest(_cat_dir(dest_root, sub), name)
        if args.move:
            shutil.move(path, target)
        else:
            shutil.copy2(path, target)
        print(f"  [{sub:<18}] {name}  <- {shown}")

    removed = [] if args.dry_run else remove_empty_dirs(dest_root)
    renamed = [] if args.dry_run else rename_dirs_with_counts(dest_root)

    print("\n==== Rezumat (fiecare clasa e confirmata de articolul de lege) ====")
    print(f"  Recurs inadmisibil : {counts['inadmisibil']}  (art. 432/455/456 CPP)")
    print(f"  Recurs admisibil   : {counts['admisibil']}  (pe fond, art. 435/449 CPP)")
    print(f"  Recurs retras      : {counts['retras']}  (incetarea procedurii)")
    print(f"  Necunoscute        : {counts['necunoscut']}  (fara articol confirmativ - de verificat)")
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
