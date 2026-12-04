"""Chaque requête : hôte autorisé, en-tête X-Pecule pour toute modification, identité de la personne.

- L'en-tête Host doit être 127.0.0.1, localhost, ::1 ou le nom Tailscale du PC (meta « nom_tailscale ») :
  une page piégée qui ferait pointer son propre nom vers 127.0.0.1 (« DNS rebinding ») est refusée (400).
- Une requête qui modifie quelque chose (/api, autre que GET) doit porter « X-Pecule: 1 », qu'un formulaire
  d'un autre site ne peut pas ajouter sans l'accord du navigateur (403 sinon).
- Derrière « tailscale serve », la requête vient elle aussi de 127.0.0.1 mais avec le nom Tailscale en Host :
  elle n'est « locale » (personne « ce PC ») que si le Host est local ET la connexion vient du PC.
"""
from __future__ import annotations

import asyncio
import html
import ipaddress
import sqlite3
import time

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse

from .. import db, sauvegardes
from ..personnes import HOTES_LOCAUX, Personne, identifier

NOMS_LOCAUX = frozenset({"127.0.0.1", "localhost", "::1"})
METHODES_SURES = frozenset({"GET", "HEAD", "OPTIONS"})
# Ce qu'on peut faire en mode installation (aucune personne encore) : se présenter, créer la première personne,
# et laisser l'installateur fermer Pécule avant de le remplacer.
OUVERT_EN_INSTALLATION = frozenset({("GET", "/api/moi"), ("GET", "/api/navigation"), ("POST", "/api/personnes"),
                                    ("POST", "/api/app/quitter")})
ATTENTE_RESTAURATION = 60  # secondes


def nom_hote(entete: str | None) -> str:
    """« 127.0.0.1:8771 » → « 127.0.0.1 » ; « [::1]:8771 » → « ::1 » ; en minuscules, sans point final."""
    hote = (entete or "").strip().lower()
    if hote.startswith("["):
        return hote[1:].split("]", 1)[0]
    if hote.count(":") == 1:
        hote = hote.rsplit(":", 1)[0]
    return hote.rstrip(".")


def nom_tailscale(conn: sqlite3.Connection) -> str | None:
    ligne = conn.execute("SELECT valeur FROM meta WHERE cle = 'nom_tailscale'").fetchone()
    return nom_hote(ligne["valeur"]) if ligne and ligne["valeur"] else None


def _ip_client(request: Request) -> str:
    ip = request.client.host if request.client else ""
    try:
        return str(ipaddress.ip_address(ip))
    except ValueError:
        return ip


def _refus_page(login: str | None) -> HTMLResponse:
    if login:
        raison = (f"Ton identité Tailscale <b>{html.escape(login)}</b> n'est pas encore connue de Pécule.</p>"
                  "<p>Demande à la personne qui utilise Pécule sur le PC de l'ajouter dans "
                  "<b>Réglages → Personnes</b>, puis recharge cette page.")
    else:
        raison = ("Pécule ne s'ouvre que sur le PC où il est installé, ou depuis un appareil du réseau "
                  "Tailscale du foyer connecté avec un compte que Pécule connaît.")
    corps = f"""<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Pécule — accès refusé</title>
<link rel="stylesheet" href="/static/css/app.css"></head>
<body><main class="refus"><h1>Pécule</h1><p>{raison}</p></main></body></html>"""
    return HTMLResponse(corps, status_code=403)


def installer(app: FastAPI) -> None:
    @app.middleware("http")
    async def garde(request: Request, call_next):
        chemin = request.url.path
        api = chemin.startswith("/api/")
        # Une restauration recopie toute la base : on attend qu'elle soit finie avant de l'ouvrir
        limite = time.monotonic() + ATTENTE_RESTAURATION
        while sauvegardes.VERROU.locked():
            if time.monotonic() > limite:
                return PlainTextResponse("Pécule restaure une sauvegarde : réessaie dans un instant.", status_code=503)
            await asyncio.sleep(0.05)
        conn = db.connecter(request.app.state.chemin_base)
        try:
            hote = nom_hote(request.headers.get("host"))
            if hote not in NOMS_LOCAUX and hote != nom_tailscale(conn):
                return PlainTextResponse("Hôte refusé.", status_code=400)
            if api and request.method not in METHODES_SURES and request.headers.get("x-pecule") != "1":
                return JSONResponse({"detail": "En-tête X-Pecule manquant."}, status_code=403)
            ip = _ip_client(request)
            local = hote in NOMS_LOCAUX and ip in HOTES_LOCAUX
            login = (request.headers.get("tailscale-user-login") or "").strip() or None
            # Host local : c'est l'adresse de la connexion qui dit si l'on est sur le PC ; Host Tailscale : jamais local
            qui = identifier(conn, hote=ip if hote in NOMS_LOCAUX else hote, login_tailscale=login)
            request.state.conn = conn
            request.state.personne = qui
            request.state.login = login
            request.state.local = local and not login
            if chemin.startswith("/static/"):
                return await call_next(request)
            if qui is None:
                if api:
                    return JSONResponse({"detail": "Accès refusé : identité inconnue de Pécule."}, status_code=403)
                return _refus_page(login)
            if qui == "installation" and api and (request.method, chemin) not in OUVERT_EN_INSTALLATION:
                return JSONResponse({"detail": "Crée d'abord la première personne."}, status_code=403)
            return await call_next(request)
        finally:
            conn.close()

    @app.exception_handler(ValueError)
    async def valeur_refusee(request: Request, exc: ValueError):
        return JSONResponse({"detail": str(exc)}, status_code=400)


def conn(request: Request) -> sqlite3.Connection:
    return request.state.conn


def personne(request: Request) -> Personne:
    qui = request.state.personne
    if not isinstance(qui, Personne):
        raise HTTPException(403, "Accès refusé.")
    return qui


def personne_ou_installation(request: Request) -> Personne | None:
    """La personne connectée, ou None en mode installation (création de la première personne)."""
    qui = request.state.personne
    if qui == "installation":
        return None
    return personne(request)
