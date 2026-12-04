"""API du récurrent : charges, revenus, contrôle doublon, récurrences détectées, paiements échelonnés."""
from __future__ import annotations

import sqlite3
from typing import Any

from fastapi import APIRouter, Body, Depends

from .. import doublons, recurrent
from ..personnes import Personne
from .securite import conn, personne

routeur = APIRouter(dependencies=[Depends(personne)])


@routeur.get("/charges/synthese")
def synthese(annee: int, c: sqlite3.Connection = Depends(conn)) -> dict:
    return recurrent.synthese(c, annee)


@routeur.post("/charges/doublons/reafficher")
def reafficher(c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)) -> dict:
    return {"charges": doublons.reafficher(c, qui.id)}


@routeur.post("/charges/{id}/voulu")
def c_est_voulu(id: int, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)) -> dict:
    doublons.ecarter(c, qui.id, id)
    return {"ok": True}


def _routes(quoi: str) -> None:
    @routeur.get(f"/{quoi}", name=f"lister_{quoi}")
    def lister(c: sqlite3.Connection = Depends(conn)) -> list[dict]:
        return recurrent.lister(c, quoi)

    @routeur.post(f"/{quoi}", name=f"creer_{quoi}")
    def creer(corps: dict[str, Any] = Body(...), c: sqlite3.Connection = Depends(conn),
              qui: Personne = Depends(personne)) -> dict:
        return {"id": recurrent.enregistrer(c, qui.id, quoi, id=None, champs=corps)}

    @routeur.put(f"/{quoi}/{{id}}", name=f"modifier_{quoi}")
    def modifier(id: int, corps: dict[str, Any] = Body(...), c: sqlite3.Connection = Depends(conn),
                 qui: Personne = Depends(personne)) -> dict:
        return {"id": recurrent.enregistrer(c, qui.id, quoi, id=id, champs=corps)}

    @routeur.delete(f"/{quoi}/{{id}}", name=f"supprimer_{quoi}")
    def supprimer(id: int, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)) -> dict:
        recurrent.supprimer(c, qui.id, quoi, id)
        return {"ok": True}


for _quoi in recurrent.QUOI:
    _routes(_quoi)
