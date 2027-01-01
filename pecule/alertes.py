"""Les alertes que chacun veut voir (Réglages → Alertes) : jusqu'à quand regarder un découvert à venir, et ce que
« À traiter », la cloche et les bandeaux du Tableau de bord signalent. Le choix ne vaut que pour la personne qui l'a fait.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import date

from . import personnes, projection

PREFERENCE = "alertes"
JAMAIS = "jamais"
DECOUVERT = ("0", "1", "3", "12", JAMAIS)     # jusqu'à combien de mois après le mois en cours
PAR_DEFAUT = "1"                              # le mois en cours et le suivant : au-delà, la prévision a le temps de changer
# ce qui se masque → le début des clés d'« À traiter » ; un rappel écrit à la main ou une garantie se montrent toujours
GENRES = {"import": ("import",), "classer": ("classer",), "attendues": ("attendues",), "ecart": ("ecart",), "abonnement": ("abonnement",),
          "depense": ("depense",), "solde": ("solde",), "patrimoine": ("valeur", "dette"), "banque": ("banque",)}


def valider(donnee) -> dict:
    if not isinstance(donnee, dict) or donnee.get("decouvert") not in DECOUVERT or not isinstance(donnee.get("masquees"), list):
        raise ValueError("Ce réglage des alertes n'est pas lisible.")
    if inconnues := [x for x in donnee["masquees"] if x not in GENRES]:
        raise ValueError(f"Alerte inconnue : {inconnues[0]}.")
    return {"decouvert": donnee["decouvert"], "masquees": [g for g in GENRES if g in donnee["masquees"]]}


def lire(conn: sqlite3.Connection, personne_id: int | None) -> dict:
    try:
        return valider(json.loads(personnes.preference(conn, personne_id, PREFERENCE) or "")) if personne_id else valider(None)
    except ValueError:
        return {"decouvert": PAR_DEFAUT, "masquees": []}


def montre(conn: sqlite3.Connection, personne_id: int | None, cle: str) -> bool:
    """Une ligne d'« À traiter » (`cle` : « classer:3 ») est-elle voulue ?"""
    return not any(cle.split(":")[0] in GENRES[g] for g in lire(conn, personne_id)["masquees"])


def decouvert(conn: sqlite3.Connection, compte: str | None, aujourdhui: date, personne_id: int | None) -> dict | None:
    """Le premier découvert prévu, s'il tombe dans les mois que la personne surveille."""
    horizon = lire(conn, personne_id)["decouvert"]
    if horizon == JAMAIS or not (a := projection.alerte_decouvert(conn, compte, aujourdhui)):
        return None
    dans = (int(a["mois"][:4]) - aujourdhui.year) * 12 + int(a["mois"][5:7]) - aujourdhui.month
    return a if dans <= int(horizon) else None
