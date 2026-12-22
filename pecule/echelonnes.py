"""Paiements en plusieurs fois (docs/reference/recurrent.md § 3) : remplace la feuille Échelonnés,
AjouterPaiementEchelonne et NettoyerPaiementsEchelonnes. Un plan alimente l'échéancier jusqu'à sa dernière échéance,
puis en sort tout seul.
"""
from __future__ import annotations

import sqlite3
from datetime import date

from . import actions
from .argent import diviser
from .db import transaction
from .echeancier import plus_mois

CHAMPS = ("marchand", "montant_total", "echeances", "premiere_echeance", "categorie", "sous_categorie", "paye_via")
MAINTENANT = "strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime')"
_ORDRE_STATUT = {"En cours": 0, "À venir": 1, "Soldé": 2}


def _date(valeur) -> date | None:
    try:
        return date.fromisoformat(valeur) if isinstance(valeur, str) and len(valeur) == 10 else None
    except ValueError:
        return None


def _valider(p: dict) -> dict:
    """Les contrôles de la feuille, dans son ordre : le premier qui échoue est dit."""
    marchand = " ".join(str(p.get("marchand") or "").split())
    if not marchand:
        raise ValueError("Indique le marchand.")
    total = p.get("montant_total")
    if isinstance(total, bool) or not isinstance(total, int) or total <= 0:
        raise ValueError("Le montant total doit être positif.")
    n = p.get("echeances")
    if isinstance(n, bool) or not isinstance(n, int) or not 2 <= n <= 24:
        raise ValueError("Le nombre d'échéances va de 2 à 24.")
    premiere = _date(p.get("premiere_echeance"))
    if premiere is None:
        raise ValueError("Indique la date de la 1re échéance.")
    categorie = " ".join(str(p.get("categorie") or "").split())
    if not categorie:
        raise ValueError("Choisis une catégorie.")
    return {"marchand": marchand, "montant_total": total, "echeances": n, "premiere_echeance": premiere.isoformat(),
            "categorie": categorie, "sous_categorie": " ".join(str(p.get("sous_categorie") or "").split()),
            "paye_via": " ".join(str(p.get("paye_via") or "").split())}


def apercu(montant_total: int, echeances: int, premiere: date) -> dict:
    montant = diviser(montant_total, echeances)
    return {"montant_echeance": montant, "premiere": montant_total - montant * (echeances - 1),
            "derniere": plus_mois(premiere, echeances - 1).isoformat()}


def etat(e: dict, aujourd_hui: date) -> dict:
    """Où en est un plan à la date donnée (échéances payées, reste, statut, prochaine échéance)."""
    premiere = date.fromisoformat(str(e["premiere_echeance"])[:10])
    n, total = int(e["echeances"]), int(e["montant_total"])
    montant = diviser(total, n)
    ecoules = (aujourd_hui.year - premiere.year) * 12 + aujourd_hui.month - premiere.month
    payees = min(n, max(0, ecoules + (1 if aujourd_hui.day >= premiere.day else 0)))
    solde = payees >= n
    statut = "Soldé" if solde else ("À venir" if payees <= 0 else "En cours")
    return {**e, "montant_echeance": montant, "derniere": plus_mois(premiere, n - 1).isoformat(), "payees": payees,
            "reste": (n - payees) * montant if payees else total, "avancement": payees / n, "statut": statut,
            "prochaine": None if solde else plus_mois(premiere, payees).isoformat()}


def lister(conn: sqlite3.Connection, aujourd_hui: date) -> dict:
    plans = [etat(dict(r), aujourd_hui) for r in conn.execute(
        "SELECT e.*, pc.nom AS cree_par_nom, pm.nom AS modifie_par_nom FROM echelonnes e"
        " LEFT JOIN personnes pc ON pc.id = e.cree_par LEFT JOIN personnes pm ON pm.id = e.modifie_par")]
    plans.sort(key=lambda p: (_ORDRE_STATUT[p["statut"]], p["premiere_echeance"], p["id"]))
    total = sum(p["montant_total"] for p in plans)
    reste = sum(p["reste"] for p in plans)
    prochaines = [p["prochaine"] for p in plans if p["prochaine"]]
    return {"plans": plans, "totaux": {
        "total": total, "reste": reste,
        "mensualites_en_cours": sum(p["montant_echeance"] for p in plans if p["statut"] == "En cours"),
        "avancement": 1 - reste / total if total else None,
        "en_cours": sum(1 for p in plans if p["statut"] == "En cours"),
        "prochaine": min(prochaines) if prochaines else None}}


def ajouter(conn: sqlite3.Connection, personne_id: int | None, champs: dict) -> int:
    v = _valider(champs)
    with transaction(conn):
        id = conn.execute(f"INSERT INTO echelonnes ({', '.join(CHAMPS)}, cree_par) VALUES"
                          f" ({', '.join('?' * len(CHAMPS))}, ?)", (*(v[c] for c in CHAMPS), personne_id)).lastrowid
        actions.noter(conn, personne_id, "paiement échelonné ajouté",
                      f"{v['marchand']} : {v['echeances']} × {diviser(v['montant_total'], v['echeances']) / 100:.2f} €")
    return id


def modifier(conn: sqlite3.Connection, personne_id: int | None, id: int, champs: dict) -> None:
    with transaction(conn):
        ligne = conn.execute("SELECT * FROM echelonnes WHERE id = ?", (id,)).fetchone()
        if ligne is None:
            raise ValueError("Ce paiement échelonné n'existe plus.")
        v = _valider({**dict(ligne), **{c: x for c, x in champs.items() if c in CHAMPS}})
        conn.execute(f"UPDATE echelonnes SET {', '.join(f'{c} = ?' for c in CHAMPS)}, modifie_par = ?,"
                     f" modifie_le = {MAINTENANT} WHERE id = ?", (*(v[c] for c in CHAMPS), personne_id, id))
        actions.noter(conn, personne_id, "paiement échelonné modifié", v["marchand"])


def supprimer(conn: sqlite3.Connection, personne_id: int | None, id: int) -> None:
    with transaction(conn):
        ligne = conn.execute("SELECT marchand FROM echelonnes WHERE id = ?", (id,)).fetchone()
        if ligne:
            conn.execute("DELETE FROM echelonnes WHERE id = ?", (id,))
            actions.noter(conn, personne_id, "paiement échelonné supprimé", ligne["marchand"])
