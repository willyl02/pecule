"""API de la prévision annuelle : lecture, mode d'un mois, réglage d'un poste, saisie par-dessus."""
from __future__ import annotations

import sqlite3
from datetime import date

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from .. import prevision
from ..personnes import Personne
from .securite import conn, personne

routeur = APIRouter(dependencies=[Depends(personne)])


class Mode(BaseModel):
    annee: int
    mois: int
    mode: str


class Reglage(BaseModel):
    annee: int
    poste: str
    categorie: str = ""
    valeur: int | None = None


class Saisie(Reglage):
    mois: int


@routeur.get("/prevision")
def lire(annee: int, c: sqlite3.Connection = Depends(conn)) -> dict:
    return prevision.calculer(c, annee, date.today())


@routeur.put("/prevision/mode")
def mode(corps: Mode, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)) -> dict:
    return {"saisies_effacees": prevision.regler_mode(c, qui.id, corps.annee, corps.mois, corps.mode)}


@routeur.put("/prevision/reglage")
def reglage(corps: Reglage, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)) -> dict:
    prevision.regler_poste(c, qui.id, corps.annee, corps.poste, corps.categorie, corps.valeur)
    return {"ok": True}


@routeur.put("/prevision/saisie")
def saisie(corps: Saisie, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)) -> dict:
    prevision.saisir(c, qui.id, corps.annee, corps.poste, corps.categorie, corps.mois, corps.valeur,
                     aujourd_hui=date.today())
    return {"ok": True}
