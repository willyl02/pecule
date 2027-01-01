"""API du tableau de bord : indicateurs, douze mois, rapprochement et projection du mois en cours."""
from __future__ import annotations

import sqlite3
from datetime import date

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from .. import alertes, banque, banque_journal, personnes, tuiles, vues
from .. import tableau_de_bord as T
from ..personnes import Personne
from ..projection import projeter
from .securite import conn, personne

routeur = APIRouter(dependencies=[Depends(personne)])


class Rapprochement(BaseModel):
    compte: str
    solde_depart: int = 0
    solde_releve: int | None = None


@routeur.get("/tableau-de-bord")
def tableau_de_bord(annee: int, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)) -> dict:
    compte = T.compte_suivi(c)
    # une carte ne se vérifie qu'en pointant : avec la banque lue, elle n'est plus proposée
    pointage = banque_journal.pointage_utile(c)
    comptes = [r["nom"] for r in c.execute("SELECT nom, nature FROM comptes ORDER BY ordre, id")
               if r["nature"] != "carte" or r["nom"] == compte or pointage]
    return {"compte": compte, "comptes": comptes,
            "indicateurs": T.indicateurs(c, annee), "douze_mois": T.douze_mois(c, annee, compte),
            "rapprochement": T.rapprochement(c, compte), "projection": projeter(c, compte, date.today()),
            "alerte": alertes.decouvert(c, compte, date.today(), qui.id),
            "adresse_banque": personnes.preference(c, qui.id, "adresse_banque"), "soldes_banque": banque.soldes(c)}


def _mois(texte: str) -> tuple[int, int]:
    try:
        annee, mois = (int(x) for x in texte.split("-"))
        date(annee, mois, 1)
    except ValueError:
        raise ValueError(f"Mois invalide : « {texte} » (AAAA-MM).") from None
    return annee, mois


@routeur.get("/tableau-de-bord/projection")
def projection_du_mois(mois: str, c: sqlite3.Connection = Depends(conn)) -> dict | None:
    """La projection d'un autre mois que le mois en cours (passé : réel ; à venir : projeté)."""
    return projeter(c, T.compte_suivi(c), date.today(), _mois(mois))


@routeur.get("/tableau-de-bord/fenetre")
def fenetre(fin: str, c: sqlite3.Connection = Depends(conn)) -> dict:
    """Les douze mois finissant au mois `fin` (AAAA-MM), projetés après le mois en cours."""
    return T.fenetre(c, *_mois(fin), T.compte_suivi(c))


@routeur.get("/tableau-de-bord/cartes")
def cartes(c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)) -> dict:
    """Les types de tuile, la vue d'origine et la composition de la personne."""
    return {"types": tuiles.catalogue(), "origine": tuiles.origine(),
            "vue": tuiles.lire(personnes.preference(c, qui.id, vues.PREFERENCE))}


@routeur.get("/vues/{zone}")
def vue_de_zone(zone: str, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)) -> dict:
    """Une zone de tuiles d'une section : les types de tuile, sa vue d'origine et la composition de la personne."""
    origine = tuiles.origine(zone)   # ValueError (400) pour une zone inconnue
    return {"types": tuiles.catalogue(), "vue": tuiles.lire(personnes.preference(c, qui.id, f"vue_{zone}"), zone),
            "origine": origine}


@routeur.get("/rapprochement")
def lire_rapprochement(compte: str, c: sqlite3.Connection = Depends(conn)) -> dict:
    """Les soldes enregistrés d'un compte (la carte change de compte sans rien enregistrer)."""
    if not c.execute("SELECT 1 FROM comptes WHERE nom = ?", (compte,)).fetchone():
        raise ValueError(f"Compte inconnu : « {compte} ».")
    return T.rapprochement(c, compte)


@routeur.put("/rapprochement")
def rapprochement(corps: Rapprochement, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)):
    T.enregistrer_rapprochement(c, qui.id, corps.compte, corps.solde_depart, corps.solde_releve)
    return T.rapprochement(c, corps.compte)
