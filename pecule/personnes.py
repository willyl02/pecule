"""Les personnes du foyer, leurs identités Tailscale et leurs préférences d'affichage.

Qui est connecté :
- la requête porte une identité Tailscale (elle passe par « tailscale serve ») : la personne associée
  à cette identité, sinon personne (refus) ;
- elle n'en porte pas et vient du PC lui-même : la personne « ce PC » ; tant qu'aucune personne
  n'existe, le mode « installation » (on crée la première) ;
- sinon : personne (refus).
"""
from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from typing import Literal
from urllib.parse import urlsplit

from .db import transaction

HOTES_LOCAUX = frozenset({"127.0.0.1", "::1"})


@dataclass(frozen=True)
class Personne:
    id: int
    nom: str


def _normaliser_login(login: str) -> str:
    return login.strip().lower()


def identifier(conn: sqlite3.Connection, *, hote: str, login_tailscale: str | None
               ) -> Personne | None | Literal["installation"]:
    login = _normaliser_login(login_tailscale or "")
    if login:
        ligne = conn.execute("SELECT p.id, p.nom FROM identites i JOIN personnes p ON p.id = i.personne_id"
                             " WHERE i.login = ?", (login,)).fetchone()
        return Personne(ligne["id"], ligne["nom"]) if ligne else None
    if hote not in HOTES_LOCAUX:
        return None
    ligne = conn.execute("SELECT id, nom FROM personnes WHERE ce_pc = 1 ORDER BY id LIMIT 1").fetchone()
    if ligne:
        return Personne(ligne["id"], ligne["nom"])
    if conn.execute("SELECT count(*) FROM personnes").fetchone()[0] == 0:
        return "installation"
    return None


def lister(conn: sqlite3.Connection) -> list[dict]:
    logins: dict[int, list[str]] = {}
    for r in conn.execute("SELECT personne_id, login FROM identites ORDER BY login"):
        logins.setdefault(r["personne_id"], []).append(r["login"])
    return [{"id": r["id"], "nom": r["nom"], "ce_pc": bool(r["ce_pc"]), "logins": logins.get(r["id"], [])}
            for r in conn.execute("SELECT id, nom, ce_pc FROM personnes ORDER BY id")]


def enregistrer(conn: sqlite3.Connection, *, id: int | None, nom: str, logins: list[str], ce_pc: bool) -> int:
    """Crée (id=None) ou modifie une personne ; ses identités Tailscale sont remplacées par `logins`.
    Une seule personne est « ce PC », et il en faut toujours une."""
    nom = " ".join(nom.split())
    if not nom:
        raise ValueError("Donne un nom à la personne.")
    propres = sorted({_normaliser_login(x) for x in logins if _normaliser_login(x)})
    with transaction(conn):
        homonyme = conn.execute("SELECT id FROM personnes WHERE lower(nom) = lower(?) AND id IS NOT ?",
                                (nom, id)).fetchone()
        if homonyme:
            raise ValueError(f"« {nom} » existe déjà.")
        for login in propres:
            pris = conn.execute("SELECT p.nom FROM identites i JOIN personnes p ON p.id = i.personne_id"
                                " WHERE i.login = ? AND p.id IS NOT ?", (login, id)).fetchone()
            if pris:
                raise ValueError(f"L'identifiant {login} est déjà celui de {pris['nom']}.")
        if id is None:
            id = conn.execute("INSERT INTO personnes (nom, ce_pc) VALUES (?, ?)", (nom, int(ce_pc))).lastrowid
        elif conn.execute("UPDATE personnes SET nom = ?, ce_pc = ? WHERE id = ?", (nom, int(ce_pc), id)).rowcount == 0:
            raise ValueError("Cette personne n'existe plus.")
        if ce_pc:
            conn.execute("UPDATE personnes SET ce_pc = 0 WHERE id <> ?", (id,))
        if conn.execute("SELECT count(*) FROM personnes WHERE ce_pc = 1").fetchone()[0] == 0:
            raise ValueError("Une personne doit être « ce PC » : celle qui utilise Rubaro directement sur le PC.")
        conn.execute("DELETE FROM identites WHERE personne_id = ?", (id,))
        conn.executemany("INSERT INTO identites (login, personne_id) VALUES (?, ?)", [(x, id) for x in propres])
    return id


def supprimer(conn: sqlite3.Connection, id: int) -> None:
    with transaction(conn):
        ligne = conn.execute("SELECT ce_pc FROM personnes WHERE id = ?", (id,)).fetchone()
        if ligne is None:
            return
        if ligne["ce_pc"]:
            raise ValueError("On ne supprime pas la personne « ce PC » : désigne d'abord quelqu'un d'autre.")
        conn.execute("DELETE FROM personnes WHERE id = ?", (id,))


def preference(conn: sqlite3.Connection, personne_id: int, cle: str, defaut: str | None = None) -> str | None:
    ligne = conn.execute("SELECT valeur FROM preferences WHERE personne_id = ? AND cle = ?",
                         (personne_id, cle)).fetchone()
    return ligne["valeur"] if ligne else defaut


def preferences(conn: sqlite3.Connection, personne_id: int) -> dict[str, str]:
    return {r["cle"]: r["valeur"] for r in conn.execute(
        "SELECT cle, valeur FROM preferences WHERE personne_id = ? ORDER BY cle", (personne_id,))}


def adresse_web(texte: str) -> str:
    """L'adresse du site de la banque : https seulement, sans identifiant dedans."""
    adresse = texte.strip()
    if "://" not in adresse and ":" not in adresse:
        adresse = f"https://{adresse}"
    try:
        morceaux = urlsplit(adresse)
        bonne = morceaux.scheme == "https" and "." in (morceaux.hostname or "") and "@" not in morceaux.netloc
    except ValueError:
        bonne = False
    if not bonne or len(adresse) > 500 or any(x.isspace() for x in adresse):
        raise ValueError("Cette adresse ne va pas : colle celle du site de ta banque, qui commence par https://.")
    return adresse


def temps_travail(texte: str) -> str:
    """Le salaire net par mois (centimes) et les heures par semaine, pour lire une dépense en temps de travail."""
    try:
        donnee = json.loads(texte)
        salaire, heures = donnee["salaire"], donnee["heures"]
        bon = type(salaire) is int and 0 < salaire <= 10 ** 8 and type(heures) in (int, float) and 1 <= heures <= 80
    except (ValueError, TypeError, KeyError):
        bon = False
    if not bon:
        raise ValueError("Donne un salaire net par mois et des heures par semaine, entre 1 et 80.")
    return json.dumps({"salaire": salaire, "heures": heures}, separators=(",", ":"))


def definir_preference(conn: sqlite3.Connection, personne_id: int, cle: str, valeur: str | None) -> None:
    conn.execute("INSERT INTO preferences (personne_id, cle, valeur) VALUES (?, ?, ?)"
                 " ON CONFLICT (personne_id, cle) DO UPDATE SET valeur = excluded.valeur",
                 (personne_id, cle, valeur))
