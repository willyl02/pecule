"""API de la reprise du classeur : aperçu (le classeur est envoyé), puis reprise."""
from __future__ import annotations

import sqlite3
import tempfile
from pathlib import Path

from fastapi import APIRouter, Depends, File, Request, UploadFile
from starlette.concurrency import run_in_threadpool

from ..personnes import Personne
from ..reprise import appliquer, comparaison
from .securite import conn, personne

routeur = APIRouter(dependencies=[Depends(personne)])
TAILLE_MAX = 60 * 1024 * 1024  # octets


def _apercu_en_dict(a: appliquer.ApercuReprise) -> dict:
    return {"id": a.id, "fichier": a.fichier, "comptes": a.comptes, "anomalies": a.anomalies,
            "modifie_depuis": a.modifie_depuis, "reprise_le": a.reprise_le}


@routeur.get("/reprise")
def etat(c: sqlite3.Connection = Depends(conn)) -> dict:
    return {"reprise_le": appliquer.reprise_le(c)}


@routeur.get("/reprise/comparaison")
async def comparer(c: sqlite3.Connection = Depends(conn)) -> dict:
    lignes = await run_in_threadpool(comparaison.comparer, c)
    return {"lignes": [l.en_dict() for l in lignes], "identiques": sum(l.egal for l in lignes), "total": len(lignes)}


@routeur.post("/reprise/apercu")
async def apercu(request: Request, fichier: UploadFile = File(...), c: sqlite3.Connection = Depends(conn)) -> dict:
    contenu = await fichier.read(TAILLE_MAX + 1)
    if len(contenu) > TAILLE_MAX:
        raise ValueError("Ce fichier est trop gros pour être le classeur.")
    nom = Path(fichier.filename or "classeur.xlsm").name or "classeur.xlsm"
    with tempfile.TemporaryDirectory(prefix="reprise-", dir=request.app.state.chemin_base.parent) as temp:
        chemin = Path(temp) / nom
        chemin.write_bytes(contenu)
        return _apercu_en_dict(await run_in_threadpool(appliquer.preparer, c, chemin))


@routeur.post("/reprise/{apercu_id}/executer")
def executer(apercu_id: str, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)) -> dict:
    return appliquer.executer(c, qui.id, apercu_id)
