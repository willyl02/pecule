"""API de la page À vérifier (#/surveillance) : les quatre contrôles, recalculés à chaque appel."""
from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends

from .. import surveillance
from .securite import conn, personne

routeur = APIRouter(dependencies=[Depends(personne)])


@routeur.get("/surveillance")
def lire_surveillance(c: sqlite3.Connection = Depends(conn)) -> dict:
    return surveillance.calculer(c)
