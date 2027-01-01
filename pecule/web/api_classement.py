"""API du classement : règles, correspondances bancaires, essai d'un libellé, reclassement, règles rejouées."""
from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from .. import a_classer
from .. import classement as K
from ..personnes import Personne
from .securite import conn, personne

routeur = APIRouter(dependencies=[Depends(personne)])


class Regle(BaseModel):
    id: int | None = None
    mot_cle: str
    categorie: str
    sous_categorie: str = ""


class Correspondance(BaseModel):
    id: int | None = None
    cat_banque: str
    sc_banque: str = ""
    categorie: str
    sous_categorie: str = ""


class Apercu(BaseModel):
    mode: K.Mode
    texte: str
    categorie: str | None = None


class Reclassement(Apercu):
    nouvelle_categorie: str | None = None
    nouvelle_sous_categorie: str | None = None
    nouveau_nom: str | None = None
    creer_regle: bool = False


class Rejouer(BaseModel):
    portee: K.Portee


class Choix(BaseModel):
    categorie: str
    sous_categorie: str = ""
    retenir: bool = False


class Annulation(BaseModel):
    ids: list[int]
    regle_id: int | None = None


@routeur.get("/a-classer")
def operations_a_classer(limite: int = Query(a_classer.LIMITE, ge=1, le=1000), c: sqlite3.Connection = Depends(conn)) -> dict:
    return a_classer.lister(c, limite)


@routeur.post("/a-classer/annuler")
def annuler_le_classement(corps: Annulation, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)):
    return a_classer.annuler(c, qui.id, corps.ids, corps.regle_id)


@routeur.post("/a-classer/{op_id}")
def classer_une_operation(op_id: int, corps: Choix, c: sqlite3.Connection = Depends(conn),
                          qui: Personne = Depends(personne)):
    return a_classer.classer(c, qui.id, op_id, **corps.model_dump())


@routeur.get("/regles")
def regles(c: sqlite3.Connection = Depends(conn)) -> list[dict]:
    return K.lister_regles(c)


@routeur.post("/regles")
def enregistrer_regle(corps: Regle, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)):
    return {"id": K.enregistrer_regle(c, qui.id, **corps.model_dump())}


@routeur.delete("/regles/{id}")
def supprimer_regle(id: int, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)):
    K.supprimer_regle(c, qui.id, id)
    return {"ok": True}


@routeur.get("/correspondances")
def correspondances(c: sqlite3.Connection = Depends(conn)) -> list[dict]:
    return K.lister_correspondances(c)


@routeur.post("/correspondances")
def enregistrer_correspondance(corps: Correspondance, c: sqlite3.Connection = Depends(conn),
                               qui: Personne = Depends(personne)):
    return {"id": K.enregistrer_correspondance(c, qui.id, **corps.model_dump())}


@routeur.delete("/correspondances/{id}")
def supprimer_correspondance(id: int, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)):
    K.supprimer_correspondance(c, qui.id, id)
    return {"ok": True}


@routeur.get("/classer")
def classer(libelle: str = "", cat_banque: str = "", sc_banque: str = "", c: sqlite3.Connection = Depends(conn)):
    return K.charger_classeur(c).expliquer(libelle, cat_banque, sc_banque)


@routeur.post("/reclasser/apercu")
def apercu(corps: Apercu, c: sqlite3.Connection = Depends(conn)):
    return K.apercu_reclassement(c, **corps.model_dump())


@routeur.post("/reclasser")
def reclasser(corps: Reclassement, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)):
    return K.reclasser(c, qui.id, **corps.model_dump())


@routeur.post("/rejouer")
def rejouer(corps: Rejouer, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)):
    return {"lignes": K.rejouer_regles(c, qui.id, portee=corps.portee)}
