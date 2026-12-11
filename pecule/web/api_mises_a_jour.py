"""API de Réglages → Mises à jour : version installée, canal (stable ou bêta), vérifier, installer (sur le PC,
quand Pécule a été installé par Pecule-Setup.exe), et la fermeture demandée par l'installateur."""
from __future__ import annotations

import sqlite3
import threading
from typing import Literal

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request
from pydantic import BaseModel

from .. import __version__, updates
from ..db import transaction
from .securite import conn, personne, personne_ou_installation

routeur = APIRouter(dependencies=[Depends(personne)])
CLE_CANAL = "canal_mises_a_jour"


class Canal(BaseModel):
    canal: str


class Demande(BaseModel):
    action: Literal["verifier", "installer"]


def _canal(c: sqlite3.Connection) -> str:
    ligne = c.execute("SELECT valeur FROM meta WHERE cle = ?", (CLE_CANAL,)).fetchone()
    return ligne[0] if ligne and ligne[0] in updates.CANAUX else "stable"


def _etat(c: sqlite3.Connection, request: Request) -> dict:
    return {"installee": __version__, "mode": updates.mode(), "canal": _canal(c), "travail": updates.TRAVAIL.etat(),
            "ici": request.state.local}


@routeur.get("/mises-a-jour")
def etat(request: Request, c: sqlite3.Connection = Depends(conn)) -> dict:
    return _etat(c, request)


@routeur.get("/mises-a-jour/alerte")
def alerte(request: Request, c: sqlite3.Connection = Depends(conn)) -> dict:
    """« Une nouvelle version est disponible ! » : la version, ses nouveautés, et si elle s'installe d'ici."""
    info = updates.ALERTE.lire(_canal(c))
    if not info or not info.get("retard"):
        return {"nouvelle": False}
    mode = updates.mode()
    return {"nouvelle": True, "version": info["disponible"], "installee": __version__, "beta": bool(info.get("beta")),
            "publiee_le": info.get("publiee_le") or "", "nouveautes": info.get("nouveautes") or [], "mode": mode,
            "peut_installer": mode == "exe" and bool(request.state.local)}


@routeur.put("/mises-a-jour")
def regler(corps: Canal, request: Request, c: sqlite3.Connection = Depends(conn)) -> dict:
    if corps.canal not in updates.CANAUX:
        raise ValueError(f"Canal inconnu : « {corps.canal} » (stable ou beta).")
    with transaction(c):
        c.execute("INSERT INTO meta (cle, valeur) VALUES (?, ?) ON CONFLICT(cle) DO UPDATE SET valeur = excluded.valeur",
                  (CLE_CANAL, corps.canal))
    return _etat(c, request)


@routeur.post("/mises-a-jour")
def agir(corps: Demande, request: Request, c: sqlite3.Connection = Depends(conn)) -> dict:
    if corps.action == "installer":
        if not request.state.local:
            raise HTTPException(403, "La mise à jour s'installe depuis le PC où Pécule est installé.")
        if updates.mode() != "exe":
            raise ValueError("Pécule tourne depuis le code source : mets-le à jour avec git pull.")
    updates.TRAVAIL.lancer(corps.action, _canal(c))
    return _etat(c, request)


def installer(app: FastAPI) -> None:
    app.include_router(routeur, prefix="/api")

    @app.post("/api/app/quitter", dependencies=[Depends(personne_ou_installation)])
    def quitter(request: Request) -> dict:
        """Ferme l'application de bureau : l'installateur le demande avant de remplacer le programme."""
        if not request.state.local:
            raise HTTPException(403, "Pécule se ferme depuis le PC où il est installé.")
        fermer = getattr(request.app.state, "quitter", None)
        if fermer is None:
            raise HTTPException(409, "Pécule tourne en serveur seul : arrête-le là où il a été lancé.")
        threading.Timer(0.3, fermer).start()   # laisse partir la réponse
        return {"ok": True}
