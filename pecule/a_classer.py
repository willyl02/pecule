"""Classer une opération à la fois : chacune vient avec trois propositions au plus, et ce qui les justifie.

Les propositions, dans l'ordre : ce qu'on a déjà choisi pour le même commerce (les mots du libellé, sans dates ni
références), pour un libellé qui commence pareil, pour une opération du même montant, puis les classements les plus
courants. On peut retenir le choix : une règle est créée, et les autres opérations à classer du même commerce suivent.
"""
from __future__ import annotations

import json
import re
import sqlite3
from collections import Counter, defaultdict

from . import actions, classement, journal
from .db import transaction
from .recurrences import GENERIQUES

PROPOSITIONS = 3
LIMITE = 40
_MOT = re.compile(r"[^\W\d_]{2,}", re.UNICODE)
_SUITE = re.compile(r"\S+")


def cle(libelle: str) -> tuple[str, ...]:
    """Les mots qui disent qui c'est : sans accents, sans chiffres, sans « CB », « PRLV », « SEPA »…"""
    return tuple(m for m in _MOT.findall(classement._normaliser(libelle)) if m not in GENERIQUES)


def mot_cle(libelle: str) -> str:
    """Le mot-clé d'une règle pour ce libellé : sa plus longue suite de mots sans chiffre ni mot passe-partout, telle
    qu'elle y est écrite ; le libellé entier s'il n'en a pas."""
    texte = (libelle or "").strip().upper()
    suites, debut, fin = [], None, None
    for m in _SUITE.finditer(texte):
        if any(c.isdigit() for c in m.group()) or classement._normaliser(m.group()) in GENERIQUES | {""}:
            debut = None
            continue
        debut = m.start() if debut is None else debut
        fin = m.end()
        suites.append(texte[debut:fin])
    meilleure = max(suites, key=len, default="")
    return meilleure if len(meilleure) >= 4 else texte


def _a_classer(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    conn.create_function("non_classee", 2, classement.non_classee, deterministic=True)
    return conn.execute("SELECT id, date, libelle, type, montant, compte, commentaire FROM operations"
                        " WHERE non_classee(categorie, sous_categorie) ORDER BY date DESC, id DESC").fetchall()


def nombre(conn: sqlite3.Connection) -> int:
    conn.create_function("non_classee", 2, classement.non_classee, deterministic=True)
    return conn.execute("SELECT count(*) FROM operations WHERE non_classee(categorie, sous_categorie)").fetchone()[0]


class _Memoire:
    """Ce qui a déjà été classé, par commerce, par premier mot, par montant et en général."""

    def __init__(self, conn: sqlite3.Connection):
        self.par_cle, self.par_mot, self.par_montant = defaultdict(Counter), defaultdict(Counter), defaultdict(Counter)
        self.courants, self.exemple = defaultdict(Counter), {}
        connus = {(c, s) for c, s in conn.execute(
            "SELECT c.nom, s.nom FROM sous_categories s JOIN categories c ON c.id = s.categorie_id")}
        connus |= {(r[0], "") for r in conn.execute("SELECT nom FROM categories")}
        for r in conn.execute("SELECT libelle, type, montant, categorie, sous_categorie FROM operations"
                              " WHERE partage IS NULL ORDER BY date"):
            couple = (r["categorie"] or "", r["sous_categorie"] or "")
            if couple not in connus or classement.non_classee(*couple):
                continue
            mots, type_ = cle(r["libelle"]), r["type"]
            self.courants[type_][couple] += 1
            self.par_montant[type_, r["montant"]][couple] += 1
            self.exemple[type_, r["montant"], couple] = r["libelle"]
            if mots:
                self.par_cle[type_, mots][couple] += 1
                if len(mots[0]) >= 4:
                    self.par_mot[type_, mots[0]][couple] += 1

    def proposer(self, op: sqlite3.Row) -> list[dict]:
        mots, type_ = cle(op["libelle"]), op["type"]
        trouves: dict[tuple[str, str], str] = {}

        def ajouter(compte: Counter, raison) -> None:
            for couple, n in compte.most_common():
                if len(trouves) < PROPOSITIONS:
                    trouves.setdefault(couple, raison(couple, n))

        if mots:
            ajouter(self.par_cle[type_, mots], lambda _, n: f"Même libellé, {n} fois déjà")
            ajouter(self.par_mot[type_, mots[0]], lambda _, n: f"Commence aussi par « {mots[0].capitalize()} »")
        if op["montant"] >= 500:
            ajouter(self.par_montant[type_, op["montant"]],
                    lambda couple, _: f"Même montant que « {self.exemple[type_, op['montant'], couple]} »")
        ajouter(self.courants[type_], lambda *_: "Souvent utilisée")
        return [{"categorie": c, "sous_categorie": s, "raison": r} for (c, s), r in trouves.items()]


def lister(conn: sqlite3.Connection, limite: int = LIMITE) -> dict:
    """Les opérations à classer, les plus récentes d'abord ; `semblables` : combien d'autres ont le même commerce."""
    lignes = _a_classer(conn)
    memoire = _Memoire(conn) if lignes else None
    cles = {r["id"]: (r["type"], mot_cle(r["libelle"])) for r in lignes}
    pareilles = Counter((t, m) for r in lignes for t, m in {cles[r["id"]]})
    return {"total": len(lignes), "lignes": [
        {**dict(r), "mot_cle": cles[r["id"]][1], "semblables": pareilles[cles[r["id"]]] - 1,
         "propositions": memoire.proposer(r)} for r in lignes[:limite]]}


def classer(conn: sqlite3.Connection, personne_id: int | None, op_id: int, categorie: str, sous_categorie: str = "",
            retenir: bool = False) -> dict:
    """Classe l'opération ; `retenir` crée la règle de son commerce et classe de même les autres à classer. Rend les
    opérations changées et la règle créée, de quoi revenir en arrière."""
    if classement.non_classee(categorie, sous_categorie):
        raise ValueError("Choisis une catégorie.")
    with transaction(conn):
        op = journal.modifier(conn, personne_id, op_id, {"categorie": categorie, "sous_categorie": sous_categorie})
        ids, regle = [op_id], None
        if retenir:
            mot = mot_cle(op["libelle"])
            connue = classement._regle_par_mot(conn, mot)
            if connue is None:
                regle = classement.enregistrer_regle(conn, personne_id, id=None, mot_cle=mot, categorie=op["categorie"],
                                                     sous_categorie=op["sous_categorie"])
            autres = [r["id"] for r in _a_classer(conn) if r["type"] == op["type"] and mot in r["libelle"].upper()]
            conn.execute("UPDATE operations SET categorie = ?, sous_categorie = ?, modifie_par = ?, modifie_le = "
                         f"{journal.MAINTENANT} WHERE id IN (SELECT value FROM json_each(?))",
                         (op["categorie"], op["sous_categorie"], personne_id, json.dumps(autres)))
            ids += autres
    return {"ids": ids, "regle_id": regle, "restent": nombre(conn)}


def annuler(conn: sqlite3.Connection, personne_id: int | None, ids: list[int], regle_id: int | None = None) -> dict:
    """Le dernier classement est défait : ces opérations redeviennent à classer, et sa règle disparaît."""
    with transaction(conn):
        conn.execute("UPDATE operations SET categorie = ?, sous_categorie = ?, classee_main = 0, modifie_par = ?,"
                     f" modifie_le = {journal.MAINTENANT} WHERE id IN (SELECT value FROM json_each(?))",
                     (*classement.A_CLASSER, personne_id, json.dumps([int(i) for i in ids])))
        if regle_id is not None:
            classement.supprimer_regle(conn, personne_id, regle_id)
        actions.noter(conn, personne_id, "classement annulé", f"{len(ids)} opération{'s' if len(ids) > 1 else ''}")
    return {"restent": nombre(conn)}
