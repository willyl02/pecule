"""API de la connexion à la banque : la clé (donnée depuis le PC seulement, jamais renvoyée), l'autorisation, les comptes
suivis, la lecture ; et la page où la banque renvoie après l'accord."""
from __future__ import annotations

import html
import sqlite3
from datetime import date
from urllib.parse import parse_qs, urlsplit

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, StrictInt

from .. import banque, banque_api, banque_journal, config, virements
from ..personnes import Personne
from .securite import conn, nom_tailscale, personne

routeur = APIRouter(dependencies=[Depends(personne)])
retour = APIRouter(dependencies=[Depends(personne)], include_in_schema=False)


def _etat(c: sqlite3.Connection, request: Request) -> dict:
    return {**banque.etat(c, date.today(), nom_tailscale(c)), "local": request.state.local, "demo": config.est_demo()}


def _depuis_le_pc(request: Request) -> None:
    if config.est_demo():
        raise ValueError("En démonstration, Rubaro ne se connecte à aucune banque.")
    if not request.state.local:
        raise HTTPException(403, "La clé se donne depuis le PC où Rubaro est installé.")


class Cle(BaseModel):
    nom: str
    contenu: str


class Demande(BaseModel):
    banque: str = ""
    connexion_id: StrictInt | None = None


class Adresse(BaseModel):
    adresse: str


class Cible(BaseModel):
    ref: str


@routeur.get("/banque")
def lire_etat(request: Request, c: sqlite3.Connection = Depends(conn)) -> dict:
    return _etat(c, request)


class Reglages(BaseModel):
    mode: str | None = None
    rythme: StrictInt | None = None
    heures: list[str] | None = None


@routeur.put("/banque/reglages")
def regler(corps: Reglages, request: Request, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)) -> dict:
    banque_journal.regler(c, qui.id, mode=corps.mode, rythme=corps.rythme, heures=corps.heures)
    return _etat(c, request)


@routeur.get("/banque/temoin")
def lire_temoin(c: sqlite3.Connection = Depends(conn)) -> dict | None:
    return banque.temoin(c, date.today())


@routeur.put("/banque/cle")
def donner_cle(corps: Cle, request: Request, c: sqlite3.Connection = Depends(conn)) -> dict:
    _depuis_le_pc(request)
    banque_api.enregistrer_cle(corps.nom, corps.contenu)
    return _etat(c, request)


@routeur.delete("/banque/cle")
def oublier_cle(request: Request, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)) -> dict:
    _depuis_le_pc(request)
    banque.oublier_cle(c, qui.id)
    return _etat(c, request)


@routeur.post("/banque/verifier")
def verifier(request: Request, c: sqlite3.Connection = Depends(conn)) -> dict:
    banque_api.verifier()
    return _etat(c, request)


@routeur.get("/banque/liste")
def liste() -> list[str]:
    return banque.banques()


@routeur.post("/banque/autoriser")
def autoriser(corps: Demande, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)) -> dict:
    return banque.commencer(c, qui.id, corps.banque, nom_tailscale(c), corps.connexion_id)


def _terminer(c: sqlite3.Connection, requete: str) -> int:
    champs = {k: v[0] for k, v in parse_qs(requete).items()}
    return banque.terminer(c, code=champs.get("code"), jeton=champs.get("state"), erreur=champs.get("error"))


@routeur.post("/banque/retour")
def retour_recopie(corps: Adresse, request: Request, c: sqlite3.Connection = Depends(conn)) -> dict:
    """L'adresse de la page d'arrivée, recopiée à la main."""
    requete = urlsplit(corps.adresse.strip()).query
    if "state=" not in requete:
        raise ValueError("Ce n'est pas la bonne adresse : recopie en entier celle de la page où la banque t'a renvoyé.")
    _terminer(c, requete)
    return _etat(c, request)


@routeur.put("/banque/comptes/{id}")
def rattacher(id: int, corps: Cible, request: Request, c: sqlite3.Connection = Depends(conn),
              qui: Personne = Depends(personne)) -> dict:
    banque.rattacher(c, qui.id, id, corps.ref)
    return _etat(c, request)


def _virements_vus(c: sqlite3.Connection) -> set[int]:
    return {v["id"] for v in virements.lister(c) if v["statut"] in ("à la banque", "retrouvé")}


@routeur.post("/banque/lire")
def lire(c: sqlite3.Connection = Depends(conn)) -> dict:
    """« Lire maintenant » : toutes les banques reliées."""
    souci, avant = None, _virements_vus(c)
    for x in banque.connexions(c, date.today()):
        try:
            banque.lire(c, x["id"])
        except ValueError as e:          # les autres banques se lisent quand même
            souci = souci or e
    if souci:
        raise souci
    return {**banque.apercu(c), "virements_vus": len(_virements_vus(c) - avant)}


@routeur.delete("/banque/{id}")
def deconnecter(id: int, request: Request, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)) -> dict:
    banque.deconnecter(c, qui.id, id)
    return _etat(c, request)


@retour.get("/banque/retour")
def page_de_retour(request: Request, c: sqlite3.Connection = Depends(conn)) -> HTMLResponse:
    """Ouverte par la banque ; le jeton à usage unique tiré par Rubaro dit que c'est bien la suite de sa demande."""
    try:
        _terminer(c, request.url.query)
        titre, texte, code = "C'est fait", "Ta banque est reliée. Ferme cet onglet et reviens dans Rubaro : la suite y est déjà.", 200
    except ValueError as e:
        titre, texte, code = "Pas encore", str(e), 400
    return HTMLResponse(f"""<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><meta name="referrer" content="no-referrer">
<title>Rubaro — {titre}</title><link rel="stylesheet" href="/static/css/app.css"></head>
<body><main class="refus"><h1>{titre}</h1><p>{html.escape(texte)}</p></main></body></html>""", status_code=code)
