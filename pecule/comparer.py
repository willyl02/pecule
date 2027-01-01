"""Comparer deux périodes : un mois, une année ou des dates au choix, face à la période d'avant, à la même un an plus
tôt, à la moyenne des mois d'avant ou à d'autres dates. Par catégorie et sous-catégorie, et par commerce.

Vision budget. Les versements d'épargne ne sont pas des dépenses : ils sont comptés à part. Une période pas encore toute
relevée ne se compare pas à une période entière : l'autre s'arrête au même jour, sauf demande contraire.
"""
from __future__ import annotations

import calendar
import sqlite3
from collections import Counter
from datetime import date, timedelta

from . import a_classer
from .argent import diviser
from .bilan import MOIS, mois_par_defaut
from .classement import _normaliser
from .echeancier import plus_mois
from .journal import derniere_date
from .recurrences import GENERIQUES

MOYENNES = {"moyenne-3": 3, "moyenne-6": 6, "moyenne-12": 12}
AVEC = ("avant", "an-dernier", *MOYENNES, "dates")
COMMERCES = 40               # au plus, ceux qui ont le plus bougé

Periode = tuple[date, date]  # bornes comprises


def _dernier_jour(d: date) -> bool:
    return d.day == calendar.monthrange(d.year, d.month)[1]


def _mois_entiers(debut: date, fin: date) -> int:
    """Combien de mois du calendrier la période couvre exactement ; 0 si elle est coupée."""
    return (fin.year - debut.year) * 12 + fin.month - debut.month + 1 if debut.day == 1 and _dernier_jour(fin) else 0


def _decaler(debut: date, fin: date, mois: int) -> Periode:
    f = plus_mois(fin, mois)
    return plus_mois(debut, mois), (f.replace(day=calendar.monthrange(f.year, f.month)[1]) if _dernier_jour(fin) else f)


def nom(debut: date, fin: date) -> str:
    """« novembre 2026 », « 2026 », « du 3 au 17 novembre 2026 »."""
    n = _mois_entiers(debut, fin)
    if n == 1:
        return f"{MOIS[debut.month - 1]} {debut.year}"
    if n == 12 and debut.month == 1:
        return str(debut.year)
    def jour(d: date, mois: bool, annee: bool) -> str:
        return (f"{d.day}{'er' if d.day == 1 else ''}" + (f" {MOIS[d.month - 1]}" if mois else "")
                + (f" {d.year}" if annee else ""))
    if debut == fin:
        return f"le {jour(fin, True, True)}"
    autre_annee = debut.year != fin.year
    return f"du {jour(debut, autre_annee or debut.month != fin.month, autre_annee)} au {jour(fin, True, True)}"


def _references(conn: sqlite3.Connection, debut: date, fin: date, avec: str, autre: Periode | None) -> list[Periode]:
    entiers = _mois_entiers(debut, fin)
    if avec == "dates":
        if autre is None:
            raise ValueError("Donne les deux dates de l'autre période.")
        return [autre]
    if avec == "an-dernier":
        return [_decaler(debut, fin, -12)]
    if avec == "avant":
        duree = fin - debut
        return [_decaler(debut, fin, -entiers) if entiers else (debut - duree - timedelta(days=1), debut - timedelta(days=1))]
    if avec not in MOYENNES:
        raise ValueError("Comparaison inconnue.")
    if entiers != 1:
        raise ValueError("La moyenne se compare à un mois.")
    premier = (conn.execute("SELECT min(date) FROM operations").fetchone()[0] or "9999-12")[:7]
    mois = [_decaler(debut, fin, -k) for k in range(1, MOYENNES[avec] + 1)]
    return [m for m in mois if f"{m[0]:%Y-%m}" >= premier]    # un mois d'avant le journal ne compte pas pour zéro


def _au_meme_jour(debut: date, arret: date, autre: Periode) -> Periode:
    if debut.day == autre[0].day:
        mois = (autre[0].year - debut.year) * 12 + autre[0].month - debut.month
        return autre[0], min(autre[1], plus_mois(arret, mois))
    return autre[0], min(autre[1], autre[0] + (arret - debut))


def _lire(conn: sqlite3.Connection, periodes: list[Periode], genre: str) -> dict[tuple[str, str, str], list[int]]:
    """(catégorie, sous-catégorie, libellé) → [total, nombre], sur toutes les périodes ensemble."""
    sortie: dict[tuple[str, str, str], list[int]] = {}
    for debut, fin in periodes:
        for c, s, l, total, n in conn.execute(
                "SELECT coalesce(categorie, ''), coalesce(sous_categorie, ''), libelle, sum(montant), count(*)"
                " FROM operations WHERE budget = 1 AND type = ? AND date >= ? AND date < ? GROUP BY 1, 2, 3",
                (genre, debut.isoformat(), (fin + timedelta(days=1)).isoformat())):
            x = sortie.setdefault((c, s, l), [0, 0])
            x[0] += total
            x[1] += n
    return sortie


def _commerce(libelle: str) -> str:
    """Le nom à montrer : le libellé sans références, dates ni « CB », « PRLV »… aux deux bouts."""
    mots = [m for m in (libelle or "").split() if not any(c.isdigit() for c in m)]
    while mots and _normaliser(mots[0]) in GENERIQUES | {""}:
        mots.pop(0)
    while mots and _normaliser(mots[-1]) in GENERIQUES | {""}:
        mots.pop()
    return " ".join(mots) or " ".join((libelle or "").split())


def _ligne(ici: int, autre: int, **cles) -> dict:
    return {**cles, "ici": ici, "autre": autre, "ecart": ici - autre, "part": (ici - autre) / autre if autre else None}


def _regrouper(ici: dict, autre: dict, cle, n: int) -> dict:
    """`cle(catégorie, sous-catégorie, libellé)` → (total ici, total de l'autre)."""
    sommes: dict = {}
    for source, rang in ((ici, 0), (autre, 1)):
        for k, (total, _) in source.items():
            sommes.setdefault(cle(*k), [0, 0])[rang] += total
    return {k: (a, diviser(b, n)) for k, (a, b) in sommes.items()}


def _commerces(ici: dict, autre: dict, n: int) -> list[dict]:
    def cle(_, __, libelle):
        return a_classer.cle(libelle) or (libelle.upper(),)
    libelles: dict[tuple, Counter] = {}
    nombres: dict[tuple, int] = {}
    categories: dict[tuple, Counter] = {}
    for source in (ici, autre):
        for (c, _, l), (total, nb) in source.items():
            libelles.setdefault(cle(c, _, l), Counter())[l] += nb
            categories.setdefault(cle(c, _, l), Counter())[c] += total
    for (c, s, l), (_, nb) in ici.items():
        nombres[cle(c, s, l)] = nombres.get(cle(c, s, l), 0) + nb
    lignes = []
    for k, (a, b) in _regrouper(ici, autre, cle, n).items():
        courant = libelles[k].most_common(1)[0][0]
        lignes.append(_ligne(a, b, nom=_commerce(courant), texte=a_classer.mot_cle(courant), nombre=nombres.get(k, 0),
                             categorie=categories[k].most_common(1)[0][0]))
    return sorted(lignes, key=lambda l: (-abs(l["ecart"]), -l["ici"], l["nom"]))


def calculer(conn: sqlite3.Connection, aujourdhui: date, *, du: str | None = None, au: str | None = None,
             avec: str = "avant", avec_du: str | None = None, avec_au: str | None = None, genre: str = "Dépense",
             entier: bool = False) -> dict:
    """Sans dates : le dernier mois complet du journal. `entier` : comparer à la période entière même si celle-ci n'est
    pas finie."""
    if genre not in ("Dépense", "Revenu"):
        raise ValueError("On compare les dépenses ou les revenus.")
    if du or au:
        debut, fin = _bornes(du, au)
    else:
        mois = mois_par_defaut(conn) or f"{aujourdhui:%Y-%m}"
        debut = date.fromisoformat(f"{mois}-01")
        fin = debut.replace(day=calendar.monthrange(debut.year, debut.month)[1])
    autres = _references(conn, debut, fin, avec, _bornes(avec_du, avec_au) if avec == "dates" else None)
    derniere = derniere_date(conn)
    releve = date.fromisoformat(derniere[:10]) if derniere else None
    en_cours = releve is not None and debut <= releve < fin
    arret = releve if en_cours and not entier else None
    nom_autre = (f"moyenne de {len(autres)} mois" if avec in MOYENNES and len(autres) > 1
                 else nom(*autres[0]) if autres else "aucun mois d'avant")
    if arret:
        autres = [_au_meme_jour(debut, arret, a) for a in autres]
    n = max(len(autres), 1)
    ici, autre = _lire(conn, [(debut, arret or fin)], genre), _lire(conn, autres, genre)
    epargne = {r[0] for r in conn.execute("SELECT nom FROM categories WHERE nature = 'Épargne'")}
    cote = _regrouper(ici, autre, lambda c, s, l: c in epargne, n).get(True, (0, 0))
    ici, autre = ({k: v for k, v in x.items() if k[0] not in epargne} for x in (ici, autre))
    sous: dict[str, list[dict]] = {}
    for (c, s), (a, b) in _regrouper(ici, autre, lambda c, s, l: (c, s), n).items():
        sous.setdefault(c, []).append(_ligne(a, b, sous_categorie=s))
    categories = [_ligne(a, b, categorie=c, sous=sorted(sous[c], key=lambda x: (-max(x["ici"], x["autre"]), x["sous_categorie"])))
                  for c, (a, b) in _regrouper(ici, autre, lambda c, s, l: c, n).items()]
    commerces = _commerces(ici, autre, n)
    total = _regrouper(ici, autre, lambda c, s, l: 0, n).get(0, (0, 0))
    return {"du": debut.isoformat(), "au": fin.isoformat(), "nom": nom(debut, fin), "avec": avec, "type": genre,
            "autre": {"nom": nom_autre, "du": autres[0][0].isoformat() if len(autres) == 1 else None,
                      "au": autres[0][1].isoformat() if len(autres) == 1 else None, "periodes": len(autres)},
            "en_cours": en_cours, "arret": arret.isoformat() if arret else None, "entier": entier,
            "total": {**_ligne(*total), "nombre": sum(v[1] for v in ici.values())},
            "epargne": _ligne(*cote) if cote != (0, 0) else None,
            "categories": sorted(categories, key=lambda l: (-max(l["ici"], l["autre"]), l["categorie"])),
            "commerces": commerces[:COMMERCES], "autres_commerces": max(len(commerces) - COMMERCES, 0)}


def _bornes(du: str | None, au: str | None) -> Periode:
    try:
        debut, fin = date.fromisoformat(du or ""), date.fromisoformat(au or "")
    except ValueError:
        raise ValueError("Donne les deux dates de la période.") from None
    if fin < debut:
        raise ValueError("La fin vient avant le début.")
    return debut, fin


# ------------------------------------------------------------------------------ les dépenses, jour après jour

def cumul(conn: sqlite3.Connection, aujourdhui: date, *, mois: str | None = None, courantes: bool = False) -> dict:
    """Les dépenses du mois additionnées jour après jour (le dernier du journal par défaut), face au mois d'avant et à la
    moyenne des trois mois d'avant. `courantes` : sans les charges, seulement les catégories à budget variable.
    `fin_estimee` : si la suite du mois ressemble à ces trois mois."""
    derniere = derniere_date(conn)
    releve = date.fromisoformat(derniere[:10]) if derniere else None
    if mois is None:
        mois = f"{releve or aujourdhui:%Y-%m}"
    try:
        debut = date.fromisoformat(f"{mois}-01")
    except ValueError:
        raise ValueError("Mois invalide : AAAA-MM.") from None
    jours = calendar.monthrange(debut.year, debut.month)[1]
    retenues = {r["nom"]: r["nature"] != "Épargne" and bool(r["budget_variable"] or not courantes)
                for r in conn.execute("SELECT nom, nature, budget_variable FROM categories")}
    par_mois: dict[str, dict[int, int]] = {}
    for m, j, c, total in conn.execute(
            "SELECT substr(date, 1, 7), CAST(substr(date, 9, 2) AS INTEGER), categorie, sum(montant) FROM operations"
            " WHERE budget = 1 AND type = 'Dépense' AND date >= ? AND date < ? GROUP BY 1, 2, 3",
            (plus_mois(debut, -3).isoformat(), plus_mois(debut, 1).isoformat())):
        jour = par_mois.setdefault(m, {})
        if retenues.get(c, not courantes):
            jour[j] = jour.get(j, 0) + total

    def courbe(m: str) -> list[int]:
        """Le total à la fin de chaque jour ; un mois plus court garde son dernier total."""
        x, somme = [], 0
        for j in range(1, 32):
            somme += par_mois[m].get(j, 0)
            x.append(somme)
        return x[:jours - 1] + [x[-1]]                  # le dernier jour : le total du mois, même plus long

    avant = [f"{plus_mois(debut, -k):%Y-%m}" for k in (1, 2, 3)]
    connus = [m for m in avant if m in par_mois]
    courbes = [courbe(m) for m in connus]
    moyenne = [diviser(sum(v), len(courbes)) for v in zip(*courbes)] if len(courbes) > 1 else None
    vus = 0 if releve is None or releve < debut else min((releve - debut).days + 1, jours)
    ici = courbe(mois)[:vus] if mois in par_mois else [0] * vus
    reference = moyenne or (courbes[0] if courbes else None)
    return {"mois": mois, "nom": nom(debut, debut.replace(day=jours)), "jours": jours, "vus": vus,
            "ici": ici + [None] * (jours - vus), "avant": courbe(avant[0]) if avant[0] in par_mois else None,
            "nom_avant": nom(*_decaler(debut, debut.replace(day=jours), -1)),
            "moyenne": moyenne, "mois_moyenne": len(courbes),
            "fin_estimee": ici[-1] + reference[-1] - reference[vus - 1] if reference and 0 < vus < jours else None,
            "courantes": courantes, "regle": any(r[0] for r in conn.execute("SELECT budget_variable FROM categories"))}
