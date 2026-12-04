"""API de la page Cartes & PayPal : la vue des cartes de l'année et le relevé PayPal. Une erreur de saisie
(`ValueError`) devient une réponse 400 avec son message."""
from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends

from .. import cartes, paypal
from .securite import conn, personne

routeur = APIRouter(dependencies=[Depends(personne)])


@routeur.get("/cartes")
def lire_cartes(annee: int, c: sqlite3.Connection = Depends(conn)) -> dict:
    return cartes.vue(c, annee)


@routeur.get("/paypal")
def lire_paypal(annee: int, nature: str = "", c: sqlite3.Connection = Depends(conn)) -> dict:
    """Une nature vide veut dire « toutes »."""
    return paypal.lister(c, annee, nature or None)
