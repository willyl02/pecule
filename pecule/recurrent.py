"""Charges et revenus récurrents : la liste, la saisie, le coût annuel et la synthèse par catégorie
(docs/reference/recurrent.md § 1 et 2). Les paiements échelonnés comptent dans la synthèse pour leurs échéances de
l'année (ils n'occupent plus de ligne de charge).
"""
from __future__ import annotations

import sqlite3

from . import actions, doublons
from .argent import diviser
from .db import transaction
from .echeancier import echeances_echelonne, libelle_echelonne, periodicites

QUOI = ("charges", "revenus")
MAINTENANT = "strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime')"
CHAMPS = {
    "charges": ("libelle", "categorie", "sous_categorie", "montant", "periodicite", "jour", "commentaire", "projection",
                "prevision", "libelle_bancaire", "premier_mois", "livret_id"),
    "revenus": ("libelle", "categorie", "sous_categorie", "montant", "periodicite", "jour", "commentaire",
                "projection"),
}
# Ce qu'une ligne lue contient en plus de ses champs : renvoyé tel quel par l'interface, ignoré à l'écriture.
LECTURE_SEULE = {"id", "doublon_verifie", "ordre", "cree_par", "cree_le", "modifie_par", "modifie_le", "cree_par_nom",
                 "modifie_par_nom", "occurrences", "cout_annuel", "cout_mensuel", "alertes"}
_NOM = {"charges": ("charge", "La charge"), "revenus": ("revenu", "Le revenu")}


def _quoi(quoi: str) -> str:
    if quoi not in QUOI:
        raise ValueError(f"Récurrent : quoi = charges ou revenus, pas « {quoi} ».")
    return quoi


def cout_annuel(montant: int | None, occurrences: int | None) -> int | None:
    """Montant par échéance × occurrences par an ; vide si l'un manque."""
    if montant is None or not occurrences:
        return None
    return montant * occurrences


def lister(conn: sqlite3.Connection, quoi: str) -> list[dict]:
    connues = periodicites(conn)
    alertes = doublons.alertes(conn) if quoi == "charges" else {}
    lignes = []
    for r in conn.execute(f"SELECT t.*, pc.nom AS cree_par_nom, pm.nom AS modifie_par_nom FROM {_quoi(quoi)} t"
                          " LEFT JOIN personnes pc ON pc.id = t.cree_par LEFT JOIN personnes pm ON pm.id = t.modifie_par"
                          " ORDER BY t.ordre, t.id"):
        ligne = dict(r)
        periodicite = connues.get(ligne["periodicite"])
        ligne["occurrences"] = periodicite["occurrences"] if periodicite else None
        ligne["cout_annuel"] = cout_annuel(ligne["montant"], ligne["occurrences"])
        ligne["cout_mensuel"] = None if ligne["cout_annuel"] is None else diviser(ligne["cout_annuel"], 12)
        if quoi == "charges":
            ligne["alertes"] = alertes.get(ligne["id"], [])
        for case in ("projection", "prevision", "doublon_verifie"):
            if case in ligne:
                ligne[case] = bool(ligne[case])
        lignes.append(ligne)
    return lignes


def _entier(valeur, nom: str, bas: int, haut: int | None) -> int | None:
    if valeur is None or valeur == "":
        return None
    if isinstance(valeur, bool) or not isinstance(valeur, int) or valeur < bas or (haut is not None and valeur > haut):
        borne = f"de {bas} à {haut}" if haut is not None else f"positif"
        raise ValueError(f"Le {nom} va {borne}." if haut is not None else f"Le {nom} doit être {borne}.")
    return valeur


def _valider(conn: sqlite3.Connection, champ: str, valeur) -> object:
    if champ == "libelle":
        texte = " ".join(str(valeur or "").split())
        if not texte:
            raise ValueError("Donne un libellé.")
        return texte
    if champ == "montant":
        return _entier(valeur, "montant (en centimes)", 0, None)
    if champ == "jour":
        return _entier(valeur, "jour de prélèvement", 1, 31)
    if champ == "premier_mois":
        return _entier(valeur, "1er mois", 1, 12)
    if champ in ("projection", "prevision"):
        if not isinstance(valeur, bool) and valeur not in (0, 1):
            raise ValueError(f"« {champ.capitalize()} » vaut oui ou non.")
        return int(valeur)
    if champ == "periodicite":
        nom = str(valeur or "").strip()
        if nom and not conn.execute("SELECT 1 FROM periodicites WHERE nom = ?", (nom,)).fetchone():
            raise ValueError(f"Périodicité inconnue : « {nom} ». Ajoute-la dans Réglages → Périodicités.")
        return nom
    if champ == "livret_id":
        if valeur is None or valeur == "":
            return None
        if isinstance(valeur, bool) or not isinstance(valeur, int) or not conn.execute(
                "SELECT 1 FROM livrets WHERE id = ?", (valeur,)).fetchone():
            raise ValueError("Ce livret n'existe plus.")
        return valeur
    if champ == "commentaire":
        return str(valeur or "").strip()
    return " ".join(str(valeur or "").split())


def enregistrer(conn: sqlite3.Connection, personne_id: int | None, quoi: str, *, id: int | None, champs: dict) -> int:
    """Crée (id None) ou modifie une charge ou un revenu ; une modification ne touche que les champs donnés."""
    permis = CHAMPS[_quoi(quoi)]
    inconnus = [c for c in champs if c not in permis and c not in LECTURE_SEULE]
    if inconnus:
        raise ValueError(f"Champ inconnu : {', '.join(inconnus)}.")
    valeurs = {c: _valider(conn, c, v) for c, v in champs.items() if c in permis}
    nom, article = _NOM[quoi]
    with transaction(conn):
        if id is None:
            if "libelle" not in valeurs:
                raise ValueError("Donne un libellé.")
            ordre = conn.execute(f"SELECT coalesce(max(ordre), 0) + 1 FROM {quoi}").fetchone()[0]
            colonnes = [*valeurs, "ordre", "cree_par"]
            id = conn.execute(f"INSERT INTO {quoi} ({', '.join(colonnes)}) VALUES ({', '.join('?' * len(colonnes))})",
                              (*valeurs.values(), ordre, personne_id)).lastrowid
            actions.noter(conn, personne_id, f"{nom} créé{'e' if quoi == 'charges' else ''}", valeurs["libelle"])
            return id
        if not valeurs:
            return id
        affectations = ", ".join(f"{c} = ?" for c in valeurs)
        if conn.execute(f"UPDATE {quoi} SET {affectations}, modifie_par = ?, modifie_le = {MAINTENANT} WHERE id = ?",
                        (*valeurs.values(), personne_id, id)).rowcount == 0:
            raise ValueError(f"{article} n'existe plus.")
        libelle = conn.execute(f"SELECT libelle FROM {quoi} WHERE id = ?", (id,)).fetchone()[0]
        actions.noter(conn, personne_id, f"{nom} modifié{'e' if quoi == 'charges' else ''}", libelle)
    return id


def supprimer(conn: sqlite3.Connection, personne_id: int | None, quoi: str, id: int) -> None:
    nom, _ = _NOM[_quoi(quoi)]
    with transaction(conn):
        ligne = conn.execute(f"SELECT libelle FROM {quoi} WHERE id = ?", (id,)).fetchone()
        if ligne:
            conn.execute(f"DELETE FROM {quoi} WHERE id = ?", (id,))
            actions.noter(conn, personne_id, f"{nom} supprimé{'e' if quoi == 'charges' else ''}", ligne["libelle"])


def synthese(conn: sqlite3.Connection, annee: int) -> dict:
    """Le socle des charges de l'année : coût annuel des charges, plus les échéances d'échelonnés qui tombent dans
    l'année ; par catégorie (décroissant) et les douze plus lourdes."""
    postes = [{"libelle": c["libelle"], "categorie": c["categorie"], "annuel": c["cout_annuel"] or 0,
               "origine": "charge"} for c in lister(conn, "charges")]
    for e in conn.execute("SELECT * FROM echelonnes ORDER BY premiere_echeance, id"):
        annuel = sum(m for jour, m in echeances_echelonne(dict(e)) if jour.year == annee)
        if annuel:
            postes.append({"libelle": libelle_echelonne(dict(e)), "categorie": e["categorie"], "annuel": annuel,
                           "origine": "echelonne"})
    total = sum(p["annuel"] for p in postes)
    par_categorie: dict[str, int] = {}
    for p in postes:
        par_categorie[p["categorie"]] = par_categorie.get(p["categorie"], 0) + p["annuel"]
    return {"total_annuel": total, "total_mensuel": diviser(total, 12),
            "par_categorie": [{"categorie": c, "annuel": a} for c, a in
                              sorted(par_categorie.items(), key=lambda x: (-x[1], x[0])) if a],
            "plus_lourdes": sorted((p for p in postes if p["annuel"]), key=lambda p: -p["annuel"])[:12]}


def charges_fixes_annuelles(conn: sqlite3.Connection, annee: int) -> int:
    return synthese(conn, annee)["total_annuel"]


def total_revenus_annuel(conn: sqlite3.Connection) -> int:
    return sum(r["cout_annuel"] or 0 for r in lister(conn, "revenus"))
