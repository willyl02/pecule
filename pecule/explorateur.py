"""Explorateur (docs/reference/analyse.md § 3) : une sélection d'opérations et ce qu'elle pèse.

Écart voulu avec le classeur : « toutes / tous » veut dire **aucun filtre** (le classeur exclut alors les lignes au
champ vide du total mais les garde dans le classement des 15 plus grosses).
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass

from .argent import diviser

_NOMS_DES_MOIS = ["Janvier", "Février", "Mars", "Avril", "Mai", "Juin", "Juillet", "Août", "Septembre", "Octobre",
                  "Novembre", "Décembre"]
PERIODES: dict[str, tuple[int, int]] = {
    "Année entière": (1, 12), "1er trimestre": (1, 3), "2e trimestre": (4, 6), "3e trimestre": (7, 9),
    "4e trimestre": (10, 12), "1er semestre": (1, 6), "2e semestre": (7, 12),
    **{nom: (m, m) for m, nom in enumerate(_NOMS_DES_MOIS, start=1)},
}
TYPES = ("Tous", "Dépense", "Revenu")


@dataclass
class Selection:
    annee: int
    periode: str = "Année entière"
    type: str = "Tous"
    categorie: str | None = None        # None : toutes
    sous_categorie: str | None = None   # None : toutes
    compte: str | None = None           # None : tous
    hors_budget: bool = False           # True : les lignes hors budget comptent aussi


def _conditions(s: Selection, annee: int, *, filtres: bool = True) -> tuple[str, list]:
    debut, fin = PERIODES[s.periode] if filtres else (1, 12)
    conds = ["date >= ?", "date < ?"]
    args: list = [f"{annee}-{debut:02d}-01", f"{annee + 1}-01-01" if fin == 12 else f"{annee}-{fin + 1:02d}-01"]
    if s.type != "Tous":
        conds.append("type = ?")
        args.append(s.type)
    if not s.hors_budget:
        conds.append("budget = 1")
    if filtres:
        for champ in ("categorie", "sous_categorie", "compte"):
            valeur = getattr(s, champ)
            if valeur is not None:
                conds.append(f"{champ} = ?")
                args.append(valeur)
    return " AND ".join(conds), args


def _somme(conn: sqlite3.Connection, s: Selection, annee: int, *, filtres: bool = True) -> int:
    ou, args = _conditions(s, annee, filtres=filtres)
    return conn.execute(f"SELECT coalesce(sum(montant), 0) FROM operations WHERE {ou}", args).fetchone()[0]


def explorer(conn: sqlite3.Connection, s: Selection) -> dict:
    if s.periode not in PERIODES:
        raise ValueError(f"Période inconnue : « {s.periode} ».")
    if s.type not in TYPES:
        raise ValueError(f"Type : Tous, Dépense ou Revenu, pas « {s.type} ».")
    ou, args = _conditions(s, s.annee)
    par = {m: (t, n) for m, t, n in conn.execute(
        f"SELECT CAST(substr(date, 6, 2) AS INTEGER), sum(montant), count(*) FROM operations WHERE {ou} GROUP BY 1",
        args)}
    total, nombre = sum(t for t, _ in par.values()), sum(n for _, n in par.values())
    debut, fin = PERIODES[s.periode]
    par_mois = []
    for m in range(1, 13):
        if debut <= m <= fin:
            t, n = par.get(m, (0, 0))
            par_mois.append({"mois": m, "montant": t, "nombre": n, "moyenne": diviser(t, n) if n else None,
                             "part": t / total if total else None})
        else:
            par_mois.append(None)
    plus_grosses = [dict(r) for r in conn.execute(
        "SELECT id, date, libelle, categorie, sous_categorie, compte, type, montant FROM operations"
        f" WHERE {ou} ORDER BY montant DESC, id DESC LIMIT 15", args)]
    annee_entiere = _somme(conn, s, s.annee, filtres=False)
    precedente = _somme(conn, s, s.annee - 1)
    mois_couverts = fin - debut + 1
    return {"total": total, "nombre": nombre, "moyenne": diviser(total, nombre) if nombre else None,
            "plus_grosse": plus_grosses[0]["montant"] if plus_grosses else None,
            "mois_couverts": mois_couverts, "moyenne_par_mois": diviser(total, mois_couverts),
            "part_annee": total / annee_entiere if annee_entiere else None,
            "annee_precedente": precedente, "evolution": total / precedente - 1 if precedente else None,
            "par_mois": par_mois, "plus_grosses": plus_grosses}
