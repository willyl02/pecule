"""API de la page Crédits (0.11.0) : le calcul de tous les crédits, leur saisie, l'import d'un fichier et le
raccord au journal. Montants en centimes, taux en fraction. Une erreur de saisie (`ValueError`) devient une
réponse 400 avec son message."""
from __future__ import annotations

import sqlite3
from datetime import date

from fastapi import APIRouter, Body, Depends, Query
from pydantic import BaseModel

from .. import credits
from ..personnes import Personne
from .securite import conn, personne

routeur = APIRouter(dependencies=[Depends(personne)])


class Credit(BaseModel):
    nom: str
    famille: str
    parent_id: int | None = None
    preteur: str | None = None
    reference: str | None = None
    titulaires: str | None = None
    rubrique: str | None = None
    capital_emprunte: int | None = None
    restant_du: int | None = None
    restant_au: str | None = None
    plafond: int | None = None
    taux: float | None = None
    taeg: float | None = None
    mensualite: int | None = None
    jour: int | None = None
    prochaine_date: str | None = None
    prochain_montant: int | None = None
    debut: str | None = None
    fin: str | None = None
    duree_mois: int | None = None
    assurance: bool | None = None
    compte: str | None = None
    libelle_bancaire: str | None = None
    details: list[list[str]] | None = None


class Libelle(BaseModel):
    libelle_bancaire: str


class Anticipe(BaseModel):
    date: str
    montant: int
    effet: str = "duree"
    surveiller: bool = True


@routeur.get("/credits")
def lire_credits(c: sqlite3.Connection = Depends(conn)) -> dict:
    return credits.calculer(c, date.today())


@routeur.get("/credits/suivi")
def credits_a_suivre(c: sqlite3.Connection = Depends(conn)) -> list[dict]:
    """Pour la page Charges : les crédits soldés, presque soldés, ou sans charge qui les paie."""
    return credits.a_suivre(c, date.today())


@routeur.post("/credits")
def creer_credit(corps: Credit, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)) -> dict:
    return {"id": credits.enregistrer(c, qui.id, id=None, **corps.model_dump())}


@routeur.put("/credits/{id}")
def modifier_credit(id: int, corps: Credit, c: sqlite3.Connection = Depends(conn),
                    qui: Personne = Depends(personne)) -> dict:
    return {"id": credits.enregistrer(c, qui.id, id=id, **corps.model_dump())}


@routeur.post("/credits/{id}/libelle")
def raccorder_credit(id: int, corps: Libelle, c: sqlite3.Connection = Depends(conn),
                     qui: Personne = Depends(personne)) -> dict:
    credits.regler_libelle(c, qui.id, id, corps.libelle_bancaire)
    return {"ok": True}


class Utilisation(BaseModel):
    date: str
    montant: int
    mensualite: int | None = None
    duree_mois: int | None = None
    nom: str | None = None
    charges: bool = True


@routeur.post("/credits/{id}/reserve")
def utiliser_reserve(id: int, corps: Utilisation, c: sqlite3.Connection = Depends(conn),
                     qui: Personne = Depends(personne)) -> dict:
    """« J'utilise ma réserve » : date, montant, la mensualité choisie ou une durée (mois) ; `charges` met à jour la
    charge qui paie la réserve."""
    champs = corps.model_dump()
    charges = champs.pop("charges")
    if not champs["nom"]:
        champs.pop("nom")
    return credits.utiliser_reserve(c, qui.id, id, charges=charges, **champs)


@routeur.delete("/credits/tirages/{id}")
def supprimer_tirage(id: int, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)) -> dict:
    credits.supprimer_tirage(c, qui.id, id)
    return {"ok": True}


@routeur.get("/credits/{id}/simulation")
def simuler_anticipe(id: int, montant: int, date_: str | None = Query(None, alias="date"),
                     c: sqlite3.Connection = Depends(conn)) -> dict:
    """« Et si je remboursais en avance ? » : rien n'est enregistré."""
    return credits.simuler_anticipe(c, id, montant=montant, date=date_, aujourdhui=date.today())


@routeur.post("/credits/{id}/anticipes")
def ajouter_anticipe(id: int, corps: Anticipe, c: sqlite3.Connection = Depends(conn),
                     qui: Personne = Depends(personne)) -> dict:
    """Un remboursement anticipé : date, montant (centimes), effet (duree, mensualite, solde ou solde_apres), surveiller
    au journal."""
    return {"id": credits.ajouter_anticipe(c, qui.id, id, **corps.model_dump())}


class Effet(BaseModel):
    effet: str


@routeur.put("/credits/anticipes/{id}")
def regler_effet_anticipe(id: int, corps: Effet, c: sqlite3.Connection = Depends(conn),
                          qui: Personne = Depends(personne)) -> dict:
    """Ce que fait un anticipé déjà noté : duree, mensualite, solde, solde_apres (après un dernier prélèvement)."""
    credits.regler_effet_anticipe(c, qui.id, id, corps.effet)
    return {"ok": True}


@routeur.delete("/credits/anticipes/{id}")
def supprimer_anticipe(id: int, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)) -> dict:
    credits.supprimer_anticipe(c, qui.id, id)
    return {"ok": True}


@routeur.delete("/credits/{id}")
def supprimer_credit(id: int, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)) -> dict:
    credits.supprimer(c, qui.id, id)
    return {"ok": True}


@routeur.post("/credits/importer")
def importer_credits(donnees: dict | list = Body(...), c: sqlite3.Connection = Depends(conn),
                     qui: Personne = Depends(personne)) -> dict:
    return credits.importer(c, qui.id, donnees)
