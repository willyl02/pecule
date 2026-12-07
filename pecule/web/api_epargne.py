"""API de la page Épargne : le calcul de l'année, les livrets et leurs soldes (centimes). Une erreur de saisie
(`ValueError`) devient une réponse 400 avec son message."""
from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from .. import epargne
from ..personnes import Personne
from .securite import conn, personne

routeur = APIRouter(dependencies=[Depends(personne)])


class Livret(BaseModel):
    titulaire: str
    categorie: str
    sous_categorie: str
    type: str | None = None
    taux: float | None = None
    nom: str | None = None
    plafond: int | None = None
    nouvelle_sous_categorie: bool = False


class Soldes(BaseModel):
    annee: int
    solde_debut: int | None = None
    solde_releve: int | None = None


@routeur.get("/epargne")
def lire_epargne(annee: int, c: sqlite3.Connection = Depends(conn)) -> dict:
    couples = [{"categorie": r["categorie"], "sous_categorie": r["sous_categorie"]} for r in c.execute(
        "SELECT c.nom AS categorie, s.nom AS sous_categorie FROM sous_categories s JOIN categories c"
        " ON c.id = s.categorie_id WHERE c.nature = 'Épargne' ORDER BY c.ordre, c.id, s.ordre, s.id")]
    titulaires = {r[0] for r in c.execute("SELECT nom FROM personnes UNION SELECT titulaire FROM livrets")}
    categories = [r["nom"] for r in c.execute("SELECT nom FROM categories WHERE nature = 'Épargne' ORDER BY ordre, id")]
    return {**epargne.calculer(c, annee), "sous_categories_epargne": couples, "categories_epargne": categories,
            "types": list(epargne.TYPES), "plafonds_usuels": epargne.PLAFONDS_USUELS,
            "titulaires_connus": sorted(titulaires, key=str.casefold)}


@routeur.post("/livrets")
def creer_livret(corps: Livret, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)) -> dict:
    return {"id": epargne.enregistrer_livret(c, qui.id, id=None, **corps.model_dump())}


@routeur.put("/livrets/{id}")
def modifier_livret(id: int, corps: Livret, c: sqlite3.Connection = Depends(conn),
                    qui: Personne = Depends(personne)) -> dict:
    return {"id": epargne.enregistrer_livret(c, qui.id, id=id, **corps.model_dump())}


@routeur.delete("/livrets/{id}")
def supprimer_livret(id: int, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)) -> dict:
    epargne.supprimer_livret(c, qui.id, id)
    return {"ok": True}


@routeur.put("/livrets/{id}/soldes")
def regler_soldes(id: int, corps: Soldes, c: sqlite3.Connection = Depends(conn),
                  qui: Personne = Depends(personne)) -> dict:
    epargne.regler_soldes(c, qui.id, id, corps.annee, solde_debut=corps.solde_debut, solde_releve=corps.solde_releve)
    return {"ok": True}


class SoldeADate(BaseModel):
    date: str
    solde: int | None = None


@routeur.put("/livrets/{id}/solde-a-date")
def regler_solde_a_date(id: int, corps: SoldeADate, c: sqlite3.Connection = Depends(conn),
                        qui: Personne = Depends(personne)) -> dict:
    epargne.regler_solde_a_date(c, qui.id, id, date=corps.date, solde=corps.solde)
    return {"ok": True}
