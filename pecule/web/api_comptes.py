"""API de la page Comptes (hors livrets) et des virements de compte à compte (montants en centimes)."""
from __future__ import annotations

import sqlite3
from datetime import date

from fastapi import APIRouter, Depends
from pydantic import BaseModel, StrictInt

from .. import banque, mes_comptes, virements
from ..personnes import Personne
from .securite import conn, personne

routeur = APIRouter(dependencies=[Depends(personne)])


@routeur.get("/mes-comptes")
def vue(c: sqlite3.Connection = Depends(conn)) -> dict:
    return {**mes_comptes.vue(c, date.today()), "banque": banque.apercu(c)}


@routeur.get("/mes-comptes/liste")
def liste(c: sqlite3.Connection = Depends(conn)) -> list[dict]:
    """Pour le bandeau latéral : une entrée par compte sous « Comptes »."""
    return [{"id": x["id"], "nom": x["nom"]} for x in mes_comptes.lister(c)]


@routeur.get("/mes-comptes/{id}")
def tableau(id: int, c: sqlite3.Connection = Depends(conn)) -> dict:
    return {**mes_comptes.tableau(c, id, date.today()), "banque": banque.apercu(c, id)}


class Solde(BaseModel):
    date: str
    solde: StrictInt


@routeur.put("/mes-comptes/{id}/solde")
def regler_solde(id: int, corps: Solde, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)) -> dict:
    mes_comptes.regler_solde(c, qui.id, id, date=corps.date, solde=corps.solde)
    return {"ok": True}


class Virement(BaseModel):
    de: str
    vers: str
    montant: StrictInt
    date: str
    note: str = ""


class Ligne(BaseModel):
    cote: str
    operation_id: StrictInt


@routeur.get("/virements")
def lister(c: sqlite3.Connection = Depends(conn)) -> list[dict]:
    virements.rapprocher(c)
    return virements.lister(c)


@routeur.post("/virements")
def ajouter(corps: Virement, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)) -> dict:
    return {"id": virements.ajouter(c, qui.id, **corps.model_dump())}


@routeur.delete("/virements/{id}")
def supprimer(id: int, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)) -> dict:
    virements.supprimer(c, qui.id, id)
    return {"ok": True}


@routeur.post("/virements/{id}/operation")
def relier(id: int, corps: Ligne, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)) -> dict:
    virements.relier(c, qui.id, id, corps.cote, corps.operation_id)
    return {"ok": True}


@routeur.put("/virements/{id}/ecarts/{operation_id}")
def ecarter(id: int, operation_id: int, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)) -> dict:
    virements.ecarter(c, qui.id, id, operation_id)
    return {"ok": True}


@routeur.delete("/virements/{id}/ecarts/{operation_id}")
def reproposer(id: int, operation_id: int, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)) -> dict:
    virements.reproposer(c, qui.id, id, operation_id)
    return {"ok": True}


@routeur.delete("/virements/{id}/operation/{cote}")
def detacher(id: int, cote: str, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)) -> dict:
    virements.detacher(c, qui.id, id, cote)
    return {"ok": True}
