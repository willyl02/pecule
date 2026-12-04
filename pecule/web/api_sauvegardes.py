"""API des sauvegardes : liste et réglages, sauvegarder maintenant, décrire puis restaurer une sauvegarde
(une du dossier, désignée par son nom, ou un fichier envoyé depuis l'appareil)."""
from __future__ import annotations

import shutil
import sqlite3
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from fastapi import APIRouter, Depends, FastAPI, File, Form, Request, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from .. import sauvegardes as S
from ..personnes import Personne
from .securite import conn, personne

routeur = APIRouter(dependencies=[Depends(personne)])


class Reglages(BaseModel):
    dossier: str | None = None
    conservees: int | None = None


def installer(app: FastAPI) -> None:
    app.include_router(routeur, prefix="/api")

    @app.exception_handler(S.SauvegardeImpossible)
    async def impossible(request: Request, exc: S.SauvegardeImpossible):
        return JSONResponse({"detail": str(exc)}, status_code=503)


def _etat(c: sqlite3.Connection) -> dict:
    return {"dossier": str(S.dossier(c)), "conservees": S.conservees(c), "liste": S.lister(c)}


@contextmanager
def _fichier(request: Request, c: sqlite3.Connection, nom: str | None, fichier: UploadFile | None) -> Iterator[Path]:
    """Le fichier à lire : une sauvegarde du dossier (par son nom), ou l'envoi recopié dans un dossier temporaire."""
    if fichier is not None:
        with tempfile.TemporaryDirectory(prefix="envoi-", dir=request.app.state.chemin_base.parent) as temp:
            chemin = Path(temp) / (Path(fichier.filename or "sauvegarde.db").name or "sauvegarde.db")
            with chemin.open("wb") as sortie:
                shutil.copyfileobj(fichier.file, sortie)
            yield chemin
        return
    if not nom:
        raise ValueError("Choisis une sauvegarde de la liste, ou un fichier.")
    yield S.chemin_de(c, nom)


@routeur.get("/sauvegardes")
def etat(c: sqlite3.Connection = Depends(conn)) -> dict:
    return _etat(c)


@routeur.post("/sauvegardes")
def sauvegarder(c: sqlite3.Connection = Depends(conn)) -> dict:
    return {"nom": S.sauvegarder(c, "manuelle").name}


@routeur.post("/sauvegardes/decrire")
def decrire(request: Request, nom: str | None = Form(None), fichier: UploadFile | None = File(None),
            c: sqlite3.Connection = Depends(conn)) -> dict:
    with _fichier(request, c, nom, fichier) as chemin:
        return {"nom": chemin.name, **S.decrire(chemin)}


@routeur.post("/sauvegardes/restaurer")
def restaurer(request: Request, nom: str | None = Form(None), fichier: UploadFile | None = File(None),
              c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)) -> dict:
    with _fichier(request, c, nom, fichier) as chemin:
        r = S.restaurer(c, qui.id, chemin)
    return {**r, "sauvegarde": r["sauvegarde"].name}


@routeur.patch("/sauvegardes/reglages")
def regler(corps: Reglages, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)) -> dict:
    S.regler(c, qui.id, dossier=corps.dossier, conservees=corps.conservees)
    return _etat(c)
