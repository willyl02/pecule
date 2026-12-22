"""Qui achète quoi : les dépenses de chaque personne, d'après les comptes et les cartes qui sont à elle.

Un compte sans titulaire (le compte joint) est « commun ». Les dépenses sont celles de la vision budget (un achat par
carte à sa date d'achat, son prélèvement groupé ignoré), sans les versements d'épargne.
"""
from __future__ import annotations

import sqlite3
from datetime import date

from . import actions, journal
from .db import transaction

COMMUN = 0          # la clé des dépenses communes dans `montants`


def attribuer(conn: sqlite3.Connection, personne_id: int | None, compte_id: int, titulaire_id: int | None) -> None:
    """À qui est ce compte ou cette carte ; None : commun."""
    with transaction(conn):
        compte = conn.execute("SELECT nom FROM comptes WHERE id = ?", (compte_id,)).fetchone()
        if compte is None:
            raise ValueError("Ce compte n'existe plus.")
        qui = conn.execute("SELECT nom FROM personnes WHERE id = ?", (titulaire_id,)).fetchone() if titulaire_id else None
        if titulaire_id and qui is None:
            raise ValueError("Cette personne n'existe plus.")
        conn.execute("UPDATE comptes SET titulaire_id = ? WHERE id = ?", (titulaire_id or None, compte_id))
        actions.noter(conn, personne_id, "titulaire d'un compte", f"{compte['nom']} → {qui['nom'] if qui else 'commun'}")


def calculer(conn: sqlite3.Connection, aujourdhui: date, *, annee: int | None = None, mois: str | None = None) -> dict:
    """Un mois (« AAAA-MM ») ou une année entière ; ni l'un ni l'autre : le dernier mois du journal."""
    if annee is None and mois is None:
        mois = (journal.derniere_date(conn) or aujourdhui.isoformat())[:7]
    periode = mois or f"{annee:04d}"
    personnes = [dict(r) for r in conn.execute("SELECT id, nom FROM personnes ORDER BY id")]
    comptes = [dict(r) for r in conn.execute("SELECT id, nom, nature, numero_carte, titulaire_id FROM comptes"
                                             " ORDER BY ordre, id")]
    titulaire = {c["nom"]: c["titulaire_id"] or COMMUN for c in comptes}
    par_compte: dict[str, int] = {}
    par_categorie: dict[str, dict[int, int]] = {}
    totaux = {COMMUN: 0, **{p["id"]: 0 for p in personnes}}
    nombres = dict.fromkeys(totaux, 0)
    for r in conn.execute(
            "SELECT coalesce(categorie, '') AS categorie, compte, sum(montant) AS montant, count(*) AS n FROM operations"
            " WHERE budget = 1 AND type = 'Dépense' AND substr(date, 1, ?) = ? AND coalesce(categorie, '') NOT IN"
            " (SELECT nom FROM categories WHERE nature = 'Épargne') GROUP BY 1, 2", (len(periode), periode)):
        qui = titulaire.get(r["compte"], COMMUN)
        totaux[qui] += r["montant"]
        nombres[qui] += r["n"]
        par_compte[r["compte"]] = par_compte.get(r["compte"], 0) + r["montant"]
        ligne = par_categorie.setdefault(r["categorie"], {})
        ligne[qui] = ligne.get(qui, 0) + r["montant"]
    total = sum(totaux.values())
    lignes = [{"categorie": c, "montants": m, "total": sum(m.values())} for c, m in par_categorie.items()]
    return {"mois": mois, "annee": int(periode[:4]), "total": total,
            "attribue": any(c["titulaire_id"] for c in comptes),
            "groupes": [{"id": id, "nom": nom, "total": totaux[id], "nombre": nombres[id],
                         "part": round(totaux[id] / total, 4) if total else None,
                         "comptes": [c["nom"] for c in comptes if (c["titulaire_id"] or COMMUN) == id]}
                        for id, nom in [*((p["id"], p["nom"]) for p in personnes), (COMMUN, "Commun")]],
            "lignes": sorted(lignes, key=lambda l: (-l["total"], l["categorie"])),
            "comptes": [{**c, "total": par_compte.get(c["nom"], 0)} for c in comptes]}
