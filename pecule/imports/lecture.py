"""Lecture bas niveau d'un relevé CSV : encodage, séparateur, champs entre guillemets, dates.

Reprend la lecture du classeur (docs/reference/formats.md § 2) : le séparateur est deviné sur la première ligne,
un guillemet ouvre ou ferme une zone où le séparateur ne coupe pas.
"""
from __future__ import annotations

import re
from datetime import date as Date

_DATE = re.compile(r"^(\d{1,4})[/.-](\d{1,2})[/.-](\d{1,4})$")


def texte(contenu: bytes) -> str:
    """UTF-8 avec ou sans BOM, UTF-16 (le « texte Unicode » d'Excel), sinon Windows-1252 (un CSV réenregistré par Excel)."""
    if contenu[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return contenu.decode("utf-16", errors="replace")
    if contenu.startswith(b"\xef\xbb\xbf"):
        return contenu[3:].decode("utf-8", errors="replace")
    try:
        return contenu.decode("utf-8")
    except UnicodeDecodeError:
        return contenu.decode("cp1252", errors="replace")


def _hors_guillemets(ligne: str) -> str:
    dehors, dedans = [], False
    for c in ligne:
        if c == '"':
            dedans = not dedans
        elif not dedans:
            dehors.append(c)
    return "".join(dehors)


def separateur(ligne: str) -> str:
    """« ; » s'il est au moins aussi fréquent que « , » et la tabulation, puis la tabulation, puis « , » ;
    « ; » par défaut."""
    libre = _hors_guillemets(ligne)
    pv, tab, virgule = libre.count(";"), libre.count("\t"), libre.count(",")
    if pv and pv >= virgule and pv >= tab:
        return ";"
    if tab and tab >= virgule:
        return "\t"
    if virgule:
        return ","
    return ";"


def decouper(ligne: str, sep: str) -> list[str]:
    """Coupe sur `sep` hors guillemets ; les guillemets sont retirés (« "" » dans une zone donne « " »)."""
    champs, courant, dedans, i = [], [], False, 0
    while i < len(ligne):
        c = ligne[i]
        if c == '"':
            if dedans and ligne[i + 1:i + 2] == '"':
                courant.append('"')
                i += 1
            else:
                dedans = not dedans
        elif c == sep and not dedans:
            champs.append("".join(courant))
            courant = []
        else:
            courant.append(c)
        i += 1
    champs.append("".join(courant))
    return champs


def date(s: str) -> Date | None:
    """JJ/MM/AAAA, JJ/MM/AA ou AAAA-MM-JJ (séparateurs / - .), heure éventuelle ignorée ; None si ce n'est pas
    une date qui existe."""
    t = (s or "").strip().split(" ")[0].split("T")[0]
    if not 6 <= len(t) <= 10:
        return None
    m = _DATE.match(t)
    if not m:
        return None
    a, b, c = m.groups()
    if len(a) == 4:
        annee, mois, jour = int(a), int(b), int(c)
    elif len(a) <= 2 and len(c) in (2, 4):
        jour, mois, annee = int(a), int(b), int(c)
        if len(c) == 2:
            annee += 2000
    else:
        return None
    try:
        return Date(annee, mois, jour)
    except ValueError:
        return None
