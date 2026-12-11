"""API des tuiles libres du Tableau de bord (spec lot 9 § 6.4) : ce qu'on peut suivre, une série, un chiffre."""
from __future__ import annotations

import sqlite3
from datetime import date

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from .. import series, tuiles
from .securite import conn, personne

routeur = APIRouter(dependencies=[Depends(personne)])


class SerieDemandee(BaseModel):
    elements: list
    regroupement: str = "mois"
    periode: str = "annee"
    annee: int


class ChiffreDemande(BaseModel):
    element: object = None
    periode: str = "mois"


@routeur.get("/tuiles/elements")
def elements(c: sqlite3.Connection = Depends(conn)) -> dict:
    return series.disponibles(c)


@routeur.post("/tuiles/serie")
def serie(corps: SerieDemandee, c: sqlite3.Connection = Depends(conn)) -> dict:
    if not 1 <= len(corps.elements) <= tuiles.MAX_ELEMENTS:
        raise ValueError(f"Courbe ou barres : de 1 à {tuiles.MAX_ELEMENTS} éléments.")
    elements = [tuiles.valider_element(e) for e in corps.elements]
    return series.serie(c, elements, corps.regroupement, corps.periode, corps.annee, date.today())


@routeur.post("/tuiles/chiffre")
def chiffre(corps: ChiffreDemande, c: sqlite3.Connection = Depends(conn)) -> dict:
    return series.chiffre(c, tuiles.valider_element(corps.element), corps.periode, date.today())
