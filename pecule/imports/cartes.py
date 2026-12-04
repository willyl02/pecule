"""Cartes à débit différé : neutraliser les règlements groupés (docs/reference/import.md § 5).

Le compte courant porte une ligne « DEBIT DIFFERE … NNNN » par règlement, alors que les achats de la carte sont
déjà au journal un par un : la ligne groupée sort du budget. Contrôle : elle doit égaler la somme des achats de la
carte réglés à ±2 jours (les remboursements en moins).
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date as Date

from ..cartes import est_reglement
from ..referentiels import compte_pour_carte

TOLERANCE = 2          # centimes
JOURS = 2


@dataclass(frozen=True)
class EcartReglement:
    date: Date
    carte: str
    montant_releve: int  # centimes
    achats: int          # centimes : achats − remboursements réglés à ±2 jours


def neutraliser(conn: sqlite3.Connection) -> tuple[int, list[EcartReglement]]:
    """Sur tout le journal : chaque règlement groupé passe hors budget et reçoit sa date de règlement si elle
    manque. Rend le nombre de lignes neutralisées maintenant et les écarts de plus de 2 centimes."""
    reglements = conn.execute("SELECT id, date, libelle, montant, budget FROM operations"
                              " WHERE instr(upper(libelle), 'DEBIT DIFFERE') > 0 ORDER BY date, id").fetchall()
    n = conn.execute("UPDATE operations SET budget = 0 WHERE instr(upper(libelle), 'DEBIT DIFFERE') > 0"
                     " AND budget <> 0").rowcount
    conn.execute("UPDATE operations SET date_reglement = date WHERE instr(upper(libelle), 'DEBIT DIFFERE') > 0"
                 " AND (date_reglement IS NULL OR date_reglement = '')")
    ecarts = []
    for r in reglements:
        carte = est_reglement(r["libelle"])
        compte = compte_pour_carte(conn, carte)
        achats = 0
        if compte:
            achats = conn.execute(
                "SELECT coalesce(sum(CASE WHEN type = 'Dépense' THEN montant ELSE -montant END), 0) FROM operations"
                " WHERE compte = ? AND date_reglement IS NOT NULL AND abs(julianday(date_reglement) - julianday(?)) <= ?",
                (compte, r["date"], JOURS)).fetchone()[0]
        if abs(achats - r["montant"]) > TOLERANCE:
            ecarts.append(EcartReglement(Date.fromisoformat(r["date"]), carte, r["montant"], achats))
    return n, ecarts
