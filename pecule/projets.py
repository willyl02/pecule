"""Les projets d'épargne (lot 10) : un but (« Voiture », « Vacances »…), un montant à réunir et, s'il le faut, une
échéance (un mois). Pécule dit ce qui est déjà mis de côté, ce qu'il reste, combien mettre de côté par mois pour
tenir l'échéance et, pour un projet rattaché à un livret, quand il sera atteint au rythme actuel.

Un projet rattaché à un livret prend sa part du solde du livret aujourd'hui : les projets d'un même livret se servent
dans leur ordre, le premier d'abord, jusqu'à sa cible. Le rythme est le versement habituel du livret (voir
`epargne.versement_habituel`), sans les intérêts : le projet arrive au plus tard à la date annoncée. Sans livret, ce
qui est mis de côté se saisit à la main.
"""
from __future__ import annotations

import re
import sqlite3
from datetime import date

from . import actions, epargne
from .db import transaction

MAINTENANT = "strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime')"
_MOIS = re.compile(r"^(\d{4})-(\d{2})$")
NOM_MAX = 60


def _montant(valeur, message: str, *, nul: bool) -> int:
    if isinstance(valeur, bool) or not isinstance(valeur, int) or valeur < 0 or (valeur == 0 and not nul):
        raise ValueError(message)
    return valeur


def _echeance(texte: str | None) -> str | None:
    texte = (texte or "").strip()
    if not texte:
        return None
    m = _MOIS.match(texte)
    if not m or not 1 <= int(m[2]) <= 12 or not 2000 <= int(m[1]) <= 2100:
        raise ValueError("L'échéance est un mois : AAAA-MM.")
    return texte


def _indice(mois: str) -> int:
    """« AAAA-MM » → nombre de mois depuis l'an 0, pour compter les écarts."""
    return int(mois[:4]) * 12 + int(mois[5:7]) - 1


def _mois(indice: int) -> str:
    return f"{indice // 12:04d}-{indice % 12 + 1:02d}"


def enregistrer(conn: sqlite3.Connection, personne_id: int | None, *, id: int | None, nom: str, cible: int,
                echeance: str | None = None, livret_id: int | None = None, mis_de_cote: int = 0) -> int:
    """Crée (id None) ou modifie un projet. `cible` et `mis_de_cote` en centimes ; `echeance` « AAAA-MM » ou None ;
    `mis_de_cote` ne compte que sans livret."""
    nom = " ".join((nom or "").split())
    if not nom:
        raise ValueError("Donne un nom au projet.")
    if len(nom) > NOM_MAX:
        raise ValueError(f"Le nom d'un projet tient en {NOM_MAX} caractères.")
    cible = _montant(cible, "Le montant à réunir est un montant positif.", nul=False)
    mis_de_cote = _montant(mis_de_cote or 0, "Ce qui est mis de côté est un montant positif ou nul.", nul=True)
    echeance = _echeance(echeance)
    with transaction(conn):
        if livret_id is not None and not conn.execute("SELECT 1 FROM livrets WHERE id = ?", (livret_id,)).fetchone():
            raise ValueError("Ce livret n'existe plus.")
        if conn.execute("SELECT 1 FROM projets WHERE lower(nom) = lower(?) AND id IS NOT ?", (nom, id)).fetchone():
            raise ValueError(f"Le projet « {nom} » existe déjà.")
        valeurs = (nom, cible, echeance, livret_id, mis_de_cote)
        if id is None:
            ordre = conn.execute("SELECT coalesce(max(ordre), 0) + 1 FROM projets").fetchone()[0]
            id = conn.execute("INSERT INTO projets (nom, cible, echeance, livret_id, mis_de_cote, ordre, cree_par)"
                              " VALUES (?, ?, ?, ?, ?, ?, ?)", (*valeurs, ordre, personne_id)).lastrowid
            actions.noter(conn, personne_id, "projet d'épargne", nom)
        else:
            if not conn.execute(f"UPDATE projets SET nom = ?, cible = ?, echeance = ?, livret_id = ?, mis_de_cote = ?,"
                                f" modifie_par = ?, modifie_le = {MAINTENANT} WHERE id = ?",
                                (*valeurs, personne_id, id)).rowcount:
                raise ValueError("Ce projet n'existe plus.")
            actions.noter(conn, personne_id, "projet d'épargne modifié", nom)
    return id


def supprimer(conn: sqlite3.Connection, personne_id: int | None, id: int) -> None:
    with transaction(conn):
        ligne = conn.execute("SELECT nom FROM projets WHERE id = ?", (id,)).fetchone()
        if ligne is None:
            return
        conn.execute("DELETE FROM projets WHERE id = ?", (id,))
        actions.noter(conn, personne_id, "projet d'épargne supprimé", ligne["nom"])


def monter(conn: sqlite3.Connection, personne_id: int | None, id: int) -> None:
    """Passe le projet avant le précédent : il se sert avant lui dans le solde d'un livret partagé."""
    with transaction(conn):
        ids = [r[0] for r in conn.execute("SELECT id FROM projets ORDER BY ordre, id")]
        if id not in ids:
            raise ValueError("Ce projet n'existe plus.")
        i = ids.index(id)
        if i == 0:
            return
        ids[i - 1], ids[i] = ids[i], ids[i - 1]
        conn.executemany("UPDATE projets SET ordre = ? WHERE id = ?", [(n, x) for n, x in enumerate(ids, start=1)])
        actions.noter(conn, personne_id, "projets d'épargne réordonnés")


def _nom_livret(livret: dict) -> str:
    return livret["nom"] or f"{livret['titulaire']} – {livret['type'] or livret['sous_categorie']}"


def calculer(conn: sqlite3.Connection, aujourdhui: date) -> dict:
    """Les projets dans leur ordre, chacun avec : `mis_de_cote` (sa part du livret, ou la saisie), `reste`,
    `progression` (0 à 1), `mois_restants` et `mensuel` (à mettre de côté par mois pour tenir l'échéance ; None sans
    échéance, passée ou atteinte), `rythme` (versement habituel du livret par mois, None sans livret),
    `atteint_le` (mois estimé au rythme du livret ; None s'il ne vient pas) et `statut` : « atteint », « passé »
    (échéance dépassée), « dans les temps », « en retard » ou None (rien pour en juger)."""
    livrets = {l["id"]: l for l in epargne.livrets_avec_flux(conn)}
    soldes: dict[int, int] = {}
    rythmes: dict[int, int] = {}
    deja_servi: dict[int, int] = {}      # par livret : la somme des cibles des projets précédents
    courant = _indice(f"{aujourdhui:%Y-%m}")
    liste = []
    for p in conn.execute("SELECT id, nom, cible, echeance, livret_id, mis_de_cote FROM projets ORDER BY ordre, id"):
        livret = livrets.get(p["livret_id"])
        rythme = atteint_le = None
        if livret is not None:
            lid = livret["id"]
            if lid not in soldes:
                soldes[lid] = max(epargne.solde_livret_au(conn, livret, aujourdhui,
                                                          epargne.taux_effectif(conn, livret)), 0)
                rythmes[lid] = epargne.versement_habituel(conn, livret, aujourdhui)
            avant = deja_servi.get(lid, 0)
            mis = min(p["cible"], max(soldes[lid] - avant, 0))
            deja_servi[lid] = avant + p["cible"]
            rythme = rythmes[lid]
            manque = deja_servi[lid] - soldes[lid]       # ce qu'il faut encore verser pour lui et ceux d'avant
            if manque <= 0:
                atteint_le = f"{aujourdhui:%Y-%m}"
            elif rythme > 0:
                atteint_le = _mois(courant + -(-manque // rythme))
        else:
            mis = min(p["mis_de_cote"], p["cible"])
        reste = p["cible"] - mis
        mois_restants = mensuel = None
        if p["echeance"] is not None:
            mois_restants = _indice(p["echeance"]) - courant
            if reste > 0 and mois_restants >= 0:
                mensuel = -(-reste // max(mois_restants, 1))
        if reste == 0:
            statut = "atteint"
        elif mois_restants is not None and mois_restants < 0:
            statut = "passé"
        elif mois_restants is None or livret is None:
            statut = None
        else:
            statut = "dans les temps" if atteint_le is not None and atteint_le <= p["echeance"] else "en retard"
        liste.append({"id": p["id"], "nom": p["nom"], "cible": p["cible"], "echeance": p["echeance"],
                      "livret_id": livret["id"] if livret else None,
                      "livret": _nom_livret(livret) if livret else None,
                      "saisi": p["mis_de_cote"], "mis_de_cote": mis, "reste": reste,
                      "progression": round(mis / p["cible"], 4), "mois_restants": mois_restants, "mensuel": mensuel,
                      "rythme": rythme, "atteint_le": atteint_le if reste > 0 else None, "statut": statut})
    return {"projets": liste,
            "livrets": [{"id": l["id"], "nom": _nom_livret(l)} for l in livrets.values()],
            "totaux": {k: sum(x[k] for x in liste) for k in ("cible", "mis_de_cote", "reste")}
            | {"mensuel": sum(x["mensuel"] or 0 for x in liste)}}
