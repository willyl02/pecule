"""Couverture d'un relevé : prolonge-t-il exactement ce qui est déjà chargé pour la même source ?
(docs/reference/import.md § 2)"""
from __future__ import annotations

import sqlite3
from datetime import date as Date

PREMIER, CONTIGU, JOINTIF, RECOUVREMENT, TROU = "PREMIER", "CONTIGU", "JOINTIF", "RECOUVREMENT", "TROU"
ECART = "ECART"      # des jours sans rien, dans un fichier qui ne dit pas sa période : peut-être normal


def fin_precedente(conn: sqlite3.Connection, source: str) -> Date | None:
    """La plus grande fin des imports de cette source (comparée exactement, sans casse)."""
    fin = conn.execute("SELECT max(fin) FROM imports WHERE lower(source) = lower(?)", (source.strip(),)).fetchone()[0]
    return Date.fromisoformat(fin) if fin else None


def fin_du_compte(conn: sqlite3.Connection, compte_id: int) -> Date | None:
    """Jusqu'où vont les relevés arrivés sur ce compte, de quelque fichier qu'ils viennent."""
    fin = conn.execute("SELECT max(fin) FROM imports WHERE compte_id = ?", (compte_id,)).fetchone()[0]
    return Date.fromisoformat(fin) if fin else None


def statut(fin_prec: Date | None, debut: Date) -> tuple[str, int]:
    """(statut, jours) : jours repris pour un recouvrement, jours manquants pour un trou, 0 sinon."""
    if fin_prec is None:
        return PREMIER, 0
    ecart = (debut - fin_prec).days
    if ecart == 1:
        return CONTIGU, 0
    if ecart == 0:
        return JOINTIF, 0
    if ecart < 0:
        return RECOUVREMENT, 1 - ecart
    return TROU, ecart - 1
