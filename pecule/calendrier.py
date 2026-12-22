"""Le calendrier des prélèvements (spec lot 6 § 6.2) : un mois, jour par jour, avec ses échéances — charges et
revenus récurrents cochés « Projection », échéances des paiements échelonnés, débits différés des cartes. Lecture
seule ; un jour absent du mois (29, 30, 31) tombe le dernier jour, comme dans la projection.
"""
from __future__ import annotations

import calendar
import sqlite3
from datetime import date

from .echeancier import du_au_mois
from .journal import derniere_date
from .projection import projeter
from .tableau_de_bord import compte_suivi

_ORDRE = {"revenu": 0, "charge": 1, "echelonne": 2, "debit_differe": 3}


def _voisin(annee: int, mois: int, pas: int) -> str:
    n = annee * 12 + mois - 1 + pas
    return f"{n // 12:04d}-{n % 12 + 1:02d}"


def mois(conn: sqlite3.Connection, annee: int, mois: int, aujourd_hui: date) -> dict:
    """Le mois (`annee`, `mois`) en échéances, jour par jour (montants en centimes)."""
    dernier = calendar.monthrange(annee, mois)[1]
    debut, fin = date(annee, mois, 1), date(annee, mois, dernier)
    par_jour: dict[int, list[dict]] = {n: [] for n in range(1, dernier + 1)}
    sans_jour: list[str] = []
    for quoi in ("charges", "revenus"):
        for e in du_au_mois(conn, annee, mois, quoi=quoi, pour="projection"):
            if not e.jour:
                if e.libelle not in sans_jour:
                    sans_jour.append(e.libelle)
                continue
            genre = {"charge": "charge", "revenu": "revenu", "echelonne": "echelonne", "credit": "charge"}[e.origine]
            par_jour[min(e.jour, dernier)].append({"libelle": e.libelle, "montant": e.montant, "genre": genre,
                                                   "categorie": e.categorie, "sous_categorie": e.sous_categorie})
    compte = compte_suivi(conn)
    if compte:
        for reglement, autre, montant in conn.execute(
                "SELECT substr(date_reglement, 1, 10), compte, sum(CASE type WHEN 'Dépense' THEN montant"
                " ELSE -montant END) FROM operations WHERE compte <> ? AND date_reglement >= ?"
                " AND substr(date_reglement, 1, 10) <= ? GROUP BY 1, 2 ORDER BY 1, 2",
                (compte, debut.isoformat(), fin.isoformat())):
            if montant:
                par_jour[int(reglement[8:10])].append({"libelle": f"Débit différé : {autre}", "montant": montant,
                                                       "genre": "debit_differe", "categorie": "",
                                                       "sous_categorie": ""})
    frontiere = derniere_date(conn)
    en_cours = (annee, mois) == (aujourd_hui.year, aujourd_hui.month)
    point_bas_le = None
    if en_cours and compte:
        pr = projeter(conn, compte, aujourd_hui)
        point_bas_le = pr["point_bas_le"] if pr else None
    jours = []
    for n in range(1, dernier + 1):
        echeances = sorted(par_jour[n], key=lambda e: (_ORDRE[e["genre"]], e["libelle"]))
        jour = date(annee, mois, n).isoformat()
        jours.append({"jour": n, "date": jour, "echeances": echeances,
                      "sorties": sum(e["montant"] for e in echeances if e["genre"] != "revenu"),
                      "entrees": sum(e["montant"] for e in echeances if e["genre"] == "revenu"),
                      "releve": frontiere is not None and jour <= frontiere, "point_bas": jour == point_bas_le})
    plus = max(jours, key=lambda j: j["sorties"])   # max garde le premier jour atteint
    return {"mois": f"{annee:04d}-{mois:02d}", "precedent": _voisin(annee, mois, -1),
            "suivant": _voisin(annee, mois, 1), "premier_jour": debut.weekday(), "jours": jours,
            "sorties": sum(j["sorties"] for j in jours), "entrees": sum(j["entrees"] for j in jours),
            "plus_charge": {"jour": plus["jour"], "date": plus["date"], "sorties": plus["sorties"]}
            if plus["sorties"] > 0 else None,
            "sans_jour": sans_jour, "frontiere": frontiere, "en_cours": en_cours}
