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


class Preparer(BaseModel):
    annee: int


@routeur.post("/prevision/preparer")
def preparer(corps: Preparer, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)) -> dict:
    """Donne à l'année ses propres budgets et montants du mois, copiés de ceux qu'elle reprend."""
    return prevision.preparer(c, qui.id, corps.annee)


@routeur.put("/prevision/saisie")
def saisie(corps: Saisie, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)) -> dict:
    prevision.saisir(c, qui.id, corps.annee, corps.poste, corps.categorie, corps.mois, corps.valeur,
                     aujourd_hui=date.today())
    return {"ok": True}


class EtSi(BaseModel):
    annee: int
    libelle: str
    montant: int
    du: int
    au: int | None = None
    actif: bool = True


@routeur.post("/prevision/et-si")
def creer_et_si(corps: EtSi, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)) -> dict:
    return {"id": prevision.enregistrer_et_si(c, qui.id, id=None, **corps.model_dump())}


@routeur.put("/prevision/et-si/{id}")
def modifier_et_si(id: int, corps: EtSi, c: sqlite3.Connection = Depends(conn),
                   qui: Personne = Depends(personne)) -> dict:
    return {"id": prevision.enregistrer_et_si(c, qui.id, id=id, **corps.model_dump())}


@routeur.delete("/prevision/et-si/{id}")
def supprimer_et_si(id: int, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)) -> dict:
    prevision.supprimer_et_si(c, qui.id, id)
    return {"ok": True}
