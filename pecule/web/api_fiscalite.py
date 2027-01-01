"""API de la page Impôts (#/fiscalite) : taxe foncière, années du service déchets, avis d'impôt sur le revenu (centimes). Les
hypothèses de la simulation passent par l'API des hypothèses. Une erreur de saisie (`ValueError`) devient une
réponse 400 avec son message."""
from __future__ import annotations

import sqlite3
from datetime import date
from typing import Any

from fastapi import APIRouter, Body, Depends
from pydantic import BaseModel

from .. import fiscalite, impot
from ..personnes import Personne
from .securite import conn, personne

routeur = APIRouter(dependencies=[Depends(personne)])


class TaxeFonciere(BaseModel):
    base: int | None = None
    taux: dict[str, float | None] = {}
    avis: int | None = None
    depuis_pdf: bool = False


class Dechets(BaseModel):
    tarif: int | None = None
    abonnement: int | None = None
    regularisation: int | None = None
    levees: int | None = None
    depuis_pdf: bool = False


@routeur.get("/fiscalite/taxe-fonciere")
def lire_taxe_fonciere(c: sqlite3.Connection = Depends(conn)) -> dict:
    return fiscalite.taxe_fonciere(c, date.today())


@routeur.put("/fiscalite/taxe-fonciere/{annee}")
def saisir_taxe_fonciere(annee: int, corps: TaxeFonciere, c: sqlite3.Connection = Depends(conn),
                         qui: Personne = Depends(personne)) -> dict:
    fiscalite.enregistrer_taxe_fonciere(c, qui.id, annee=annee, **corps.model_dump())
    return {"ok": True}


@routeur.delete("/fiscalite/taxe-fonciere/{annee}")
def supprimer_taxe_fonciere(annee: int, c: sqlite3.Connection = Depends(conn),
                            qui: Personne = Depends(personne)) -> dict:
    fiscalite.supprimer_taxe_fonciere(c, qui.id, annee)
    return {"ok": True}


@routeur.get("/fiscalite/locale")
def lire_locale(c: sqlite3.Connection = Depends(conn)) -> dict:
    hypotheses = {r["cle"]: r for r in c.execute("SELECT cle, libelle, valeur FROM hypotheses")}
    return {**fiscalite.fiscalite_locale(c, date.today()),
            "hypotheses": {cle: {"libelle": hypotheses[cle]["libelle"] if cle in hypotheses else libelle,
                                 "valeur": hypotheses[cle]["valeur"] if cle in hypotheses else None}
                           for cle, libelle in fiscalite.HYPOTHESES_DECHETS.items()}}


@routeur.put("/fiscalite/dechets/{annee}")
def saisir_dechets(annee: int, corps: Dechets, c: sqlite3.Connection = Depends(conn),
                   qui: Personne = Depends(personne)) -> dict:
    fiscalite.enregistrer_dechets(c, qui.id, annee=annee, **corps.model_dump())
    return {"ok": True}


@routeur.delete("/fiscalite/dechets/{annee}")
def supprimer_dechets(annee: int, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)) -> dict:
    fiscalite.supprimer_dechets(c, qui.id, annee)
    return {"ok": True}


@routeur.get("/fiscalite/impot")
def lire_impot(c: sqlite3.Connection = Depends(conn)) -> dict:
    return impot.calculer(c)


@routeur.put("/fiscalite/impot/{annee}")
def saisir_impot(annee: int, corps: dict[str, Any] = Body(...), c: sqlite3.Connection = Depends(conn),
                 qui: Personne = Depends(personne)) -> dict:
    depuis_pdf = corps.pop("depuis_pdf", False) is True
    impot.enregistrer_avis(c, qui.id, annee=annee, depuis_pdf=depuis_pdf, **corps)
    return {"ok": True}


@routeur.delete("/fiscalite/impot/{annee}")
def supprimer_impot(annee: int, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)) -> dict:
    impot.supprimer_avis(c, qui.id, annee)
    return {"ok": True}
