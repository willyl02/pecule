"""API des logos de banque : importer un PNG, le nommer, choisir celui du menu."""
from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from pydantic import BaseModel

from .. import logos
from ..personnes import Personne
from .securite import conn, personne

routeur = APIRouter(dependencies=[Depends(personne)])


class ChoixLogo(BaseModel):
    id: int | None = None


class NomLogo(BaseModel):
    nom: str


@routeur.get("/logos")
def lister(c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)) -> dict:
    return {"logos": logos.lister(c), "choisi": logos.choisi(c, qui.id)}


@routeur.get("/logos/{id}/image")
def image(id: int, c: sqlite3.Connection = Depends(conn)) -> Response:
    contenu = logos.image(c, id)
    if contenu is None:
        raise HTTPException(404, "Ce logo n'existe plus.")
    return Response(contenu, media_type="image/png",
                    headers={"Cache-Control": "no-cache", "X-Content-Type-Options": "nosniff"})


@routeur.post("/logos")
def ajouter(nom: str = Form(...), fichier: UploadFile = File(...), c: sqlite3.Connection = Depends(conn),
            qui: Personne = Depends(personne)) -> dict:
    return {"id": logos.ajouter(c, qui.id, nom, fichier.file.read(logos.TAILLE_MAX + 1))}


@routeur.put("/logos/choix")
def choisir(corps: ChoixLogo, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)) -> dict:
    logos.choisir(c, qui.id, corps.id)
    return {"ok": True}


@routeur.put("/logos/{id}")
def renommer(id: int, corps: NomLogo, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)) -> dict:
    logos.renommer(c, qui.id, id, corps.nom)
    return {"ok": True}


@routeur.delete("/logos/{id}")
def supprimer(id: int, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)) -> dict:
    logos.supprimer(c, qui.id, id)
    return {"ok": True}
