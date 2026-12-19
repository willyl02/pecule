"""Graphiques : les six vues du classeur (docs/reference/analyse.md § 4). Vision budget, année choisie.

Écarts voulus avec le classeur : la cascade est toujours construite sur les dépenses ; la part identifiée retire
les dépenses des catégories sans nature (« Non classé » de la 50/30/20) plutôt que deux catégories nommées.
"""
from __future__ import annotations

import sqlite3

from . import analyse, recurrent, tableau_de_bord, tendances
from .argent import diviser


def _cascade(conn: sqlite3.Connection, annee: int, revenus: int, depenses: int) -> list[dict]:
    lignes = analyse.croise(conn, annee, "Dépense")["lignes"]
    rangees = sorted(((l["total"], i, l["categorie"]) for i, l in enumerate(lignes) if l["total"] > 0),
                     key=lambda x: (-x[0], -x[1]))[:8]   # à égalité, la plus basse du référentiel d'abord
    marches = [{"nom": "Revenus", "montant": revenus, "debut": 0, "fin": revenus}]
    base = revenus
    for montant, _, nom in rangees:
        marches.append({"nom": nom, "montant": montant, "debut": base, "fin": base - montant})
        base -= montant
    autres = depenses - sum(m for m, _, _ in rangees)
    if autres:
        marches.append({"nom": "Autres dépenses", "montant": autres, "debut": base, "fin": base - autres})
    marches.append({"nom": "Solde de l'année", "montant": revenus - depenses, "debut": 0, "fin": revenus - depenses})
    return marches


def vues(conn: sqlite3.Connection, annee: int) -> dict:
    compte = tableau_de_bord.compte_suivi(conn)
    douze = tableau_de_bord.douze_mois(conn, annee, compte)
    mois = douze["mois"]
    synthese = recurrent.synthese(conn, annee)
    socle = diviser(synthese["total_annuel"], 12)
    non_classe = tendances.depenses_par_nature(conn, annee)[tendances.NON_CLASSE]
    return {
        "rythme": [{"mois": m["mois"], "revenus": m["revenus"], "depenses": m["depenses"],
                    "solde_compte": m["solde_compte"], "revenus_a_venir": m["revenus_a_venir"],
                    "solde_compte_projete": m["solde_compte_projete"]} for m in mois],
        "solde_jour": tableau_de_bord.soldes_du_jour(conn, compte, annee),
        "decouvert": (conn.execute("SELECT decouvert FROM comptes WHERE nom = ?", (compte,)).fetchone() or [0])[0]
        if compte else 0,
        "cascade": _cascade(conn, annee, douze["total"]["revenus"], douze["total"]["depenses"]),
        "postes": [{"categorie": p["categorie"], "sous_categorie": p["sous_categorie"], "montant": p["montant"]}
                   for p in tendances.pareto(conn, annee)["postes"][:12]],
        "socle": [{"categorie": c["categorie"], "annuel": c["annuel"]} for c in synthese["par_categorie"][:8]],
        "fixe_variable": [{"mois": m["mois"], "depenses": m["depenses"], "socle": socle} for m in mois],
        "part_identifiee": [{"mois": m["mois"], "depenses": m["depenses"], "non_identifiees": non_classe[i],
                             "identifiees": m["depenses"] - non_classe[i]} for i, m in enumerate(mois)],
    }
