"""API du journal : opérations filtrées et paginées, édition, pointage, saisie, état (dernière date, années)."""
from __future__ import annotations

import sqlite3
from typing import Any

from fastapi import APIRouter, Body, Depends, Query
from pydantic import BaseModel

from .. import journal as J
from ..personnes import Personne
from .securite import conn, personne

routeur = APIRouter(dependencies=[Depends(personne)])


class Pointage(BaseModel):
    ids: list[int]
    pointee: bool


def _filtre(annee: int | None = None, mois: int | None = Query(None, ge=1, le=12), texte: str | None = None,
               type: str | None = None, categorie: str | None = None, sous_categorie: str | None = None,
               compte: str | None = None, pointee: bool | None = None, budget: bool | None = None,
               a_classer: bool | None = None, du: str | None = None, au: str | None = None) -> J.Filtre:
    return J.Filtre(annee=annee, mois=mois, texte=texte, type=type, categorie=categorie,
                    sous_categorie=sous_categorie, compte=compte, pointee=pointee, budget=budget, a_classer=a_classer,
                    du=du, au=au)


@routeur.get("/operations")
def operations(filtre: J.Filtre = Depends(_filtre), page: int = Query(1, ge=1), par_page: int = Query(50, ge=1, le=500),
               tri: str = "date_desc", c: sqlite3.Connection = Depends(conn)) -> dict:
    return J.lister(c, filtre, page=page, par_page=par_page, tri=tri)


@routeur.post("/operations")
def ajouter(corps: dict[str, Any] = Body(...), c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)):
    return {"id": J.ajouter(c, qui.id, corps)}


@routeur.post("/operations/pointer")
def pointer(corps: Pointage, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)):
    return {"lignes": J.pointer(c, qui.id, corps.ids, corps.pointee)}


@routeur.post("/operations/tout-pointer")
def tout_pointer(filtre: J.Filtre = Depends(_filtre), c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)):
    return {"lignes": J.tout_pointer(c, qui.id, filtre)}


@routeur.patch("/operations/{op_id}")
def modifier(op_id: int, corps: dict[str, Any] = Body(...), c: sqlite3.Connection = Depends(conn),
             qui: Personne = Depends(personne)) -> dict:
    return J.modifier(c, qui.id, op_id, corps)


@routeur.get("/operations/{op_id}/partage")
def parts(op_id: int, c: sqlite3.Connection = Depends(conn)) -> dict:
    return {"parts": J.parts(c, op_id)}


class Partage(BaseModel):
    parts: list[dict[str, Any]]


@routeur.put("/operations/{op_id}/partage")
def partager(op_id: int, corps: Partage, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)):
    return {"parts": J.partager(c, qui.id, op_id, corps.parts)}


@routeur.delete("/operations/{op_id}/partage")
def annuler_partage(op_id: int, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)):
    return J.annuler_partage(c, qui.id, op_id)


@routeur.delete("/operations/{op_id}")
def supprimer(op_id: int, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)):
    J.supprimer(c, qui.id, op_id)
    return {"ok": True}


@routeur.get("/journal/etat")
def etat(c: sqlite3.Connection = Depends(conn)) -> dict:
    return {"derniere_date": J.derniere_date(c), "annees": J.annees(c)}
