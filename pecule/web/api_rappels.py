"""API des rappels : « À traiter », les dates à venir, les garanties, l'export vers un agenda."""
from __future__ import annotations

import sqlite3
from datetime import date

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, StrictInt

from .. import a_traiter, rappels
from ..personnes import Personne
from .securite import conn, personne

routeur = APIRouter(dependencies=[Depends(personne)])


class Report(BaseModel):
    cle: str
    pour_de_bon: bool = False


class Rappel(BaseModel):
    titre: str
    depart: str
    rythme: StrictInt = 0
    avant: StrictInt = 7
    montant: StrictInt | None = None
    note: str = ""
    pour_id: int | None = None


class Garantie(BaseModel):
    objet: str
    achat: str
    mois: StrictInt
    montant: StrictInt | None = None
    vendeur: str = ""
    note: str = ""
    operation_id: int | None = None


class Fait(BaseModel):
    fait: bool = True


@routeur.get("/a-traiter")
def ce_qui_attend(c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)) -> dict:
    return a_traiter.lister(c, date.today(), qui.id)


@routeur.post("/a-traiter/plus-tard")
def plus_tard(corps: Report, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)) -> dict:
    a_traiter.reporter(c, qui.id, corps.cle, date.today(), pour_de_bon=corps.pour_de_bon)
    return a_traiter.lister(c, date.today(), qui.id)


@routeur.post("/a-traiter/remontrer")
def remontrer(c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)) -> dict:
    a_traiter.tout_remontrer(c, qui.id)
    return a_traiter.lister(c, date.today(), qui.id)


@routeur.get("/rappels")
def lire(c: sqlite3.Connection = Depends(conn)) -> dict:
    return rappels.calculer(c, date.today())


@routeur.post("/rappels")
def creer(corps: Rappel, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)) -> dict:
    return {"id": rappels.enregistrer(c, qui.id, id=None, **corps.model_dump())}


@routeur.get("/rappels/agenda.ics")
def agenda(genres: str = "rappel,garantie", montants: bool = False, c: sqlite3.Connection = Depends(conn)) -> Response:
    """Le fichier à ouvrir dans l'agenda ; `genres` : ceux de rappels.GENRES, et « toutes-les-charges »."""
    voulus = set(genres.split(","))
    toutes = "toutes-les-charges" in voulus
    texte = rappels.agenda(c, date.today(), genres=voulus | ({"charge"} if toutes else set()), montants=montants,
                           toutes_les_charges=toutes)
    return Response(texte, media_type="text/calendar; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="pecule.ics"'})


@routeur.put("/rappels/{id}")
def modifier(id: int, corps: Rappel, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)) -> dict:
    return {"id": rappels.enregistrer(c, qui.id, id=id, **corps.model_dump())}


@routeur.post("/rappels/{id}/fait")
def faire(id: int, corps: Fait, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)) -> dict:
    rappels.faire(c, qui.id, id, date.today(), corps.fait)
    return {"ok": True}


@routeur.delete("/rappels/{id}")
def supprimer(id: int, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)) -> dict:
    rappels.supprimer(c, qui.id, id)
    return {"ok": True}


@routeur.get("/garanties/achat/{operation_id}")
def garantie_d_un_achat(operation_id: int, c: sqlite3.Connection = Depends(conn)) -> dict:
    return rappels.garantie_de(c, operation_id)


@routeur.post("/garanties")
def creer_garantie(corps: Garantie, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)) -> dict:
    return {"id": rappels.enregistrer_garantie(c, qui.id, id=None, **corps.model_dump())}


@routeur.put("/garanties/{id}")
def modifier_garantie(id: int, corps: Garantie, c: sqlite3.Connection = Depends(conn),
                      qui: Personne = Depends(personne)) -> dict:
    return {"id": rappels.enregistrer_garantie(c, qui.id, id=id, **corps.model_dump())}


@routeur.delete("/garanties/{id}")
def supprimer_garantie(id: int, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)) -> dict:
    rappels.supprimer_garantie(c, qui.id, id)
    return {"ok": True}
