"""API des budgets du mois en direct, de la cagnotte des charges annuelles et de « Que faire de cette prime ? »."""
from __future__ import annotations

import sqlite3
from datetime import date

from fastapi import APIRouter, Depends
from pydantic import BaseModel, StrictInt

from .. import budgets_en_direct, cagnotte, prime
from ..personnes import Personne
from .api_tableau_de_bord import _mois
from .securite import conn, personne

routeur = APIRouter(dependencies=[Depends(personne)])


@routeur.get("/budgets-du-mois")
def budgets_du_mois(mois: str | None = None, c: sqlite3.Connection = Depends(conn)) -> dict:
    return budgets_en_direct.calculer(c, date.today(), _mois(mois) if mois else None)


@routeur.get("/cagnotte")
def lire_cagnotte(c: sqlite3.Connection = Depends(conn)) -> dict:
    return cagnotte.calculer(c, date.today())


class Cagnotte(BaseModel):
    livret_id: StrictInt | None = None
    montant: StrictInt = 0


@routeur.put("/cagnotte")
def regler_cagnotte(corps: Cagnotte, c: sqlite3.Connection = Depends(conn),
                    qui: Personne = Depends(personne)) -> dict:
    cagnotte.regler(c, qui.id, livret_id=corps.livret_id, montant=corps.montant)
    return {"ok": True}


@routeur.get("/prime")
def que_faire_de_la_prime(montant: int, mois: str | None = None, c: sqlite3.Connection = Depends(conn)) -> dict:
    return prime.comparer(c, montant, date.today(), mois)
