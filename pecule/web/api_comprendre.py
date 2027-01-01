"""API des pages Comprendre : Analyse, Tendances, Explorateur, Budget, Graphiques. Une erreur de saisie
(`ValueError`) devient une réponse 400 avec son message."""
from __future__ import annotations

import sqlite3
from datetime import date

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from .. import analyse, budget, comparer, explorateur, frise, graphiques, tendances
from ..personnes import Personne
from .securite import conn, personne

routeur = APIRouter(dependencies=[Depends(personne)])


@routeur.get("/analyse")
def lire_analyse(annee: int, type: str = "Dépense", c: sqlite3.Connection = Depends(conn)) -> dict:
    return {"types": list(analyse.TYPES), "croise": analyse.croise(c, annee, type),
            "sous_categories": analyse.sous_categories(c, annee, type)}


@routeur.get("/analyse/categorie")
def lire_detail(annee: int, categorie: str, type: str = "Dépense", c: sqlite3.Connection = Depends(conn)) -> dict:
    return analyse.detail_categorie(c, annee, type, categorie)


@routeur.get("/comparer")
def lire_comparaison(du: str | None = None, au: str | None = None, avec: str = "avant", avec_du: str | None = None,
                     avec_au: str | None = None, type: str = "Dépense", entier: bool = False,
                     c: sqlite3.Connection = Depends(conn)) -> dict:
    """Deux périodes (AAAA-MM-JJ, bornes comprises) ; `avec` : avant, an-dernier, moyenne-3, moyenne-6, moyenne-12, dates."""
    return comparer.calculer(c, date.today(), du=du, au=au, avec=avec, avec_du=avec_du, avec_au=avec_au, genre=type,
                             entier=entier)


@routeur.get("/depenses-cumulees")
def lire_cumul(mois: str | None = None, courantes: bool = False, c: sqlite3.Connection = Depends(conn)) -> dict:
    return comparer.cumul(c, date.today(), mois=mois, courantes=courantes)


@routeur.get("/frise")
def lire_frise(mois: str | None = None, c: sqlite3.Connection = Depends(conn)) -> dict | None:
    return frise.calculer(c, date.today(), mois=mois)


@routeur.get("/tendances")
def lire_tendances(annee: int, c: sqlite3.Connection = Depends(conn)) -> dict:
    return {"pareto": tendances.pareto(c, annee), "moyenne_mobile": tendances.moyenne_mobile(c, annee, date.today()),
            "cinquante_trente_vingt": tendances.cinquante_trente_vingt(c, annee)}


@routeur.get("/explorateur")
def lire_explorateur(annee: int, periode: str = "Année entière", type: str = "", categorie: str = "",
                     sous_categorie: str = "", compte: str = "", hors_budget: bool = False,
                     c: sqlite3.Connection = Depends(conn)) -> dict:
    """Un filtre vide veut dire « tous » ou « toutes »."""
    s = explorateur.Selection(annee, periode or "Année entière", type or "Tous", categorie or None,
                              sous_categorie or None, compte or None, hors_budget)
    return {"periodes": list(explorateur.PERIODES), "resultat": explorateur.explorer(c, s)}


@routeur.get("/budget")
def lire_budget(annee: int, c: sqlite3.Connection = Depends(conn)) -> dict:
    return {**budget.flux(c, annee), "blocs": list(budget.BLOCS)}


class BlocForce(BaseModel):
    categorie: str
    bloc: str | None = None


@routeur.put("/budget/blocs")
def regler_bloc(corps: BlocForce, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)) -> dict:
    budget.regler_bloc(c, qui.id, corps.categorie, corps.bloc)
    return {"ok": True}


@routeur.get("/graphiques")
def lire_graphiques(annee: int, c: sqlite3.Connection = Depends(conn)) -> dict:
    return graphiques.vues(c, annee)
