"""API de l'import : aperçu d'un lot de relevés (fichiers envoyés), import, journal des imports."""
from __future__ import annotations

import sqlite3
from datetime import date

from fastapi import APIRouter, Depends, File, UploadFile
from pydantic import BaseModel, StrictInt
from starlette.concurrency import run_in_threadpool

from .. import assistant, rappel_import, resume_import
from ..imports import pipeline
from ..personnes import Personne
from .securite import conn, personne

routeur = APIRouter(dependencies=[Depends(personne)])
TAILLE_MAX = 20 * 1024 * 1024  # octets par fichier


@routeur.post("/imports/apercu")
async def apercu(fichiers: list[UploadFile] = File(...), c: sqlite3.Connection = Depends(conn)) -> dict:
    lus = []
    for f in fichiers:
        contenu = await f.read(TAILLE_MAX + 1)
        if len(contenu) > TAILLE_MAX:
            raise ValueError(f"« {f.filename} » est trop gros pour être un relevé.")
        lus.append((f.filename or "relevé", contenu))
    return (await run_in_threadpool(pipeline.preparer, c, lus)).en_dict()


class Choix(BaseModel):
    destination: str | None = None        # « compte:3 », « livret:2 » ou « nouveau:Nom du compte »
    inverse: bool | None = None


@routeur.post("/imports/{apercu_id}/choix")
def choisir(apercu_id: str, corps: dict[str, Choix], c: sqlite3.Connection = Depends(conn)) -> dict:
    """Le compte de chaque relevé (clé donnée par l'aperçu) : rend l'aperçu refait, rien n'est écrit."""
    return pipeline.choisir(c, apercu_id, {k: v.model_dump(exclude_none=True) for k, v in corps.items()}).en_dict()


@routeur.post("/imports/{apercu_id}/executer")
def executer(apercu_id: str, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)) -> dict:
    resultat = pipeline.executer(c, qui.id, apercu_id)
    assistant.PLANIFICATEUR.reveiller()   # un mois complet de plus : l'analyse programmée regarde tout de suite
    return resultat


@routeur.get("/imports/dernier")
def resume_du_dernier_import(c: sqlite3.Connection = Depends(conn)) -> dict:
    return {"resume": resume_import.dernier(c, date.today())}


@routeur.get("/rappel-import")
def rappel(c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)) -> dict:
    return rappel_import.etat(c, date.today(), qui.id)


class Rappel(BaseModel):
    jours: StrictInt


@routeur.put("/rappel-import")
def regler_rappel(corps: Rappel, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)) -> dict:
    rappel_import.regler(c, qui.id, corps.jours)
    return {"ok": True}


@routeur.post("/rappel-import/plus-tard")
def rappeler_plus_tard(c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)) -> dict:
    rappel_import.plus_tard(c, qui.id, date.today())
    return {"ok": True}


@routeur.get("/imports")
def journal_des_imports(c: sqlite3.Connection = Depends(conn)) -> list[dict]:
    return [dict(r) for r in c.execute(
        "SELECT i.id, i.date_import, i.source, i.debut, i.fin, i.lignes, i.montant, i.fichier, i.remarque,"
        " p.nom AS personne FROM imports i LEFT JOIN personnes p ON p.id = i.personne_id"
        " ORDER BY i.date_import DESC, i.id DESC LIMIT 500")]
