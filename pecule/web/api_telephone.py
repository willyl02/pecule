"""API de Réglages → Sur ton téléphone : état de Tailscale, ouvrir ou couper le relais (sur le PC seulement),
QR code de l'adresse."""
from __future__ import annotations

import io
import sqlite3

import segno
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

from .. import actions, telephone
from ..db import transaction
from ..personnes import Personne
from .securite import conn, nom_tailscale, personne

routeur = APIRouter(dependencies=[Depends(personne)])


class Bascule(BaseModel):
    actif: bool


def _etat(info: dict, c: sqlite3.Connection, local: bool) -> dict:
    accepte = nom_tailscale(c)
    return {**info, "autorise": bool(info["nom"]) and accepte == info["nom"], "ici": local}


def _accepter(c: sqlite3.Connection, nom: str | None) -> None:
    with transaction(c):
        if nom:
            c.execute("INSERT INTO meta (cle, valeur) VALUES ('nom_tailscale', ?)"
                      " ON CONFLICT(cle) DO UPDATE SET valeur = excluded.valeur", (nom,))
        else:
            c.execute("DELETE FROM meta WHERE cle = 'nom_tailscale'")


@routeur.get("/telephone")
async def etat(request: Request, c: sqlite3.Connection = Depends(conn)) -> dict:
    return _etat(await run_in_threadpool(telephone.status), c, request.state.local)


@routeur.put("/telephone")
def basculer(corps: Bascule, request: Request, c: sqlite3.Connection = Depends(conn),
             qui: Personne = Depends(personne)) -> dict:
    if not request.state.local:
        raise HTTPException(403, "Ce réglage se fait sur le PC où Pécule est installé.")
    info = telephone.enable() if corps.actif else telephone.disable()
    _accepter(c, info["nom"] if corps.actif else None)
    actions.noter(c, qui.id, "accès téléphone", "ouvert" if corps.actif else "coupé")
    return _etat(info, c, True)


@routeur.get("/telephone/qr.svg")
def qr(c: sqlite3.Connection = Depends(conn)) -> Response:
    nom = nom_tailscale(c)
    if not nom:
        raise HTTPException(404, "L'accès depuis le téléphone n'est pas ouvert.")
    sortie = io.BytesIO()  # un vrai fichier SVG (avec xmlns), affichable seul dans une balise <img>
    segno.make(f"https://{nom}/", error="m").save(sortie, kind="svg", dark="#1c1a14", light="#ffffff", border=2,
                                                  scale=4, xmldecl=False)
    return Response(sortie.getvalue(), media_type="image/svg+xml", headers={"Cache-Control": "no-store"})
