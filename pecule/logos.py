"""Les logos de banque : des PNG importés par le foyer, avec un nom. Chacun choisit celui qui s'affiche en haut du menu,
à côté de « Pécule » (préférence `logo_banque`), ou aucun."""
from __future__ import annotations

import sqlite3

from . import actions, personnes
from .db import transaction

PREFERENCE = "logo_banque"
TAILLE_MAX = 2 * 1024 * 1024    # octets
COTE_MAX = 1024                 # pixels ; l'écran réduit déjà l'image à 512
NOM_MAX = 60
_PNG = b"\x89PNG\r\n\x1a\n"


def _nom(nom: str) -> str:
    nom = " ".join(nom.split())[:NOM_MAX]
    if not nom:
        raise ValueError("Donne un nom au logo.")
    return nom


def _verifier(image: bytes) -> None:
    if len(image) > TAILLE_MAX:
        raise ValueError("Cette image est trop lourde : 2 Mo au plus.")
    if not image.startswith(_PNG) or image[12:16] != b"IHDR" or len(image) < 33:
        raise ValueError("Cette image n'est pas un PNG lisible.")
    cotes = int.from_bytes(image[16:20], "big"), int.from_bytes(image[20:24], "big")
    if not all(1 <= c <= COTE_MAX for c in cotes):
        raise ValueError(f"Cette image est trop grande : {COTE_MAX} pixels de côté au plus.")


def lister(conn: sqlite3.Connection) -> list[dict]:
    return [dict(r) for r in conn.execute("SELECT id, nom FROM logos ORDER BY nom COLLATE NOCASE, id")]


def image(conn: sqlite3.Connection, id: int) -> bytes | None:
    ligne = conn.execute("SELECT image FROM logos WHERE id = ?", (id,)).fetchone()
    return ligne["image"] if ligne else None


def choisi(conn: sqlite3.Connection, personne_id: int) -> dict | None:
    """Le logo que voit cette personne : {id, nom}, ou None."""
    choix = personnes.preference(conn, personne_id, PREFERENCE)
    return next((x for x in lister(conn) if str(x["id"]) == choix), None)


def _choisir(conn: sqlite3.Connection, personne_id: int, id: int | None) -> None:
    if id is None:
        conn.execute("DELETE FROM preferences WHERE personne_id = ? AND cle = ?", (personne_id, PREFERENCE))
        return
    if not conn.execute("SELECT 1 FROM logos WHERE id = ?", (id,)).fetchone():
        raise ValueError("Ce logo n'existe plus.")
    personnes.definir_preference(conn, personne_id, PREFERENCE, str(id))


def choisir(conn: sqlite3.Connection, personne_id: int, id: int | None) -> None:
    with transaction(conn):
        _choisir(conn, personne_id, id)


def ajouter(conn: sqlite3.Connection, personne_id: int, nom: str, contenu: bytes) -> int:
    """Enregistre un logo et l'affiche pour la personne qui l'importe."""
    nom = _nom(nom)
    _verifier(contenu)
    with transaction(conn):
        id = conn.execute("INSERT INTO logos (nom, image) VALUES (?, ?)", (nom, contenu)).lastrowid
        _choisir(conn, personne_id, id)
        actions.noter(conn, personne_id, "logo importé", nom)
    return id


def renommer(conn: sqlite3.Connection, personne_id: int, id: int, nom: str) -> None:
    nom = _nom(nom)
    with transaction(conn):
        if not conn.execute("UPDATE logos SET nom = ? WHERE id = ?", (nom, id)).rowcount:
            raise ValueError("Ce logo n'existe plus.")
        actions.noter(conn, personne_id, "logo renommé", nom)


def supprimer(conn: sqlite3.Connection, personne_id: int, id: int) -> None:
    with transaction(conn):
        ligne = conn.execute("SELECT nom FROM logos WHERE id = ?", (id,)).fetchone()
        if ligne:
            conn.execute("DELETE FROM logos WHERE id = ?", (id,))
            conn.execute("DELETE FROM preferences WHERE cle = ? AND valeur = ?", (PREFERENCE, str(id)))
            actions.noter(conn, personne_id, "logo supprimé", ligne["nom"])
