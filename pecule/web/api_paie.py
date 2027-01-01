"""API des fiches de paie : déposer les PDF (lus en mémoire, jamais gardés), la page d'une personne, supprimer une fiche."""
from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, File, UploadFile

from .. import paie
from ..personnes import Personne
from .securite import conn, personne

routeur = APIRouter(dependencies=[Depends(personne)])


@routeur.get("/paie")
def page(annee: int | None = None, de: int | None = None, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)) -> dict:
    return paie.vue(c, de or qui.id, annee)


@routeur.post("/paie")
def deposer(fichiers: list[UploadFile] = File(...), de: int | None = None, c: sqlite3.Connection = Depends(conn),
            qui: Personne = Depends(personne)) -> dict:
    lus, total = [], 0
    for f in fichiers:
        contenu = f.file.read(paie.TAILLE_TOTALE + 1 - total)
        total += len(contenu)
        if total > paie.TAILLE_TOTALE:
            raise ValueError("C'est trop gros : dépose tes fiches en plusieurs fois.")
        lus.append((f.filename or "fiche.pdf", contenu))
    return paie.deposer(c, qui.id, lus, de)


@routeur.delete("/paie/{id}")
def supprimer(id: int, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)) -> dict:
    paie.supprimer(c, qui.id, id)
    return {"ok": True}
