"""API du bilan du mois (spec lot 6 § 6.5). Lecture, et la suppression de l'analyse : aucune route n'écrit une
analyse, seul Claude l'écrit (outil `enregistrer_analyse` du connecteur)."""
from __future__ import annotations

import sqlite3
from datetime import date

from fastapi import APIRouter, Depends

from .. import bilan, bilan_annuel
from ..personnes import Personne
from .securite import conn, personne

routeur = APIRouter(dependencies=[Depends(personne)])


@routeur.get("/bilan")
def lire_bilan(mois: str | None = None, c: sqlite3.Connection = Depends(conn)) -> dict:
    """Le bilan du mois demandé, sinon du dernier mois complet ; sans opération, rien à montrer."""
    mois = mois or bilan.mois_par_defaut(c)
    if mois is None:
        return {"mois": None, "disponibles": []}
    return bilan.calculer(c, mois)


@routeur.get("/bilan-annuel")
def lire_bilan_annuel(annee: int, c: sqlite3.Connection = Depends(conn)) -> dict:
    return bilan_annuel.calculer(c, annee, date.today())


@routeur.delete("/bilan/{mois}/analyse")
def supprimer_analyse(mois: str, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)) -> dict:
    bilan.supprimer_analyse(c, qui.id, mois)
    return {"ok": True}
