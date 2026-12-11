"""Journal des actions : qui a fait quoi, quand (imports, reprises, reclassements, restaurations…)."""
from __future__ import annotations

import sqlite3

_CHAMPS = ("SELECT a.id, a.quand, a.personne_id, p.nom AS personne, a.quoi, a.detail"
           " FROM actions a LEFT JOIN personnes p ON p.id = a.personne_id")


def noter(conn: sqlite3.Connection, personne_id: int | None, quoi: str, detail: str = "", *,
          depuis_pdf: bool = False) -> None:
    """personne_id None : Pécule lui-même (reprise, tâche automatique). `depuis_pdf` : saisie pré-remplie par la
    lecture d'un PDF, que le détail mentionne."""
    if depuis_pdf:
        detail = f"{detail} (lue dans un PDF)".strip()
    conn.execute("INSERT INTO actions (personne_id, quoi, detail) VALUES (?, ?, ?)", (personne_id, quoi, detail))


def lister(conn: sqlite3.Connection, limite: int = 200) -> list[dict]:
    """Les plus récentes d'abord."""
    return [dict(r) for r in conn.execute(f"{_CHAMPS} ORDER BY a.quand DESC, a.id DESC LIMIT ?", (limite,))]


def depuis(conn: sqlite3.Connection, quand: str) -> list[dict]:
    """Les actions faites à partir de `quand` (ISO), dans l'ordre où elles ont eu lieu."""
    return [dict(r) for r in conn.execute(f"{_CHAMPS} WHERE a.quand >= ? ORDER BY a.quand, a.id", (quand,))]
