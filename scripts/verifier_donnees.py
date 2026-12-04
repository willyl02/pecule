"""Vérifie que le dépôt ne contient aucune donnée personnelle.

Pécule est publié dans un dépôt public. Ce script échoue (code 1) si un fichier de données est suivi par git
(relevé, classeur, base), ou si un fichier suivi contient un des mots de `.pecule-interdits.txt` — une liste
gardée sur ta machine, jamais envoyée, avec les noms, adresses et numéros qui ne doivent jamais sortir.

    uv run python scripts/verifier_donnees.py              # les fichiers suivis par git
    git log --all --name-only --format= | uv run python scripts/verifier_donnees.py --liste -
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import unicodedata
from pathlib import Path
from typing import Iterable

EXTENSIONS_INTERDITES = {".xlsm", ".xlsx", ".xls", ".csv", ".db", ".sqlite", ".sqlite3"}
RACINE = Path(__file__).resolve().parents[1]
LISTE_LOCALE = RACINE / ".pecule-interdits.txt"


def _simplifier(texte: str) -> str:
    """Minuscules, sans accents : « Élodie » et « elodie » se valent."""
    decompose = unicodedata.normalize("NFKD", texte.casefold())
    return "".join(c for c in decompose if not unicodedata.combining(c))


def fichiers_interdits(chemins: Iterable[str]) -> list[str]:
    return [c for c in chemins if c.strip() and Path(c.strip()).suffix.lower() in EXTENSIONS_INTERDITES]


def mots_interdits(chemins: Iterable[Path], mots: list[str]) -> list[tuple[str, int, str]]:
    cherches = [(m, _simplifier(m)) for m in mots if m.strip()]
    trouves: list[tuple[str, int, str]] = []
    for chemin in chemins:
        try:
            texte = Path(chemin).read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue  # fichier binaire (image, police) : rien à lire
        for numero, ligne in enumerate(texte.splitlines(), start=1):
            simple = _simplifier(ligne)
            for mot, mot_simple in cherches:
                if mot_simple in simple:
                    trouves.append((str(chemin), numero, mot))
    return trouves


def _lire_mots() -> list[str]:
    if not LISTE_LOCALE.exists():
        return []
    return [ligne.strip() for ligne in LISTE_LOCALE.read_text(encoding="utf-8").splitlines()
            if ligne.strip() and not ligne.lstrip().startswith("#")]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--liste", help="fichier listant les chemins à vérifier (« - » : entrée standard)")
    args = parser.parse_args(argv)

    if args.liste:
        source = sys.stdin if args.liste == "-" else open(args.liste, encoding="utf-8")
        chemins = [ligne.strip() for ligne in source if ligne.strip()]
    else:
        chemins = subprocess.run(["git", "ls-files"], capture_output=True, text=True, check=True,
                                 cwd=RACINE).stdout.splitlines()

    probleme = False
    for fichier in fichiers_interdits(chemins):
        print(f"Fichier de données suivi par git : {fichier}")
        probleme = True

    mots = _lire_mots()
    if mots:
        existants = [RACINE / c for c in chemins if (RACINE / c).is_file()]
        existants = [c for c in existants if c.name != LISTE_LOCALE.name]
        for fichier, ligne, mot in mots_interdits(existants, mots):
            print(f"Mot interdit « {mot} » : {Path(fichier).relative_to(RACINE)}, ligne {ligne}")
            probleme = True
    if not probleme:
        print("Aucune donnée personnelle trouvée.")
    return 1 if probleme else 0


if __name__ == "__main__":
    sys.exit(main())
