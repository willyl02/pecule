"""API des référentiels : catégories, sous-catégories, comptes, périodicités, hypothèses."""
from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from .. import referentiels as R
from ..personnes import Personne
from .securite import conn, personne

routeur = APIRouter(dependencies=[Depends(personne)])


class Categorie(BaseModel):
    id: int | None = None
    nom: str
    type: str
    nature: str | None = None
    budget_variable: bool = False


class SousCategorie(BaseModel):
    id: int | None = None
    categorie_id: int
    nom: str


class Compte(BaseModel):
    id: int | None = None
    nom: str
    nature: str = "courant"
    numero_compte: str | None = None
    numero_carte: str | None = None
    decouvert: int = 0


class Periodicite(BaseModel):
    id: int | None = None
    nom: str
    occurrences: int
    premier_mois: int | None = None
    mois_consecutifs: bool = False


class Hypothese(BaseModel):
    cle: str
    libelle: str = ""
    valeur: float | None = None
    commentaire: str = ""


def installer(app: FastAPI) -> None:
    app.include_router(routeur, prefix="/api")

    @app.exception_handler(R.EnUsage)
    async def en_usage(request: Request, exc: R.EnUsage):
        return JSONResponse({"detail": str(exc), "operations": exc.n}, status_code=409)


@routeur.get("/categories")
def categories(c: sqlite3.Connection = Depends(conn)) -> list[dict]:
    return R.lister_categories(c)


@routeur.post("/categories")
def enregistrer_categorie(corps: Categorie, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)):
    return {"id": R.enregistrer_categorie(c, qui.id, **corps.model_dump())}


@routeur.delete("/categories/{id}")
def supprimer_categorie(id: int, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)):
    R.supprimer_categorie(c, qui.id, id)
    return {"ok": True}


@routeur.post("/sous-categories")
def enregistrer_sous_categorie(corps: SousCategorie, c: sqlite3.Connection = Depends(conn),
                               qui: Personne = Depends(personne)):
    return {"id": R.enregistrer_sous_categorie(c, qui.id, **corps.model_dump())}


@routeur.delete("/sous-categories/{id}")
def supprimer_sous_categorie(id: int, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)):
    R.supprimer_sous_categorie(c, qui.id, id)
    return {"ok": True}


@routeur.get("/comptes")
def comptes(c: sqlite3.Connection = Depends(conn)) -> list[dict]:
    return R.lister_comptes(c)


@routeur.post("/comptes")
def enregistrer_compte(corps: Compte, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)):
    return {"id": R.enregistrer_compte(c, qui.id, **corps.model_dump())}


@routeur.delete("/comptes/{id}")
def supprimer_compte(id: int, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)):
    R.supprimer_compte(c, qui.id, id)
    return {"ok": True}


@routeur.get("/periodicites")
def periodicites(c: sqlite3.Connection = Depends(conn)) -> list[dict]:
    return R.lister_periodicites(c)


@routeur.post("/periodicites")
def enregistrer_periodicite(corps: Periodicite, c: sqlite3.Connection = Depends(conn),
                            qui: Personne = Depends(personne)):
    return {"id": R.enregistrer_periodicite(c, qui.id, **corps.model_dump())}


@routeur.delete("/periodicites/{id}")
def supprimer_periodicite(id: int, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)):
    R.supprimer_periodicite(c, qui.id, id)
    return {"ok": True}


@routeur.get("/hypotheses")
def hypotheses(c: sqlite3.Connection = Depends(conn)) -> list[dict]:
    return R.lister_hypotheses(c)


@routeur.post("/hypotheses")
def enregistrer_hypothese(corps: Hypothese, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)):
    R.enregistrer_hypothese(c, qui.id, **corps.model_dump())
    return {"ok": True}


@routeur.delete("/hypotheses/{cle}")
def supprimer_hypothese(cle: str, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)):
    R.supprimer_hypothese(c, qui.id, cle)
    return {"ok": True}
