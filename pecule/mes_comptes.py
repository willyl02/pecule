"""Les comptes du foyer, hors livrets d'épargne : leur solde, ce qui est encore attendu et leurs mouvements.

Le solde se compte comme au Tableau de bord : celui de la banque si elle est lue, sinon un solde de départ, plus toutes les
lignes du compte. Tant qu'aucun des deux n'est connu, le solde ne s'invente pas : il se demande (un solde lu à une date suffit). Une carte à débit différé n'a
pas de solde, mais des achats pas encore débités.
"""
from __future__ import annotations

import sqlite3
from datetime import date as Date
from datetime import timedelta

from . import actions, banque_journal, journal, referentiels, virements
from .db import transaction
from .tableau_de_bord import MAINTENANT, compte_suivi, solde_au

DERNIERS = 15


def lister(conn: sqlite3.Connection) -> list[dict]:
    """Les comptes et les cartes ; un ancien compte de nature « Épargne » n'y est que s'il a des opérations."""
    return [c for c in referentiels.lister_comptes(conn) if c["nature"] != "epargne" or c["operations"]]


def _fiche(conn: sqlite3.Connection, c: dict, attente: list[dict], aujourdhui: Date) -> dict:
    nom, carte = c["nom"], c["nature"] == "carte"
    regle = conn.execute("SELECT 1 FROM rapprochements WHERE compte = ?", (nom,)).fetchone() is not None
    lu = not carte and banque_journal.depart(conn, nom) is not None      # le solde vient de la banque
    lendemain = aujourdhui + timedelta(days=1)
    fiche = {"id": c["id"], "nom": nom, "nature": c["nature"], "decouvert": c["decouvert"], "operations": c["operations"],
             "au": journal.derniere_date_du_compte(conn, nom) if c["operations"] or lu else None,
             "solde": solde_au(conn, nom, lendemain if lu else Date.max) if (regle or lu) and not carte else None, "lu": lu,
             "a_debiter": None, "attendu": 0, "annonce": 0,
             # le solde de départ du compte suivi se règle avec son rapprochement, au Tableau de bord
             "reglable": not carte and not lu and not (regle and nom == compte_suivi(conn))}
    if carte:
        fiche["a_debiter"] = conn.execute(
            "SELECT coalesce(sum(CASE type WHEN 'Dépense' THEN montant ELSE -montant END), 0) FROM operations"
            " WHERE compte = ? AND date_reglement > ?", (nom, aujourdhui.isoformat())).fetchone()[0]
    if lu:      # ce que la banque a déjà passé, même daté de demain, est dans son solde ; une ligne saisie en avance, non
        fiche["solde"] += banque_journal.en_avance(conn, nom, aujourdhui.isoformat())
        fiche["annonce"] = solde_au(conn, nom, Date.max) - fiche["solde"]
    for v in attente:
        for cote in v["cotes"]:
            if cote["compte"] == nom and cote["operation"] is None and cote["banque"] is None:
                fiche["attendu"] += v["montant"] if cote["cote"] == "arrivee" else -v["montant"]
    return fiche


def _attente(liste: list[dict]) -> list[dict]:
    return [v for v in liste if v["statut"] != "retrouvé"]


def vue(conn: sqlite3.Connection, aujourdhui: Date) -> dict:
    """La page Comptes : chaque compte, le total de ceux dont le solde est connu, les virements et leurs bouts."""
    virements.rapprocher(conn)
    liste = virements.lister(conn)
    comptes = [_fiche(conn, c, _attente(liste), aujourdhui) for c in lister(conn)]
    connus = [c["solde"] for c in comptes if c["solde"] is not None]
    return {"comptes": comptes, "total": sum(connus) if connus else None, "virements": liste, "bouts": virements.bouts(conn)}


def _compte(conn: sqlite3.Connection, id: int) -> dict:
    compte = next((c for c in lister(conn) if c["id"] == id), None)
    if compte is None:
        raise ValueError("Ce compte n'existe plus.")
    return compte


def _courbe(conn: sqlite3.Connection, nom: str) -> list[dict]:
    """Le solde de chaque fin de journée, sur les douze mois qui finissent à la dernière ligne du compte."""
    fin = conn.execute("SELECT max(substr(date, 1, 10)) FROM operations WHERE compte = ?", (nom,)).fetchone()[0]
    if not fin:
        return []
    fin = Date.fromisoformat(fin)
    premiere = Date.fromisoformat(conn.execute("SELECT min(substr(date, 1, 10)) FROM operations WHERE compte = ?",
                                               (nom,)).fetchone()[0])
    jour = max(fin - timedelta(days=364), premiere)
    par_jour = dict(conn.execute(
        "SELECT substr(date, 1, 10), sum(CASE type WHEN 'Revenu' THEN montant ELSE -montant END) FROM operations"
        " WHERE compte = ? AND date >= ? GROUP BY 1", (nom, jour.isoformat())).fetchall())
    solde, jours = solde_au(conn, nom, jour), []
    while jour <= fin:
        solde += par_jour.get(jour.isoformat(), 0)
        jours.append({"date": jour.isoformat(), "solde": solde})
        jour += timedelta(days=1)
    return jours


def tableau(conn: sqlite3.Connection, id: int, aujourdhui: Date) -> dict:
    """La page d'un compte : sa fiche, sa courbe (si son solde est connu), ses derniers mouvements, ses virements."""
    compte = _compte(conn, id)
    virements.rapprocher(conn)
    siens = [v for v in virements.lister(conn) if f"compte:{id}" in (v["de_ref"], v["vers_ref"])]
    fiche = _fiche(conn, compte, _attente(siens), aujourdhui)
    mouvements = [dict(r) for r in conn.execute(
        "SELECT id, date, type, libelle, montant, categorie, sous_categorie, banque IS NOT NULL AS banque FROM releve WHERE compte = ?"
        " ORDER BY date DESC, id DESC LIMIT ?", (compte["nom"], DERNIERS))]
    return {"compte": fiche, "courbe": _courbe(conn, compte["nom"]) if fiche["solde"] is not None else [],
            "mouvements": mouvements, "virements": siens}


def regler_solde(conn: sqlite3.Connection, personne_id: int | None, id: int, *, date: str, solde: int | None) -> None:
    """« Le 10 mars au soir, il y avait tant » : Rubaro en déduit le solde de départ."""
    compte = _compte(conn, id)
    if compte["nature"] == "carte":
        raise ValueError("Une carte n'a pas de solde : ses achats sont débités du compte.")
    try:
        jour = Date.fromisoformat(date or "")
    except (TypeError, ValueError):
        raise ValueError("Donne la date du solde.") from None
    if isinstance(solde, bool) or not isinstance(solde, int):
        raise ValueError("Donne le solde du compte ce jour-là.")
    with transaction(conn):
        depart = solde - conn.execute(
            "SELECT coalesce(sum(CASE type WHEN 'Revenu' THEN montant ELSE -montant END), 0) FROM operations"
            " WHERE compte = ? AND substr(date, 1, 10) <= ?", (compte["nom"], jour.isoformat())).fetchone()[0]
        conn.execute("INSERT INTO rapprochements (compte, solde_depart, modifie_par, modifie_le)"
                     f" VALUES (?, ?, ?, {MAINTENANT}) ON CONFLICT(compte) DO UPDATE SET solde_depart = excluded.solde_depart,"
                     " modifie_par = excluded.modifie_par, modifie_le = excluded.modifie_le", (compte["nom"], depart, personne_id))
        actions.noter(conn, personne_id, "solde du compte donné", compte["nom"])
