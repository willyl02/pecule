"""La frise du mois : chaque mouvement du compte suivi à son jour, sur quatre lignes (revenus, charges, achats, épargne),
et le solde qui en résulte. Après la dernière date du relevé, ce qui est attendu (projection.py)."""
from __future__ import annotations

import sqlite3
from datetime import date

from . import projection, surveillance
from .bilan import libelle

LIGNES = ("Revenus", "Charges", "Achats", "Épargne")


def calculer(conn: sqlite3.Connection, aujourdhui: date, *, mois: str | None = None) -> dict | None:
    """Le mois en cours, ou un autre (jusqu'à un an devant) ; None sans compte suivi."""
    from .tableau_de_bord import compte_suivi
    compte = compte_suivi(conn)
    try:
        cible = (int(mois[:4]), int(mois[5:7])) if mois else (aujourdhui.year, aujourdhui.month)
        date(*cible, 1)
    except ValueError:
        raise ValueError("Mois invalide : AAAA-MM.") from None
    pr = projection.projeter(conn, compte, aujourdhui, cible)
    if pr is None:
        return None
    charges = {op["id"] for siennes in surveillance.rattacher(conn).values() for op in siennes}
    epargne = {r[0] for r in conn.execute("SELECT nom FROM categories WHERE nature = 'Épargne'")}
    points = []
    for op in conn.execute("SELECT id, date, type, libelle, montant, categorie FROM releve WHERE compte = ?"
                           " AND date >= ? AND date <= ? ORDER BY date, id",
                           (compte, pr["debut"], pr["jours"][-1]["date"])):
        ligne = ("Épargne" if op["categorie"] in epargne else "Revenus" if op["type"] == "Revenu"
                 else "Charges" if op["id"] in charges else "Achats")
        points.append({"jour": int(op["date"][8:10]), "ligne": ligne, "libelle": op["libelle"], "montant": op["montant"],
                       "entree": op["type"] == "Revenu", "attendu": False})
    for x in pr["a_venir"]:
        points.append({"jour": int(x["date"][8:10]), "libelle": x["libelle"], "montant": x["montant"], "attendu": True,
                       "ligne": {"revenu": "Revenus", "debit_differe": "Achats"}.get(x["genre"], "Charges"),
                       "entree": x["genre"] == "revenu"})
    clef = "%04d-%02d" % cible
    return {"mois": clef, "nom": libelle(clef), "compte": compte, "lignes": list(LIGNES), "points": points,
            "frontiere": pr["frontiere"], "solde_debut": pr["solde_debut"],
            "soldes": [{"solde": j["solde"], "prevu": pr["frontiere"] is None or j["date"] > pr["frontiere"]}
                       for j in pr["jours"]],
            "fin_de_mois": pr["fin_de_mois"], "decouvert": pr["decouvert"],
            "precedent": pr["precedent"], "suivant": pr["suivant"]}
