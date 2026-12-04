"""Analyse croisée (docs/reference/analyse.md § 1) : catégories × mois, classement des sous-catégories, détail
mensuel d'une catégorie. Vision budget, année choisie.

Écarts voulus avec le classeur, que la comparaison retrouve par ses options :
- les sous-catégories sont additionnées sur le couple (catégorie, sous-catégorie) ; `par_nom=True` les additionne
  sur le seul nom, comme le classeur ;
- `categories` donne la liste des lignes (celle du classeur) ; le reste de l'année va dans `hors_liste`, hors des
  totaux, comme dans le classeur.
"""
from __future__ import annotations

import sqlite3

from .argent import diviser

TYPES = ("Dépense", "Revenu", "Tous")
SANS = "Sans sous-catégorie"


def _genres(type: str) -> tuple[str, ...]:
    if type not in TYPES:
        raise ValueError(f"Type d'analyse : Dépense, Revenu ou Tous, pas « {type} ».")
    return ("Dépense", "Revenu") if type == "Tous" else (type,)


def _mouvements(conn: sqlite3.Connection, annee: int, type: str) -> list[tuple[str, str, int, int]]:
    """(catégorie, sous-catégorie, mois, total) de l'année, vision budget."""
    genres = _genres(type)
    return [(c or "", s or "", m, t) for c, s, m, t in conn.execute(
        "SELECT categorie, sous_categorie, CAST(substr(date, 6, 2) AS INTEGER), sum(montant) FROM operations"
        f" WHERE budget = 1 AND date >= ? AND date < ? AND type IN ({', '.join('?' * len(genres))})"
        " GROUP BY 1, 2, 3", (f"{annee}-01-01", f"{annee + 1}-01-01", *genres))]


def referentiel(conn: sqlite3.Connection) -> list[str]:
    return [r[0] for r in conn.execute("SELECT nom FROM categories ORDER BY ordre, id")]


def _part(montant: int, total: int) -> float | None:
    return montant / total if total else None


def _ligne(mois: list[int], total_general: int, **cles) -> dict:
    total = sum(mois)
    return {**cles, "mois": mois, "total": total, "moyenne": diviser(total, 12), "part": _part(total, total_general)}


def croise(conn: sqlite3.Connection, annee: int, type: str, *, categories: list[str] | None = None) -> dict:
    par: dict[str, list[int]] = {}
    for c, _, m, t in _mouvements(conn, annee, type):
        par.setdefault(c, [0] * 12)[m - 1] += t
    noms = list(categories) if categories is not None else referentiel(conn)
    mois_totaux = [sum(par.get(n, [0] * 12)[i] for n in noms) for i in range(12)]
    total = sum(mois_totaux)
    retenues = set(noms)
    return {"type": type, "lignes": [_ligne(list(par.get(n, [0] * 12)), total, categorie=n) for n in noms],
            "mois_totaux": mois_totaux, "total": total, "moyenne": diviser(total, 12),
            "hors_liste": sum(sum(v) for c, v in par.items() if c not in retenues)}


def _paires_du_referentiel(conn: sqlite3.Connection) -> list[tuple[str, str]]:
    return [(c, s) for c, s in conn.execute(
        "SELECT c.nom, s.nom FROM sous_categories s JOIN categories c ON c.id = s.categorie_id"
        " ORDER BY c.ordre, c.id, s.ordre, s.id")]


def sous_categories(conn: sqlite3.Connection, annee: int, type: str, *, par_nom: bool = False,
                    categories: list[str] | None = None) -> dict:
    mouvements = _mouvements(conn, annee, type)
    noms = list(categories) if categories is not None else referentiel(conn)
    retenues = set(noms)
    paires = [p for p in _paires_du_referentiel(conn) if p[0] in retenues]
    if categories is None:   # rien ne disparaît : les couples utilisés que le référentiel n'a pas, à la suite
        connues = set(paires)
        paires += sorted({(c, s) for c, s, _, _ in mouvements if s and c in retenues and (c, s) not in connues})
    par_paire: dict[tuple[str, str], int] = {}
    par_nom_seul: dict[str, int] = {}
    sans = 0
    for c, s, _, t in mouvements:
        par_paire[(c, s)] = par_paire.get((c, s), 0) + t
        if s:
            par_nom_seul[s.casefold()] = par_nom_seul.get(s.casefold(), 0) + t
        elif c in retenues:
            sans += t
    total = croise(conn, annee, type, categories=noms)["total"]
    lignes = []
    for rang, (c, s) in enumerate(paires):
        montant = par_nom_seul.get(s.casefold(), 0) if par_nom else par_paire.get((c, s), 0)
        if montant > 0:
            lignes.append({"categorie": c, "sous_categorie": s, "montant": montant, "moyenne": diviser(montant, 12),
                           "part": _part(montant, total), "rang_referentiel": rang})
    # décroissant ; à égalité, le plus bas dans le référentiel d'abord (clé du classeur : montant + ligne / 100 000)
    lignes.sort(key=lambda l: (-l["montant"], -l["rang_referentiel"]))
    return {"lignes": lignes, "sans_sous_categorie": sans}


def detail_categorie(conn: sqlite3.Connection, annee: int, type: str, categorie: str) -> dict:
    par: dict[str, list[int]] = {}
    for c, s, m, t in _mouvements(conn, annee, type):
        if c == categorie:
            par.setdefault(s, [0] * 12)[m - 1] += t
    noms = [s for c, s in _paires_du_referentiel(conn) if c == categorie]
    noms += sorted(s for s in par if s and s not in noms)
    mois_totaux = [sum(v[i] for v in par.values()) for i in range(12)]
    total = sum(mois_totaux)
    lignes = [_ligne(list(par.get(s, [0] * 12)), total, sous_categorie=s) for s in noms]
    if sum(par.get("", [])):
        lignes.append(_ligne(list(par[""]), total, sous_categorie=SANS))
    return {"categorie": categorie, "lignes": lignes, "mois_totaux": mois_totaux, "total": total}
