"""API du lien avec Claude Desktop : l'état, relier ou retirer Pécule. Seulement depuis le PC (Claude Desktop y est
installé), jamais en démonstration, et Claude Desktop fermé (il réécrit sa configuration en se fermant)."""
from __future__ import annotations

import time
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from .. import claude_desktop, config
from .securite import personne

routeur = APIRouter(dependencies=[Depends(personne)])
ATTENTE_FERMETURE = 2   # secondes, le temps que Claude Desktop ait fini de se fermer


class Demande(BaseModel):
    action: Literal["relier", "retirer"]
    fermer: bool = False


@routeur.get("/claude")
def lire_etat(request: Request) -> dict:
    return {**claude_desktop.etat(), "local": request.state.local, "demo": config.est_demo()}


@routeur.post("/claude/ouvrir")
def ouvrir(request: Request) -> dict:
    """Ouvre Claude Desktop sur le PC (le raccourci à côté du logo, la tuile Demander à Claude sans clé)."""
    if not request.state.local:
        raise HTTPException(403, "Claude Desktop s'ouvre sur le PC où il est installé.")
    claude_desktop.ouvrir()
    return {"ok": True, "relie": claude_desktop.relie()}


@routeur.post("/claude")
def agir(corps: Demande, request: Request) -> dict:
    if not request.state.local:
        raise HTTPException(403, "Pécule se relie à Claude Desktop depuis le PC où les deux sont installés.")
    if config.est_demo():
        raise ValueError("En démonstration, Pécule ne touche pas à Claude Desktop.")
    if claude_desktop.etat()["config_invalide"]:   # avant de fermer Claude : rien ne serait écrit
        raise ValueError("Le fichier de configuration de Claude Desktop n'est pas un JSON valide :"
                         " Pécule n'y touche pas.")
    if claude_desktop.est_ouvert():
        if not corps.fermer:
            raise HTTPException(409, "Claude Desktop est ouvert : il doit être fermé pendant la modification.")
        claude_desktop.fermer()
        time.sleep(ATTENTE_FERMETURE)
    claude_desktop.ecrire(retirer=corps.action == "retirer")
    return lire_etat(request)
