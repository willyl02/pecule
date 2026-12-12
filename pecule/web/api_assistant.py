"""API de Claude dans Pécule : la messagerie de chaque personne, le modèle, la fréquence de l'analyse du bilan et la
clé d'API (rangée hors de la base ; l'écran n'en voit que la fin, et ne la change que depuis le PC)."""
from __future__ import annotations

import sqlite3
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from .. import assistant, claude_desktop
from ..personnes import Personne
from .securite import conn, personne

routeur = APIRouter(dependencies=[Depends(personne)])


class Question(BaseModel):
    texte: str


class Cle(BaseModel):
    cle: str


class Reglages(BaseModel):
    modele: str | None = None
    mode: Literal["jamais", "import", "mois"] | None = None
    jour: int | None = Field(default=None, ge=1, le=28)


class Analyse(BaseModel):
    mois: str | None = None


def _etat(c: sqlite3.Connection, request: Request, qui: Personne | None = None) -> dict:
    r = assistant.reglages(c)
    return {"cle": assistant.etat_cle(), "modele": r["modele"], "nom_modele": assistant.NOMS[r["modele"]],
            "modeles": assistant.MODELES, "analyse": {**r["analyse"], **assistant.etat_analyse(c)},
            "local": request.state.local,
            # sans clé d'API, la tuile propose Claude Desktop (l'abonnement Claude) s'il est sur ce PC
            "desktop": {"installe": bool(request.state.local) and claude_desktop.est_installe(),
                        "relie": bool(request.state.local) and claude_desktop.relie()},
            **({"messages": assistant.messages(c, qui.id)} if qui else {})}


def _depuis_le_pc(request: Request) -> None:
    if not request.state.local:
        raise HTTPException(403, "La clé d'API se règle depuis le PC où Pécule est installé.")


@routeur.get("/assistant")
def lire(request: Request, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)) -> dict:
    return _etat(c, request, qui)


@routeur.post("/assistant/messages")
def demander(corps: Question, request: Request, c: sqlite3.Connection = Depends(conn),
             qui: Personne = Depends(personne)) -> dict:
    return {"messages": assistant.demander(c, request.app.state.chemin_base, qui.id, corps.texte)}


@routeur.delete("/assistant/messages")
def effacer(c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)) -> dict:
    assistant.effacer(c, qui.id)
    return {"messages": []}


@routeur.put("/assistant/reglages")
def regler(corps: Reglages, request: Request, c: sqlite3.Connection = Depends(conn)) -> dict:
    assistant.regler(c, modele=corps.modele, mode=corps.mode, jour=corps.jour)
    assistant.PLANIFICATEUR.reveiller()
    return _etat(c, request)


@routeur.put("/assistant/cle")
def enregistrer_cle(corps: Cle, request: Request, c: sqlite3.Connection = Depends(conn)) -> dict:
    _depuis_le_pc(request)
    assistant.enregistrer_cle(corps.cle)
    return _etat(c, request)


@routeur.delete("/assistant/cle")
def oublier_cle(request: Request, c: sqlite3.Connection = Depends(conn)) -> dict:
    _depuis_le_pc(request)
    assistant.oublier_cle()
    return _etat(c, request)


@routeur.post("/assistant/analyse")
def analyser(corps: Analyse, request: Request, c: sqlite3.Connection = Depends(conn)) -> dict:
    """L'analyse du bilan d'un mois (par défaut le dernier mois complet), tout de suite."""
    return assistant.analyser(c, request.app.state.chemin_base, corps.mois)
