"""API du tableau de bord : indicateurs, douze mois, rapprochement et projection du mois en cours."""
from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from .. import tableau_de_bord as T
from ..personnes import Personne
from .securite import conn, personne

routeur = APIRouter(dependencies=[Depends(personne)])


class Rapprochement(BaseModel):
    compte: str
    solde_depart: int = 0
    solde_releve: int | None = None


def projection_du_mois(c: sqlite3.Connection, compte: str | None) -> dict | None:
    """Remplacée par la projection jour par jour (projection.py)."""
    return None


@routeur.get("/tableau-de-bord")
def tableau_de_bord(annee: int, c: sqlite3.Connection = Depends(conn)) -> dict:
    compte = T.compte_suivi(c)
    return {"compte": compte, "comptes": [r[0] for r in c.execute("SELECT nom FROM comptes ORDER BY ordre, id")],
            "indicateurs": T.indicateurs(c, annee), "douze_mois": T.douze_mois(c, annee, compte),
            "rapprochement": T.rapprochement(c, compte), "projection": projection_du_mois(c, compte)}


@routeur.put("/rapprochement")
def rapprochement(corps: Rapprochement, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)):
    T.enregistrer_rapprochement(c, qui.id, corps.compte, corps.solde_depart, corps.solde_releve)
    return T.rapprochement(c, corps.compte)
