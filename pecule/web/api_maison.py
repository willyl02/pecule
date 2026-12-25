"""API des pages Eau et Électricité : la vue d'un compteur, ses réglages, ses factures reçues (centimes). Une erreur
de saisie (`ValueError`) devient une réponse 400 avec son message ; un compteur inconnu, une 404."""
from __future__ import annotations

import sqlite3
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from .. import compteurs, echeanciers
from ..db import transaction
from ..personnes import Personne
from .securite import conn, personne

routeur = APIRouter(dependencies=[Depends(personne)])


class Reglages(BaseModel):
    derive_prix: float = 0
    derive_volume: float = 0
    mensualite: int | None = None
    categorie: str | None = None
    sous_categorie: str | None = None


class EcheancierLu(BaseModel):
    """L'échéancier d'une facture, à poser sur une charge (None : une charge à créer)."""
    charge_id: int | None = None
    pauses: list[int] = []
    echeances: list[dict]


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
    echeancier: EcheancierLu | None = None


def _compteur(compteur: str) -> str:
    if compteur not in compteurs.REGLAGES:
        raise HTTPException(404, "Compteur inconnu.")
    return compteur


def _enregistrer(c: sqlite3.Connection, qui: Personne, compteur: str, id: int | None, corps: Facture) -> dict:
    """La facture et, s'il est demandé, son échéancier : les deux, ou rien."""
    with transaction(c):
        id = compteurs.enregistrer_facture(c, qui.id, compteur, id=id, **corps.model_dump(exclude={"echeancier"}))
        if corps.echeancier:
            _poser(c, qui, compteur, corps.echeancier)
    return {"id": id}


def _poser(c: sqlite3.Connection, qui: Personne, compteur: str, lu: EcheancierLu) -> int:
    with transaction(c):
        fiche = compteurs.lire_compteur(c, compteur)
        charge = echeanciers.appliquer(c, qui.id, **lu.model_dump(), libelle=fiche["reglage"].nom,
                                       categorie=fiche["categorie"] or "", sous_categorie=fiche["sous_categorie"] or "")
        montant = c.execute("SELECT montant FROM charges WHERE id = ?", (charge,)).fetchone()[0]
        compteurs.poser_mensualite(c, qui.id, compteur, montant)
    return charge


@routeur.post("/maison/{compteur}/echeancier")
def poser_echeancier(compteur: str, corps: EcheancierLu, c: sqlite3.Connection = Depends(conn),
                     qui: Personne = Depends(personne)) -> dict:
    """Un échéancier saisi à la main (reçu à part de la facture)."""
    return {"charge_id": _poser(c, qui, _compteur(compteur), corps)}


@routeur.get("/maison/{compteur}")
def lire(compteur: str, c: sqlite3.Connection = Depends(conn)) -> dict:
    couples = [dict(r) for r in c.execute(
        "SELECT c.nom AS categorie, s.nom AS sous_categorie FROM sous_categories s JOIN categories c"
        " ON c.id = s.categorie_id WHERE c.type <> 'Revenu' ORDER BY c.ordre, c.id, s.ordre, s.id")]
    vue = compteurs.vue(c, _compteur(compteur), date.today())
    fiche = vue["compteur"]
    return {**vue, "sous_categories": couples, "charges": echeanciers.charges_possibles(
        c, fiche["nom"], fiche["categorie"], fiche["sous_categorie"])}


@routeur.put("/maison/{compteur}/reglages")
def regler(compteur: str, corps: Reglages, c: sqlite3.Connection = Depends(conn),
           qui: Personne = Depends(personne)) -> dict:
    compteurs.regler(c, qui.id, _compteur(compteur), **corps.model_dump())
    return {"ok": True}


@routeur.post("/maison/{compteur}/factures")
def creer_facture(compteur: str, corps: Facture, c: sqlite3.Connection = Depends(conn),
                  qui: Personne = Depends(personne)) -> dict:
    return _enregistrer(c, qui, _compteur(compteur), None, corps)


@routeur.put("/maison/{compteur}/factures/{id}")
def modifier_facture(compteur: str, id: int, corps: Facture, c: sqlite3.Connection = Depends(conn),
                     qui: Personne = Depends(personne)) -> dict:
    return _enregistrer(c, qui, _compteur(compteur), id, corps)


@routeur.delete("/maison/{compteur}/factures/{id}")
def supprimer_facture(compteur: str, id: int, c: sqlite3.Connection = Depends(conn),
                      qui: Personne = Depends(personne)) -> dict:
    compteurs.supprimer_facture(c, qui.id, _compteur(compteur), id)
    return {"ok": True}
