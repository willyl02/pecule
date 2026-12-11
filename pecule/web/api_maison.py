"""API des pages Eau et Électricité : la vue d'un compteur, ses réglages, ses factures reçues (centimes). Une erreur
de saisie (`ValueError`) devient une réponse 400 avec son message ; un compteur inconnu, une 404."""
from __future__ import annotations

import sqlite3
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from .. import compteurs
from ..personnes import Personne
from .securite import conn, personne

routeur = APIRouter(dependencies=[Depends(personne)])


class Reglages(BaseModel):
    derive_prix: float = 0
    derive_volume: float = 0
    mensualite: int | None = None
    categorie: str | None = None
    sous_categorie: str | None = None


class Facture(BaseModel):
    date_facture: str
    fin: str
    index_fin: int
    debut: str | None = None
    index_depart: int | None = None
    index_fin_2: int | None = None
    index_depart_2: int | None = None
    montants: dict[str, int | None] = {}
    total_facture: int | None = None
    mensualite: int | None = None
    reglees: int | None = None
    exceptionnelle: bool = False
    commentaire: str = ""
    depuis_pdf: bool = False


def _compteur(compteur: str) -> str:
    if compteur not in compteurs.REGLAGES:
        raise HTTPException(404, "Compteur inconnu.")
    return compteur


@routeur.get("/maison/{compteur}")
def lire(compteur: str, c: sqlite3.Connection = Depends(conn)) -> dict:
    couples = [dict(r) for r in c.execute(
        "SELECT c.nom AS categorie, s.nom AS sous_categorie FROM sous_categories s JOIN categories c"
        " ON c.id = s.categorie_id WHERE c.type <> 'Revenu' ORDER BY c.ordre, c.id, s.ordre, s.id")]
    return {**compteurs.vue(c, _compteur(compteur), date.today()), "sous_categories": couples}


@routeur.put("/maison/{compteur}/reglages")
def regler(compteur: str, corps: Reglages, c: sqlite3.Connection = Depends(conn),
           qui: Personne = Depends(personne)) -> dict:
    compteurs.regler(c, qui.id, _compteur(compteur), **corps.model_dump())
    return {"ok": True}


@routeur.post("/maison/{compteur}/factures")
def creer_facture(compteur: str, corps: Facture, c: sqlite3.Connection = Depends(conn),
                  qui: Personne = Depends(personne)) -> dict:
    return {"id": compteurs.enregistrer_facture(c, qui.id, _compteur(compteur), id=None, **corps.model_dump())}


@routeur.put("/maison/{compteur}/factures/{id}")
def modifier_facture(compteur: str, id: int, corps: Facture, c: sqlite3.Connection = Depends(conn),
                     qui: Personne = Depends(personne)) -> dict:
    return {"id": compteurs.enregistrer_facture(c, qui.id, _compteur(compteur), id=id, **corps.model_dump())}


@routeur.delete("/maison/{compteur}/factures/{id}")
def supprimer_facture(compteur: str, id: int, c: sqlite3.Connection = Depends(conn),
                      qui: Personne = Depends(personne)) -> dict:
    compteurs.supprimer_facture(c, qui.id, _compteur(compteur), id)
    return {"ok": True}
