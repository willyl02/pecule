"""API du récurrent : charges, revenus, contrôle doublon, récurrences détectées, paiements échelonnés."""
from __future__ import annotations

import sqlite3
from datetime import date
from typing import Any

from fastapi import APIRouter, Body, Depends, Query
from pydantic import BaseModel

from .. import calendrier, doublons, echelonnes, recurrences, recurrent, taux_charges
from ..personnes import Personne
from .securite import conn, personne

routeur = APIRouter(dependencies=[Depends(personne)])


@routeur.get("/charges/calendrier")
def calendrier_du_mois(mois: str | None = None, c: sqlite3.Connection = Depends(conn)) -> dict:
    """Le calendrier des prélèvements d'un mois (AAAA-MM ; par défaut, le mois du jour)."""
    aujourd_hui = date.today()
    if mois is None:
        return calendrier.mois(c, aujourd_hui.year, aujourd_hui.month, aujourd_hui)
    if len(mois) != 7 or mois[4] != "-" or not (mois[:4] + mois[5:]).isdigit() or not 1 <= int(mois[5:]) <= 12:
        raise ValueError("Mois invalide : AAAA-MM.")
    return calendrier.mois(c, int(mois[:4]), int(mois[5:]), aujourd_hui)


@routeur.get("/charges/synthese")
def synthese(annee: int, c: sqlite3.Connection = Depends(conn)) -> dict:
    return recurrent.synthese(c, annee)


@routeur.get("/charges/taux")
def taux_de_charges(revenus: str = "mediane", c: sqlite3.Connection = Depends(conn)) -> dict:
    """Le taux de charges fixes : toutes les dépenses récurrentes ramenées au mois ÷ les revenus récurrents d'un mois
    (le mois médian, ou la moyenne de l'année)."""
    return taux_charges.calculer(c, date.today(), revenus)


@routeur.post("/charges/doublons/reafficher")
def reafficher(c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)) -> dict:
    return {"charges": doublons.reafficher(c, qui.id)}


class Choix(BaseModel):
    libelles: list[str]
    ignorer: list[str] = []
    reproposer: list[str] = []


@routeur.get("/charges/recurrences")
def plan_des_recurrences(c: sqlite3.Connection = Depends(conn)) -> dict:
    return recurrences.plan(c)


@routeur.post("/charges/recurrences")
def appliquer_les_recurrences(corps: Choix, c: sqlite3.Connection = Depends(conn),
                              qui: Personne = Depends(personne)) -> dict:
    return recurrences.appliquer(c, qui.id, corps.libelles, corps.ignorer, corps.reproposer)


@routeur.post("/charges/{id}/voulu")
def c_est_voulu(id: int, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)) -> dict:
    doublons.ecarter(c, qui.id, id)
    return {"ok": True}


class Pause(BaseModel):
    pause: bool


@routeur.post("/charges/{id}/pause")
def mettre_en_pause(id: int, corps: Pause, c: sqlite3.Connection = Depends(conn),
                    qui: Personne = Depends(personne)) -> dict:
    """Met la charge en pause (elle sort des calculs, garde ses réglages) ou la réactive."""
    recurrent.suspendre(c, qui.id, id, corps.pause)
    return {"ok": True}


@routeur.get("/echelonnes")
def lister_echelonnes(c: sqlite3.Connection = Depends(conn)) -> dict:
    return echelonnes.lister(c, date.today())


@routeur.get("/echelonnes/apercu")
def apercu_echelonne(montant_total: int = Query(..., gt=0), echeances: int = Query(..., ge=2, le=24),
                     premiere: date = Query(...)) -> dict:
    return echelonnes.apercu(montant_total, echeances, premiere)


@routeur.post("/echelonnes")
def ajouter_echelonne(corps: dict[str, Any] = Body(...), c: sqlite3.Connection = Depends(conn),
                      qui: Personne = Depends(personne)) -> dict:
    return {"id": echelonnes.ajouter(c, qui.id, corps)}


@routeur.put("/echelonnes/{id}")
def modifier_echelonne(id: int, corps: dict[str, Any] = Body(...), c: sqlite3.Connection = Depends(conn),
                       qui: Personne = Depends(personne)) -> dict:
    echelonnes.modifier(c, qui.id, id, corps)
    return {"ok": True}


@routeur.delete("/echelonnes/{id}")
def supprimer_echelonne(id: int, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)) -> dict:
    echelonnes.supprimer(c, qui.id, id)
    return {"ok": True}


class MoisDuRevenu(BaseModel):
    annee: int
    montants: list[Any]
    primes: list[Any] | None = None


@routeur.get("/revenus/{id}/mois")
def mois_du_revenu(id: int, annee: int, c: sqlite3.Connection = Depends(conn)) -> dict:
    """Les douze montants prévus d'un revenu irrégulier pour l'année (vide : le montant habituel)."""
    return recurrent.mois_du_revenu(c, id, annee)


@routeur.put("/revenus/{id}/mois")
def enregistrer_mois_du_revenu(id: int, corps: MoisDuRevenu, c: sqlite3.Connection = Depends(conn),
                               qui: Personne = Depends(personne)) -> dict:
    recurrent.enregistrer_mois(c, qui.id, id, corps.annee, corps.montants, corps.primes)
    return {"ok": True}


@routeur.get("/revenus/{id}/reel")
def reel_du_revenu(id: int, annee: int, libelle_bancaire: str | None = None,
                   c: sqlite3.Connection = Depends(conn)) -> dict:
    """Ce que le journal a reçu pour ce revenu, mois par mois, sur les mois finis de l'année."""
    return recurrent.reel_du_revenu(c, id, annee, date.today(), libelle_bancaire=libelle_bancaire)


def _routes(quoi: str) -> None:
    @routeur.get(f"/{quoi}", name=f"lister_{quoi}")
    def lister(annee: int | None = None, c: sqlite3.Connection = Depends(conn)) -> list[dict]:
        return recurrent.lister(c, quoi, annee=annee)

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
