"""Le patrimoine (spec lot 6 § 6.4) : comptes courants, livrets, biens et dettes, un point par fin de mois du premier
mois du journal au dernier relevé. Seuls les biens et les dettes se saisissent (valeurs datées, en ligne droite entre
deux dates) ; comptes et livrets se recalculent à partir du journal et de la page Épargne.
"""
from __future__ import annotations

import calendar
import sqlite3
from datetime import date
from decimal import Decimal
from itertools import pairwise

from . import actions, epargne
from .argent import arrondir
from .db import transaction
from .journal import derniere_date
from .tableau_de_bord import solde_au

MAINTENANT = "strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime')"
GENRES = ("bien", "dette")
ACTIONS = ("élément du patrimoine", "élément du patrimoine supprimé", "valeur du patrimoine",
           "valeur du patrimoine supprimée")


# --- saisie ----------------------------------------------------------------------------------------------------------

def enregistrer_element(conn: sqlite3.Connection, personne_id: int | None, *, id: int | None, nom: str,
                        genre: str) -> int:
    """Crée (id None) ou modifie un bien ou une dette ; le nom est unique (sans tenir compte des majuscules)."""
    nom = " ".join((nom or "").split())
    if not nom:
        raise ValueError("Donne un nom au bien ou à la dette.")
    if genre not in GENRES:
        raise ValueError("Un élément du patrimoine est un bien ou une dette.")
    with transaction(conn):
        if conn.execute("SELECT 1 FROM patrimoine_elements WHERE lower(nom) = lower(?) AND id IS NOT ?",
                        (nom, id)).fetchone():
            raise ValueError(f"« {nom} » existe déjà dans le patrimoine.")
        if id is None:
            ordre = conn.execute("SELECT coalesce(max(ordre), 0) + 1 FROM patrimoine_elements").fetchone()[0]
            id = conn.execute("INSERT INTO patrimoine_elements (nom, genre, ordre, cree_par) VALUES (?, ?, ?, ?)",
                              (nom, genre, ordre, personne_id)).lastrowid
        elif not conn.execute(f"UPDATE patrimoine_elements SET nom = ?, genre = ?, modifie_par = ?,"
                              f" modifie_le = {MAINTENANT} WHERE id = ?", (nom, genre, personne_id, id)).rowcount:
            raise ValueError("Cet élément n'existe plus.")
        actions.noter(conn, personne_id, ACTIONS[0], f"{nom} ({genre})")
    return id


def supprimer_element(conn: sqlite3.Connection, personne_id: int | None, id: int) -> None:
    """L'élément et ses valeurs."""
    with transaction(conn):
        ligne = conn.execute("SELECT nom FROM patrimoine_elements WHERE id = ?", (id,)).fetchone()
        if ligne is None:
            return
        conn.execute("DELETE FROM patrimoine_elements WHERE id = ?", (id,))
        actions.noter(conn, personne_id, ACTIONS[1], ligne["nom"])


def _jour(texte) -> date:
    try:
        if not isinstance(texte, str) or len(texte) != 10:
            raise ValueError
        return date.fromisoformat(texte)
    except ValueError:
        raise ValueError("Date invalide (AAAA-MM-JJ).") from None


def _element(conn: sqlite3.Connection, element_id: int) -> sqlite3.Row:
    ligne = conn.execute("SELECT nom FROM patrimoine_elements WHERE id = ?", (element_id,)).fetchone()
    if ligne is None:
        raise ValueError("Cet élément n'existe plus.")
    return ligne


def enregistrer_valeur(conn: sqlite3.Connection, personne_id: int | None, element_id: int, *, date: str,
                       valeur: int) -> None:
    """La valeur de l'élément à une date (centimes, une dette en positif) ; remplace celle du même jour."""
    jour = _jour(date)
    if isinstance(valeur, bool) or not isinstance(valeur, int) or valeur < 0:
        raise ValueError("La valeur est positive ou nulle (une dette se saisit en positif).")
    with transaction(conn):
        nom = _element(conn, element_id)["nom"]
        conn.execute("INSERT INTO patrimoine_valeurs (element_id, date, valeur) VALUES (?, ?, ?)"
                     " ON CONFLICT (element_id, date) DO UPDATE SET valeur = excluded.valeur",
                     (element_id, jour.isoformat(), valeur))
        conn.execute(f"UPDATE patrimoine_elements SET modifie_par = ?, modifie_le = {MAINTENANT} WHERE id = ?",
                     (personne_id, element_id))
        actions.noter(conn, personne_id, ACTIONS[2], f"{nom} au {jour:%d/%m/%Y}")


def supprimer_valeur(conn: sqlite3.Connection, personne_id: int | None, element_id: int, date: str) -> None:
    jour = _jour(date)
    with transaction(conn):
        nom = _element(conn, element_id)["nom"]
        if conn.execute("DELETE FROM patrimoine_valeurs WHERE element_id = ? AND date = ?",
                        (element_id, jour.isoformat())).rowcount:
            actions.noter(conn, personne_id, ACTIONS[3], f"{nom} au {jour:%d/%m/%Y}")


# --- calcul ----------------------------------------------------------------------------------------------------------

def valeur_au(points: list[tuple[date, int]], jour: date) -> int | None:
    """La valeur au jour donné : None avant le premier point, la dernière après le dernier, en ligne droite entre
    deux points (au jour près, arrondie au centime)."""
    if not points or jour < points[0][0]:
        return None
    for (d0, v0), (d1, v1) in pairwise(points):
        if d0 <= jour < d1:
            return arrondir(Decimal(v0) + Decimal(v1 - v0) * (jour - d0).days / (d1 - d0).days)
    return points[-1][1]


def elements(conn: sqlite3.Connection) -> list[dict]:
    """Les biens et les dettes saisis, avec leurs valeurs datées."""
    liste = []
    for e in conn.execute("SELECT id, nom, genre FROM patrimoine_elements ORDER BY ordre, id"):
        valeurs = [dict(v) for v in conn.execute("SELECT date, valeur FROM patrimoine_valeurs WHERE element_id = ?"
                                                 " ORDER BY date", (e["id"],))]
        liste.append({"id": e["id"], "nom": e["nom"], "genre": e["genre"], "valeurs": valeurs,
                         "derniere": valeurs[-1] if valeurs else None})
    return liste


def calculer(conn: sqlite3.Connection) -> dict:
    """Le patrimoine mois par mois (centimes) ; net = comptes + livrets + biens − dettes."""
    saisis = elements(conn)
    courants = [r["nom"] for r in conn.execute("SELECT nom FROM comptes WHERE nature = 'courant' ORDER BY ordre, nom")]
    avec_depart = {r["compte"] for r in conn.execute("SELECT compte FROM rapprochements")}
    au = derniere_date(conn)
    premiere = conn.execute("SELECT min(date) FROM operations").fetchone()[0]
    resultat = {"mois": [], "actuel": None, "evolution": None, "elements": saisis,
                "comptes_sans_depart": [c for c in courants if c not in avec_depart], "au": au}
    if not au or not premiere:
        return resultat
    fin = date.fromisoformat(au[:10])
    livrets = [(l, epargne.taux_effectif(conn, l)) for l in epargne.livrets_avec_flux(conn)]
    series = [(e["genre"], [(date.fromisoformat(v["date"]), v["valeur"]) for v in e["valeurs"]]) for e in saisis]
    a, m = int(premiere[:4]), int(premiere[5:7])
    while (a, m) <= (fin.year, fin.month):
        jour = min(date(a, m, calendar.monthrange(a, m)[1]), fin)
        lendemain = date.fromordinal(jour.toordinal() + 1)
        comptes = sum(solde_au(conn, c, lendemain) for c in courants)
        en_livrets = sum(epargne.solde_livret_au(conn, l, jour, t) for l, t in livrets)
        biens = sum(valeur_au(p, jour) or 0 for g, p in series if g == "bien")
        dettes = sum(valeur_au(p, jour) or 0 for g, p in series if g == "dette")
        resultat["mois"].append({"mois": f"{a:04d}-{m:02d}", "date": jour.isoformat(), "comptes": comptes,
                                 "livrets": en_livrets, "biens": biens, "dettes": dettes,
                                 "net": comptes + en_livrets + biens - dettes})
        a, m = (a + 1, 1) if m == 12 else (a, m + 1)
    points = resultat["mois"]
    resultat["actuel"] = points[-1]
    if len(points) > 1:
        dernier = points[-1]["mois"]
        un_an_avant = f"{int(dernier[:4]) - 1:04d}{dernier[4:]}"
        reference = next((p for p in points if p["mois"] == un_an_avant), points[0])
        resultat["evolution"] = {"depuis": reference["mois"], "ecart": points[-1]["net"] - reference["net"]}
    return resultat
