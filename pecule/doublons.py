"""Contrôle doublon des charges, permanent (docs/reference/recurrent.md § 5) : remplace DetecterDoublonsCharges et
EffacerControleDoublons. « C'est voulu » écarte une charge du contrôle ; « Réafficher » les y remet toutes.
"""
from __future__ import annotations

import re
import sqlite3

from . import actions
from .db import sans_accents, transaction

_HORS = re.compile(r"[^A-Z0-9]+")


def normaliser(libelle: str) -> str:
    """Majuscules, sans accents, tout caractère hors A-Z et 0-9 remplacé par un espace, espaces réduits."""
    return _HORS.sub(" ", sans_accents(libelle or "").upper()).strip()


def verdict(a: dict, b: dict) -> str | None:
    """Le premier verdict qui s'applique à deux charges, ou None."""
    na, nb = normaliser(a["libelle"]), normaliser(b["libelle"])
    if na == nb:
        return "Doublon"
    if len(na) >= 6 and len(nb) >= 6 and (na in nb or nb in na):
        return "Très probable"
    mots_a = {m for m in na.split() if len(m) >= 4}
    if len(mots_a & {m for m in nb.split() if len(m) >= 4}) >= 2:
        return "À vérifier"
    montant_a, montant_b = a.get("montant") or 0, b.get("montant") or 0
    if (montant_a > 0 and montant_a == montant_b and (a.get("periodicite") or "") == (b.get("periodicite") or "")
            and (a.get("categorie") or "") == (b.get("categorie") or "")):
        return "Même montant et catégorie"
    return None


def alertes(conn: sqlite3.Connection) -> dict[int, list[dict]]:
    """Charge → [{autre_id, autre_libelle, verdict}], entre charges qui ne sont pas « voulues » ni en pause."""
    charges = [dict(r) for r in conn.execute("SELECT id, libelle, montant, periodicite, categorie FROM charges"
                                             " WHERE doublon_verifie = 0 AND suspendue_le IS NULL"
                                             " ORDER BY ordre, id")]
    resultat: dict[int, list[dict]] = {}
    for i, a in enumerate(charges):
        for b in charges[i + 1:]:
            v = verdict(a, b)
            if v:
                resultat.setdefault(a["id"], []).append({"autre_id": b["id"], "autre_libelle": b["libelle"], "verdict": v})
                resultat.setdefault(b["id"], []).append({"autre_id": a["id"], "autre_libelle": a["libelle"], "verdict": v})
    return resultat


def ecarter(conn: sqlite3.Connection, personne_id: int | None, charge_id: int) -> None:
    """« C'est voulu » : la charge sort du contrôle."""
    with transaction(conn):
        ligne = conn.execute("SELECT libelle FROM charges WHERE id = ?", (charge_id,)).fetchone()
        if ligne is None:
            raise ValueError("Cette charge n'existe plus.")
        conn.execute("UPDATE charges SET doublon_verifie = 1 WHERE id = ?", (charge_id,))
        actions.noter(conn, personne_id, "doublon écarté", ligne["libelle"])


def reafficher(conn: sqlite3.Connection, personne_id: int | None) -> int:
    """Remet toutes les charges écartées dans le contrôle ; rend leur nombre."""
    with transaction(conn):
        n = conn.execute("UPDATE charges SET doublon_verifie = 0 WHERE doublon_verifie = 1").rowcount
        if n:
            actions.noter(conn, personne_id, "alertes de doublon réaffichées", f"{n} charge(s)")
    return n
