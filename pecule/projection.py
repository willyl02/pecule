"""Projection du mois en cours (docs/reference/tableau-de-bord.md § 4) : jour par jour, le solde du compte suivi
jusqu'à la fin du mois calendaire, réel jusqu'à la dernière date du journal (la frontière), projeté au-delà avec
l'échéancier des charges et des revenus et les débits différés des cartes.
"""
from __future__ import annotations

import calendar
import sqlite3
from datetime import date

from .argent import diviser, en_centimes
from .db import sans_accents
from .echeancier import du_au_mois
from .journal import derniere_date
from .tableau_de_bord import solde_au

_ORDRE_GENRE = {"revenu": 0, "charge": 1, "debit_differe": 2}
# Le solde à garder en fin de mois (hypothèse en euros) : le reste à vivre est ce qui reste au-dessus.
HYPOTHESE_PLANCHER = "solde_plancher"
LIBELLE_PLANCHER = "Solde à garder en fin de mois (€)"


def plancher(conn: sqlite3.Connection) -> int:
    """Le solde à garder en centimes ; absent, vide ou négatif : 0."""
    ligne = conn.execute("SELECT valeur FROM hypotheses WHERE cle = ?", (HYPOTHESE_PLANCHER,)).fetchone()
    valeur = en_centimes(ligne["valeur"]) if ligne and ligne["valeur"] is not None else None
    return max(valeur or 0, 0)


def reste_a_vivre(pr: dict, plancher: int) -> dict:
    """Ce qu'on peut encore dépenser d'ici la fin du mois : le solde projeté au dernier jour moins le solde à garder,
    et par jour sur les jours non encore relevés (du lendemain de la frontière à la fin du mois)."""
    debut = date.fromisoformat(pr["debut"])
    fin = date(debut.year, debut.month, calendar.monthrange(debut.year, debut.month)[1])
    frontiere = date.fromisoformat(pr["frontiere"]) if pr["frontiere"] else None
    if frontiere is None or frontiere < debut:
        jours = fin.day
    else:
        jours = max((fin - frontiere).days, 0)
    montant = pr["fin_de_mois"] - plancher
    return {"montant": montant, "plancher": plancher, "fin_de_mois": pr["fin_de_mois"], "jours": jours,
            "par_jour": diviser(montant, jours) if montant > 0 and jours > 0 else None, "au": pr["frontiere"],
            "jusqu_au": fin.isoformat()}


def projeter(conn: sqlite3.Connection, compte: str | None, aujourd_hui: date) -> dict | None:
    if not compte:
        return None
    annee, mois = aujourd_hui.year, aujourd_hui.month
    dernier = calendar.monthrange(annee, mois)[1]
    debut, fin = date(annee, mois, 1), date(annee, mois, dernier)
    frontiere = derniere_date(conn)
    solde_debut = solde_au(conn, compte, debut)

    def projete(jour: date) -> bool:
        return frontiere is None or jour.isoformat() > frontiere

    # Échéancier du mois : un jour absent du mois (29, 30, 31) tombe le dernier jour.
    prevus: dict[int, dict[str, int]] = {n: {"revenu": 0, "charge": 0} for n in range(1, dernier + 1)}
    a_venir, sans_jour = [], []
    for quoi, genre in (("charges", "charge"), ("revenus", "revenu")):
        for e in du_au_mois(conn, annee, mois, quoi=quoi, pour="projection"):
            if not e.jour:
                sans_jour.append(e.libelle)
                continue
            jour = date(annee, mois, min(e.jour, dernier))
            if projete(jour):
                prevus[jour.day][genre] += e.montant
                a_venir.append({"date": jour.isoformat(), "libelle": e.libelle, "montant": e.montant, "genre": genre})

    # Débits différés : achats des autres comptes réglés ce mois-ci, après la frontière.
    differes: dict[int, int] = {}
    for reglement, autre, montant in conn.execute(
            "SELECT date_reglement, compte, sum(CASE type WHEN 'Dépense' THEN montant ELSE -montant END)"
            " FROM operations WHERE compte <> ? AND date_reglement >= ? AND date_reglement <= ?"
            " GROUP BY 1, 2 ORDER BY 1, 2", (compte, debut.isoformat(), fin.isoformat())):
        jour = date.fromisoformat(reglement[:10])
        if projete(jour) and montant:
            differes[jour.day] = differes.get(jour.day, 0) + montant
            a_venir.append({"date": jour.isoformat(), "libelle": f"Débit différé : {autre}", "montant": montant,
                            "genre": "debit_differe"})

    enregistres = dict(conn.execute(
        "SELECT CAST(substr(date, 9, 2) AS INTEGER), sum(CASE type WHEN 'Revenu' THEN montant ELSE -montant END)"
        " FROM operations WHERE compte = ? AND date >= ? AND date <= ? GROUP BY 1",
        (compte, debut.isoformat(), fin.isoformat())).fetchall())

    jours, solde = [], solde_debut
    for n in range(1, dernier + 1):
        jour = date(annee, mois, n)
        reel = not projete(jour)
        ligne = {"jour": n, "date": jour.isoformat(), "enregistre": enregistres.get(n, 0) if reel else 0,
                 "revenus_prevus": prevus[n]["revenu"], "charges_prevues": prevus[n]["charge"],
                 "debits_differes": differes.get(n, 0)}
        solde += ligne["enregistre"] + ligne["revenus_prevus"] - ligne["charges_prevues"] - ligne["debits_differes"]
        jours.append({**ligne, "solde": solde})

    def somme(cle: str) -> int:
        return sum(j[cle] for j in jours)

    bas = min(jours, key=lambda j: j["solde"])    # min garde le premier jour atteint
    decouvert = conn.execute("SELECT decouvert FROM comptes WHERE nom = ?", (compte,)).fetchone()
    a_venir.sort(key=lambda a: (a["date"], _ORDRE_GENRE[a["genre"]], a["libelle"]))
    resultat = {"compte": compte, "debut": debut.isoformat(), "solde_debut": solde_debut, "frontiere": frontiere,
            "jours": jours, "enregistre": somme("enregistre"), "revenus_a_venir": somme("revenus_prevus"),
            "charges_a_venir": somme("charges_prevues"), "debits_a_venir": somme("debits_differes"),
            "fin_de_mois": solde, "point_bas": bas["solde"], "point_bas_le": bas["date"],
            "decouvert": decouvert[0] if decouvert else 0, "a_venir": a_venir, "sans_jour": sans_jour}
    resultat["reste_a_vivre"] = reste_a_vivre(resultat, plancher(conn))
    return resultat


def revenus_a_venir(conn: sqlite3.Connection, annee: int, aujourd_hui: date) -> list[dict]:
    """Pour chaque mois de l'année (douze entrées) : les revenus récurrents cochés Projection encore attendus, ceux
    dont la date tombe après la dernière date du journal, jusqu'au mois en cours (au-delà, c'est la Prévision). Un
    revenu irrégulier compte pour son montant prévu du mois. Un revenu qui a un libellé bancaire et dont un virement
    est déjà au journal ce mois-là n'est plus attendu. Rend [{montant, lignes: [{libelle, montant, date}]}]."""
    resultat = [{"montant": 0, "lignes": []} for _ in range(12)]
    frontiere = derniere_date(conn)
    if frontiere is None:
        return resultat
    borne = date.fromisoformat(frontiere[:10])
    cles = {r[0]: (r[1] or "").strip() for r in conn.execute("SELECT id, libelle_bancaire FROM revenus")}
    for m in range(1, 13):
        if (annee, m) > (aujourd_hui.year, aujourd_hui.month):
            break
        dernier = calendar.monthrange(annee, m)[1]
        debut, fin = date(annee, m, 1), date(annee, m, dernier)
        if fin <= borne:
            continue
        for e in du_au_mois(conn, annee, m, quoi="revenus", pour="projection"):
            jour = date(annee, m, min(e.jour or dernier, dernier))
            if jour <= borne:
                continue
            cle = cles.get(e.id)
            if cle and conn.execute("SELECT 1 FROM operations WHERE type = 'Revenu' AND date >= ? AND date <= ?"
                                    " AND sans_accents(libelle) LIKE ?",
                                    (debut.isoformat(), fin.isoformat(), f"%{sans_accents(cle)}%")).fetchone():
                continue
            resultat[m - 1]["lignes"].append({"libelle": e.libelle, "montant": e.montant, "date": jour.isoformat()})
            resultat[m - 1]["montant"] += e.montant
        resultat[m - 1]["lignes"].sort(key=lambda x: (x["date"], x["libelle"]))
    return resultat
