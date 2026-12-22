"""API des budgets du mois en direct, de la cagnotte des dépenses prévues et de « Que faire de cette prime ? »."""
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
    versement: StrictInt | None = None


class ModeCagnotte(BaseModel):
    mode: str


class DepenseCagnotte(BaseModel):
    libelle: str
    montant: StrictInt
    mois: StrictInt
    annee: StrictInt | None = None


@routeur.put("/cagnotte/mode")
def choisir_le_mode(corps: ModeCagnotte, c: sqlite3.Connection = Depends(conn), _: Personne = Depends(personne)) -> dict:
    cagnotte.choisir_mode(c, corps.mode)
    return {"ok": True}


@routeur.post("/cagnotte/depenses")
def ajouter_une_depense(corps: DepenseCagnotte, c: sqlite3.Connection = Depends(conn),
                        qui: Personne = Depends(personne)) -> dict:
    return {"id": cagnotte.ajouter_depense(c, qui.id, **corps.model_dump())}


@routeur.put("/cagnotte/depenses/{id}")
def modifier_une_depense(id: int, corps: DepenseCagnotte, c: sqlite3.Connection = Depends(conn),
                         qui: Personne = Depends(personne)) -> dict:
    cagnotte.modifier_depense(c, qui.id, id, **corps.model_dump())
    return {"ok": True}


@routeur.post("/cagnotte/depenses/{id}/payee")
def payer_une_depense(id: int, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)) -> dict:
    cagnotte.payer_depense(c, qui.id, id, date.today())
    return {"ok": True}


@routeur.delete("/cagnotte/depenses/{id}")
def supprimer_une_depense(id: int, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)) -> dict:
    cagnotte.supprimer_depense(c, qui.id, id)
    return {"ok": True}


@routeur.put("/cagnotte")
def regler_cagnotte(corps: Cagnotte, c: sqlite3.Connection = Depends(conn),
                    qui: Personne = Depends(personne)) -> dict:
    cagnotte.regler(c, qui.id, livret_id=corps.livret_id, montant=corps.montant,
                    versement=corps.versement)
    return {"ok": True}


@routeur.get("/prime")
def que_faire_de_la_prime(montant: int, mois: str | None = None, c: sqlite3.Connection = Depends(conn)) -> dict:
    return prime.comparer(c, montant, date.today(), mois)
