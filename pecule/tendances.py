"""Tendances (docs/reference/analyse.md § 2) : Pareto des sous-catégories, moyenne mobile sur trois mois, règle
50/30/20. Vision budget.

Écarts voulus avec le classeur : la moyenne mobile d'un mois futur n'est pas affichée (le classeur y compte des
zéros) ; la 50/30/20 prend toutes les catégories (le classeur s'arrête à la 25e). Les catégories de type « Revenu »
ne comptent dans aucune des quatre parts, comme dans le classeur, qui leur donne l'étiquette « Revenu ».
"""
from __future__ import annotations

import sqlite3
from datetime import date

from . import analyse, tableau_de_bord
from .argent import diviser
from .referentiels import NATURES

ZONES = ("A — l'essentiel", "B — secondaire", "C — marginal")
NON_CLASSE = "Non classé"
CIBLES = {"Besoin": 0.50, "Envie": 0.30, "Épargne": 0.20, NON_CLASSE: None}
SEUIL_ALERTE = 0.15


def pareto(conn: sqlite3.Connection, annee: int, *, type: str = "Dépense", par_nom: bool = False,
           categories: list[str] | None = None) -> dict:
    lignes = analyse.sous_categories(conn, annee, type, par_nom=par_nom, categories=categories)["lignes"]
    total = analyse.croise(conn, annee, type, categories=categories)["total"]
    postes, cumul = [], 0
    for rang, l in enumerate(lignes[:30], start=1):
        cumul += l["montant"]
        # en entiers : 80 % pile reste en zone A
        zone = ZONES[0] if 100 * cumul <= 80 * total else ZONES[1] if 100 * cumul <= 95 * total else ZONES[2]
        postes.append({"rang": rang, "categorie": l["categorie"], "sous_categorie": l["sous_categorie"],
                       "montant": l["montant"], "part": l["part"], "cumul": cumul / total if total else None,
                       "zone": zone})
    return {"total_categories": total, "total_30": sum(p["montant"] for p in postes),
            "zone_a": sum(1 for p in postes if p["zone"] == ZONES[0]), "postes_positifs": len(lignes),
            "postes": postes}


def _moyenne_des_actifs(valeurs: list[int]) -> int:
    actifs = [v for v in valeurs if v > 0]
    return diviser(sum(actifs), len(actifs)) if actifs else 0


def moyenne_mobile(conn: sqlite3.Connection, annee: int, aujourd_hui: date) -> dict:
    douze = tableau_de_bord.douze_mois(conn, annee, None)["mois"]
    depenses = [m["depenses"] for m in douze]
    revenus = [m["revenus"] for m in douze]
    moyenne = _moyenne_des_actifs(depenses)
    mois = []
    for i, (b, e) in enumerate(zip(depenses, revenus)):
        futur = date(annee, i + 1, 1) > aujourd_hui
        mm = diviser(sum(depenses[i - 2:i + 1]), 3) if i >= 2 and not futur else None
        ecart = b / moyenne - 1 if b and moyenne else None
        mois.append({"mois": i + 1, "depenses": b, "moyenne_mobile": mm, "ecart": ecart,
                     "alerte": ecart is not None and ecart > SEUIL_ALERTE, "revenus": e, "solde": e - b})
    return {"mois": mois, "moyenne_depenses": moyenne, "moyenne_revenus": _moyenne_des_actifs(revenus)}


def depenses_par_nature(conn: sqlite3.Connection, annee: int, *, categories: list[str] | None = None
                        ) -> dict[str, list[int]]:
    """Besoin, Envie, Épargne, Non classé → dépenses de chaque mois (vision budget)."""
    infos = {r["nom"]: (r["type"], r["nature"]) for r in conn.execute("SELECT nom, type, nature FROM categories")}
    retenues = set(categories) if categories is not None else None
    par = {n: [0] * 12 for n in CIBLES}
    for categorie, m, total in conn.execute(
            "SELECT categorie, CAST(substr(date, 6, 2) AS INTEGER), sum(montant) FROM operations"
            " WHERE budget = 1 AND type = 'Dépense' AND date >= ? AND date < ? GROUP BY 1, 2",
            (f"{annee}-01-01", f"{annee + 1}-01-01")):
        if retenues is not None and categorie not in retenues:
            continue
        genre, nature = infos.get(categorie, (None, None))
        if genre == "Revenu":
            continue
        par[nature if nature in NATURES else NON_CLASSE][m - 1] += total
    return par


def cinquante_trente_vingt(conn: sqlite3.Connection, annee: int, *, categories: list[str] | None = None) -> dict:
    par = depenses_par_nature(conn, annee, categories=categories)
    montants = {n: sum(v) for n, v in par.items()}
    total = sum(montants.values())
    parts = []
    for nature, cible in CIBLES.items():
        part = montants[nature] / total if total else None
        parts.append({"nature": nature, "cible": cible, "montant": montants[nature], "part": part,
                      "ecart": part - cible if part is not None and cible is not None else None})
    par_mois = []
    for i in range(12):
        total_mois = sum(par[n][i] for n in CIBLES)
        par_mois.append({"mois": i + 1, "total": total_mois, "parts": [
            {"nature": n, "montant": par[n][i], "part": par[n][i] / total_mois if total_mois else None}
            for n in CIBLES]})
    return {"parts": parts, "total": total, "par_mois": par_mois}
