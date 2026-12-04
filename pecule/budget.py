"""Budget : d'où vient l'argent, où il va (docs/reference/budget-flux.md). Vision budget, année choisie.

Par catégorie : la dépense réalisée se range dans un bloc. Le bloc forcé l'emporte ; sinon une catégorie de nature
Épargne va en épargne, et les autres sont « mixtes » : la part couverte par le récurrent de l'année est
incompressible, le reste pilotable. Le schéma s'équilibre toujours : la trésorerie mobilisée comble un déficit,
« non affecté » reçoit un excédent, « hors liste » ce dont la catégorie n'est pas dans la liste.
"""
from __future__ import annotations

import sqlite3

from . import actions, recurrent
from .db import transaction

BLOCS = ("incompressible", "pilotable", "epargne", "mixte")
NOMS_DES_BLOCS = {"incompressible": "Socle incompressible", "pilotable": "Dépenses pilotables", "epargne": "Épargne",
                  "non_affecte": "Non affecté"}
MAINTENANT = "strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime')"


def regler_bloc(conn: sqlite3.Connection, personne_id: int | None, categorie: str, bloc: str | None) -> None:
    """Force le bloc d'une catégorie ; None la remet en automatique."""
    if bloc is not None and bloc not in BLOCS:
        raise ValueError(f"Bloc inconnu : « {bloc} » (incompressible, pilotable, epargne ou mixte).")
    with transaction(conn):
        if not conn.execute("SELECT 1 FROM categories WHERE nom = ?", (categorie,)).fetchone():
            raise ValueError(f"Catégorie inconnue : « {categorie} ».")
        if bloc is None:
            conn.execute("DELETE FROM budget_blocs WHERE categorie = ?", (categorie,))
        else:
            conn.execute(f"INSERT INTO budget_blocs (categorie, bloc, modifie_par, modifie_le) VALUES (?, ?, ?,"
                         f" {MAINTENANT}) ON CONFLICT(categorie) DO UPDATE SET bloc = excluded.bloc,"
                         " modifie_par = excluded.modifie_par, modifie_le = excluded.modifie_le",
                         (categorie, bloc, personne_id))
        actions.noter(conn, personne_id, "bloc du budget", f"{categorie} → {bloc or 'automatique'}")


def _sommes(conn: sqlite3.Connection, annee: int) -> dict[tuple[str, str], int]:
    return {(c, t): s for c, t, s in conn.execute(
        "SELECT categorie, type, sum(montant) FROM operations WHERE budget = 1 AND date >= ? AND date < ?"
        " GROUP BY 1, 2", (f"{annee}-01-01", f"{annee + 1}-01-01"))}


def _ventiler(depense: int, recurrent_annuel: int, bloc: str) -> tuple[int, int, int]:
    """(incompressible, pilotable, épargne) d'une dépense selon son bloc."""
    if bloc == "incompressible":
        return depense, 0, 0
    if bloc == "pilotable":
        return 0, depense, 0
    if bloc == "epargne":
        return 0, 0, depense
    socle = min(depense, recurrent_annuel)
    return socle, depense - socle, 0


def flux(conn: sqlite3.Connection, annee: int, *, categories: list[str] | None = None) -> dict:
    infos = {r["nom"]: (r["type"], r["nature"]) for r in conn.execute("SELECT nom, type, nature FROM categories")}
    noms = list(categories) if categories is not None else [
        r[0] for r in conn.execute("SELECT nom FROM categories ORDER BY ordre, id")]
    forces = dict(conn.execute("SELECT categorie, bloc FROM budget_blocs").fetchall())
    recurrents = {c["categorie"]: c["annuel"] for c in recurrent.synthese(conn, annee)["par_categorie"]}
    sommes = _sommes(conn, annee)
    lignes = []
    for nom in noms:
        genre, nature = infos.get(nom, (None, None))
        depense, revenu = sommes.get((nom, "Dépense"), 0), sommes.get((nom, "Revenu"), 0)
        force = forces.get(nom)
        bloc = force or ("epargne" if nature == "Épargne" else "mixte")
        inc, pil, epa = _ventiler(depense, recurrents.get(nom, 0), bloc)
        lignes.append({"categorie": nom, "type": genre, "depense": depense, "revenu": revenu,
                       "recurrent": recurrents.get(nom, 0), "bloc_force": force, "bloc": bloc, "incompressible": inc,
                       "pilotable": pil, "epargne": epa, "total": inc + pil + epa})
    revenus = sum(s for (_, t), s in sommes.items() if t == "Revenu")
    depenses = sum(s for (_, t), s in sommes.items() if t == "Dépense")
    solde = revenus - depenses
    hors_liste_depense = depenses - sum(l["total"] for l in lignes)
    s = {"revenus": revenus, "depenses": depenses, "solde": solde, "tresorerie_mobilisee": max(0, -solde),
         "non_affecte": max(0, solde), "entrees": revenus + max(0, -solde),
         "incompressible": sum(l["incompressible"] for l in lignes),
         "pilotable": sum(l["pilotable"] for l in lignes) + hors_liste_depense,
         "epargne": sum(l["epargne"] for l in lignes), "hors_liste_depense": hors_liste_depense,
         "hors_liste_revenu": revenus - sum(l["revenu"] for l in lignes)}
    s["parts"] = {b: s[b] / depenses if depenses else None for b in ("incompressible", "pilotable", "epargne")}
    return {"categories": lignes, "synthese": s, "sankey": _sankey(lignes, s)}


def _sankey(lignes: list[dict], s: dict) -> dict:
    """Entrées → total des entrées → blocs → catégories. Les `id` séparent une catégorie de même nom qu'un bloc."""
    noeuds: dict[str, dict] = {}
    liens: list[dict] = []

    def lier(source: tuple[str, str, int], cible: tuple[str, str, int], valeur: int) -> None:
        if valeur <= 0:
            return
        for id, nom, colonne in (source, cible):
            noeuds.setdefault(id, {"id": id, "nom": nom, "colonne": colonne})
        liens.append({"source": source[0], "cible": cible[0], "valeur": valeur})

    entrees = ("entrees", "Total des entrées", 1)
    for l in lignes:
        lier((f"src:{l['categorie']}", l["categorie"], 0), entrees, l["revenu"])
    lier(("src:hors_liste", "Revenus hors liste", 0), entrees, s["hors_liste_revenu"])
    lier(("src:tresorerie", "Trésorerie mobilisée", 0), entrees, s["tresorerie_mobilisee"])
    blocs = {b: (f"bloc:{b}", NOMS_DES_BLOCS[b], 2) for b in NOMS_DES_BLOCS}
    for b in ("incompressible", "pilotable", "epargne", "non_affecte"):
        lier(entrees, blocs[b], s[b])
    for b in ("incompressible", "pilotable", "epargne"):
        for l in lignes:
            lier(blocs[b], (f"cat:{l['categorie']}", l["categorie"], 3), l[b])
    lier(blocs["pilotable"], ("cat:hors_liste", "Hors liste", 3), s["hors_liste_depense"])
    return {"noeuds": list(noeuds.values()), "liens": liens}
