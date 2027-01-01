"""Référentiels : catégories et sous-catégories, comptes, périodicités, hypothèses.

Catégories, sous-catégories et comptes sont désignés par leur nom dans les opérations, les règles, les
correspondances et PayPal : renommer met à jour ces tables ; supprimer est refusé tant qu'une opération
les utilise (EnUsage). Chaque modification est notée dans le journal des actions avec son auteur.
"""
from __future__ import annotations

import re
import sqlite3

from . import actions
from .classement import TABLES_NOMMEES, renommer_categorie_partout
from .db import transaction

TYPES = ("Revenu", "Dépense", "Revenu / Dépense")  # mixte : virements internes, à classer…
NATURES = ("Besoin", "Envie", "Épargne")
NATURES_COMPTE = ("courant", "carte", "epargne", "autre")
_CLE_HYPOTHESE = re.compile(r"^[a-z0-9_]+$")
# Tables dont les lignes empêchent de supprimer une catégorie (ou une périodicité : charges et revenus), avec le nom
# d'une ligne au singulier.
_NOMMANTS = [("operations", "opération"), ("charges", "charge"), ("revenus", "revenu"),
             ("echelonnes", "paiement échelonné"), ("livrets", "livret"),
             ("compteurs", "compteur")]


class EnUsage(Exception):
    """Suppression refusée : `n` lignes (opérations, charges…) utilisent encore l'élément ; `detail` les décrit."""

    def __init__(self, n: int, quoi: str, *, feminin: bool = True, detail: str | None = None):
        self.n = n
        accord, pronom = ("utilisée", "la") if feminin else ("utilisé", "le")
        detail = detail or f"{n} opération{'s' if n > 1 else ''}"
        super().__init__(f"{quoi} est {accord} par {detail} : impossible de {pronom} supprimer.")


def _usages(conn: sqlite3.Connection, requetes: list[tuple[str, str, str, tuple]], *,
            rapprochement: bool = False) -> tuple[int, str]:
    """Compte les lignes qui utilisent un élément : [(table, condition, nom au singulier, arguments)] → (total,
    « 2 opérations, 1 charge et le rapprochement »)."""
    total, morceaux = 0, []
    for table, condition, nom, args in requetes:
        n = conn.execute(f"SELECT count(*) FROM {table} WHERE {condition}", args).fetchone()[0]
        if n:
            total += n
            pluriel = " ".join(m + "s" for m in nom.split(" ")) if n > 1 else nom
            morceaux.append(f"{n} {pluriel}")
    if rapprochement:
        morceaux.append("le rapprochement")
    texte = ", ".join(morceaux[:-1]) + " et " + morceaux[-1] if len(morceaux) > 1 else "".join(morceaux)
    return total, texte


def _refuser_si_utilise(conn: sqlite3.Connection, quoi: str, requetes: list[tuple[str, str, str, tuple]], *,
                        feminin: bool = True, rapprochement: bool = False) -> None:
    n, detail = _usages(conn, requetes, rapprochement=rapprochement)
    if n or rapprochement:
        raise EnUsage(n, quoi, feminin=feminin, detail=detail)


def _nom(nom: str, quoi: str) -> str:
    propre = " ".join((nom or "").split())
    if not propre:
        raise ValueError(f"Donne un nom {quoi}.")
    return propre


def _ordre_suivant(conn: sqlite3.Connection, table: str, ou: str = "1", args: tuple = ()) -> int:
    return conn.execute(f"SELECT coalesce(max(ordre), 0) + 1 FROM {table} WHERE {ou}", args).fetchone()[0]


# ================================================================ catégories
def lister_categories(conn: sqlite3.Connection) -> list[dict]:
    usage_cat = dict(conn.execute("SELECT categorie, count(*) FROM operations GROUP BY categorie").fetchall())
    usage_sc = {(c, s): n for c, s, n in conn.execute(
        "SELECT categorie, sous_categorie, count(*) FROM operations GROUP BY categorie, sous_categorie")}
    sous: dict[int, list[dict]] = {}
    for r in conn.execute("SELECT s.id, s.categorie_id, s.nom, s.ordre, c.nom AS cat FROM sous_categories s"
                          " JOIN categories c ON c.id = s.categorie_id ORDER BY s.ordre, s.id"):
        sous.setdefault(r["categorie_id"], []).append(
            {"id": r["id"], "nom": r["nom"], "ordre": r["ordre"], "operations": usage_sc.get((r["cat"], r["nom"]), 0)})
    return [{"id": r["id"], "nom": r["nom"], "type": r["type"], "nature": r["nature"],
             "budget_variable": bool(r["budget_variable"]), "ordre": r["ordre"],
             "operations": usage_cat.get(r["nom"], 0), "sous_categories": sous.get(r["id"], [])}
            for r in conn.execute("SELECT * FROM categories ORDER BY ordre, id")]


def enregistrer_categorie(conn: sqlite3.Connection, personne_id: int | None, *, id: int | None, nom: str, type: str,
                          nature: str | None, budget_variable: bool) -> int:
    nom = _nom(nom, "à la catégorie")
    if type not in TYPES:
        raise ValueError(f"Le type d'une catégorie est « Revenu », « Dépense » ou « Revenu / Dépense », pas « {type} ».")
    nature = nature or None
    if nature is not None and nature not in NATURES:
        raise ValueError(f"La nature 50/30/20 est Besoin, Envie ou Épargne, pas « {nature} ».")
    with transaction(conn):
        if conn.execute("SELECT 1 FROM categories WHERE lower(nom) = lower(?) AND id IS NOT ?", (nom, id)).fetchone():
            raise ValueError(f"La catégorie « {nom} » existe déjà.")
        if id is None:
            id = conn.execute("INSERT INTO categories (nom, type, nature, budget_variable, ordre) VALUES (?, ?, ?, ?, ?)",
                              (nom, type, nature, int(budget_variable), _ordre_suivant(conn, "categories"))).lastrowid
            actions.noter(conn, personne_id, "catégorie créée", nom)
            return id
        ancien = conn.execute("SELECT nom FROM categories WHERE id = ?", (id,)).fetchone()
        if ancien is None:
            raise ValueError("Cette catégorie n'existe plus.")
        conn.execute("UPDATE categories SET nom = ?, type = ?, nature = ?, budget_variable = ? WHERE id = ?",
                     (nom, type, nature, int(budget_variable), id))
        if ancien["nom"] != nom:
            renommer_categorie_partout(conn, ancien["nom"], nom)
            actions.noter(conn, personne_id, "catégorie renommée", f"{ancien['nom']} → {nom}")
        else:
            actions.noter(conn, personne_id, "catégorie modifiée", nom)
    return id


def enregistrer_sous_categorie(conn: sqlite3.Connection, personne_id: int | None, *, id: int | None,
                               categorie_id: int, nom: str) -> int:
    nom = _nom(nom, "à la sous-catégorie")
    with transaction(conn):
        cat = conn.execute("SELECT nom FROM categories WHERE id = ?", (categorie_id,)).fetchone()
        if cat is None:
            raise ValueError("Cette catégorie n'existe plus.")
        if conn.execute("SELECT 1 FROM sous_categories WHERE categorie_id = ? AND lower(nom) = lower(?) AND id IS NOT ?",
                        (categorie_id, nom, id)).fetchone():
            raise ValueError(f"La sous-catégorie « {nom} » existe déjà dans « {cat['nom']} ».")
        if id is None:
            id = conn.execute("INSERT INTO sous_categories (categorie_id, nom, ordre) VALUES (?, ?, ?)",
                              (categorie_id, nom, _ordre_suivant(conn, "sous_categories", "categorie_id = ?",
                                                                 (categorie_id,)))).lastrowid
            actions.noter(conn, personne_id, "sous-catégorie créée", f"{cat['nom']} / {nom}")
            return id
        ancien = conn.execute("SELECT nom, categorie_id FROM sous_categories WHERE id = ?", (id,)).fetchone()
        if ancien is None:
            raise ValueError("Cette sous-catégorie n'existe plus.")
        if ancien["categorie_id"] != categorie_id:
            raise ValueError("Une sous-catégorie ne change pas de catégorie : utilise le reclassement en masse.")
        if ancien["nom"] != nom:
            conn.execute("UPDATE sous_categories SET nom = ? WHERE id = ?", (nom, id))
            for table, col_cat, col_sc in TABLES_NOMMEES:
                conn.execute(f"UPDATE {table} SET {col_sc} = ? WHERE {col_cat} = ? AND {col_sc} = ?",
                             (nom, cat["nom"], ancien["nom"]))
            actions.noter(conn, personne_id, "sous-catégorie renommée", f"{cat['nom']} / {ancien['nom']} → {nom}")
    return id


def supprimer_categorie(conn: sqlite3.Connection, personne_id: int | None, id: int) -> None:
    with transaction(conn):
        cat = conn.execute("SELECT nom FROM categories WHERE id = ?", (id,)).fetchone()
        if cat is None:
            return
        _refuser_si_utilise(conn, f"La catégorie « {cat['nom']} »",
                            [(t, "categorie = ?", nom, (cat["nom"],)) for t, nom in _NOMMANTS])
        conn.execute("DELETE FROM categories WHERE id = ?", (id,))
        conn.execute("DELETE FROM budget_blocs WHERE categorie = ?", (cat["nom"],))   # son bloc forcé part avec elle
        actions.noter(conn, personne_id, "catégorie supprimée", cat["nom"])


def supprimer_sous_categorie(conn: sqlite3.Connection, personne_id: int | None, id: int) -> None:
    with transaction(conn):
        sc = conn.execute("SELECT s.nom, c.nom AS cat FROM sous_categories s JOIN categories c ON c.id = s.categorie_id"
                          " WHERE s.id = ?", (id,)).fetchone()
        if sc is None:
            return
        _refuser_si_utilise(conn, f"La sous-catégorie « {sc['nom']} »",
                            [(t, "categorie = ? AND sous_categorie = ?", nom, (sc["cat"], sc["nom"]))
                             for t, nom in _NOMMANTS])
        conn.execute("DELETE FROM sous_categories WHERE id = ?", (id,))
        actions.noter(conn, personne_id, "sous-catégorie supprimée", f"{sc['cat']} / {sc['nom']}")


# =================================================================== comptes
def _numero(texte: str | None) -> str:
    return re.sub(r"\s", "", texte or "").upper()


def lister_comptes(conn: sqlite3.Connection) -> list[dict]:
    usage = dict(conn.execute("SELECT compte, count(*) FROM operations GROUP BY compte").fetchall())
    return [{**dict(r), "operations": usage.get(r["nom"], 0)}
            for r in conn.execute("SELECT id, nom, nature, numero_compte, numero_carte, decouvert, ordre, titulaire_id"
                                  " FROM comptes ORDER BY ordre, id")]


def enregistrer_compte(conn: sqlite3.Connection, personne_id: int | None, *, id: int | None, nom: str, nature: str,
                       numero_compte: str | None, numero_carte: str | None, decouvert: int) -> int:
    nom = _nom(nom, "au compte")
    if nature not in NATURES_COMPTE:
        raise ValueError(f"Nature de compte inconnue : « {nature} ».")
    carte = (numero_carte or "").strip() or None
    if carte is not None and not re.fullmatch(r"\d{4}", carte):
        raise ValueError("Le numéro de carte s'écrit avec ses 4 chiffres de fin, ceux des noms de fichiers d'export.")
    if not isinstance(decouvert, int) or decouvert < 0:
        raise ValueError("Le découvert autorisé est un montant positif ou nul.")
    numero = (numero_compte or "").strip() or None
    with transaction(conn):
        if conn.execute("SELECT 1 FROM comptes WHERE lower(nom) = lower(?) AND id IS NOT ?", (nom, id)).fetchone():
            raise ValueError(f"Le compte « {nom} » existe déjà.")
        if carte:
            autre = conn.execute("SELECT nom FROM comptes WHERE numero_carte = ? AND id IS NOT ?", (carte, id)).fetchone()
            if autre:
                raise ValueError(f"La carte {carte} est déjà celle du compte « {autre['nom']} ».")
        valeurs = (nom, nature, numero, carte, decouvert)
        if id is None:
            id = conn.execute("INSERT INTO comptes (nom, nature, numero_compte, numero_carte, decouvert, ordre)"
                              " VALUES (?, ?, ?, ?, ?, ?)", (*valeurs, _ordre_suivant(conn, "comptes"))).lastrowid
            actions.noter(conn, personne_id, "compte créé", nom)
            return id
        ancien = conn.execute("SELECT nom FROM comptes WHERE id = ?", (id,)).fetchone()
        if ancien is None:
            raise ValueError("Ce compte n'existe plus.")
        conn.execute("UPDATE comptes SET nom = ?, nature = ?, numero_compte = ?, numero_carte = ?, decouvert = ?"
                     " WHERE id = ?", (*valeurs, id))
        if ancien["nom"] != nom:
            conn.execute("UPDATE operations SET compte = ? WHERE compte = ?", (nom, ancien["nom"]))
            conn.execute("UPDATE echelonnes SET paye_via = ? WHERE paye_via = ?", (nom, ancien["nom"]))
            conn.execute("UPDATE OR REPLACE rapprochements SET compte = ? WHERE compte = ?", (nom, ancien["nom"]))
            conn.execute("UPDATE meta SET valeur = ? WHERE cle = 'compte_rapproche' AND valeur = ?", (nom, ancien["nom"]))
            actions.noter(conn, personne_id, "compte renommé", f"{ancien['nom']} → {nom}")
        else:
            actions.noter(conn, personne_id, "compte modifié", nom)
    return id


def supprimer_compte(conn: sqlite3.Connection, personne_id: int | None, id: int) -> None:
    with transaction(conn):
        compte = conn.execute("SELECT nom FROM comptes WHERE id = ?", (id,)).fetchone()
        if compte is None:
            return
        rapproche = conn.execute("SELECT 1 FROM rapprochements WHERE compte = ?", (compte["nom"],)).fetchone()
        _refuser_si_utilise(conn, f"Le compte « {compte['nom']} »",
                            [("operations", "compte = ?", "opération", (compte["nom"],)),
                             ("echelonnes", "paye_via = ?", "paiement échelonné", (compte["nom"],))],
                            feminin=False, rapprochement=rapproche is not None)
        conn.execute("DELETE FROM comptes WHERE id = ?", (id,))
        actions.noter(conn, personne_id, "compte supprimé", compte["nom"])


def compte_pour_carte(conn: sqlite3.Connection, numero: str) -> str | None:
    """Le compte d'une carte, d'après les 4 chiffres du nom du fichier d'export."""
    ligne = conn.execute("SELECT nom FROM comptes WHERE numero_carte = ?", ((numero or "").strip(),)).fetchone()
    return ligne["nom"] if ligne else None


def _meme_numero(a: str, b: str) -> bool:
    """Le même compte : mêmes caractères (zéros de tête à part), ou un IBAN qui contient le numéro."""
    a, b = _numero(a), _numero(b)
    if not a.strip("0") or not b.strip("0"):
        return False
    court, long = sorted((a, b), key=len)
    return a.lstrip("0") == b.lstrip("0") or (len(court) >= 8 and long[:2].isalpha() and len(long) >= 15 and court in long)


def compte_au_numero(conn: sqlite3.Connection, numero_compte: str | None) -> str | None:
    """Le compte déclaré avec ce numéro, ou None."""
    return next((r["nom"] for r in conn.execute(
        "SELECT nom, numero_compte FROM comptes WHERE numero_compte IS NOT NULL ORDER BY ordre, id")
        if _meme_numero(r["numero_compte"], numero_compte or "")), None)


def compte_courant(conn: sqlite3.Connection, numero_compte: str | None = None) -> str | None:
    """Le compte dont le numéro correspond (espaces et casse ignorés) ; sinon l'unique compte courant ; sinon None."""
    if trouve := compte_au_numero(conn, numero_compte):
        return trouve
    courants = conn.execute("SELECT nom FROM comptes WHERE nature = 'courant' ORDER BY ordre, id").fetchall()
    return courants[0]["nom"] if len(courants) == 1 else None


# ============================================================== périodicités
def lister_periodicites(conn: sqlite3.Connection) -> list[dict]:
    return [{**dict(r), "mois_consecutifs": bool(r["mois_consecutifs"])}
            for r in conn.execute("SELECT id, nom, occurrences, premier_mois, mois_consecutifs, ordre"
                                  " FROM periodicites ORDER BY ordre, id")]


def enregistrer_periodicite(conn: sqlite3.Connection, personne_id: int | None, *, id: int | None, nom: str,
                            occurrences: int, premier_mois: int | None, mois_consecutifs: bool) -> int:
    nom = _nom(nom, "à la périodicité")
    if not isinstance(occurrences, int) or not 1 <= occurrences <= 366:
        raise ValueError("Le nombre d'échéances par an va de 1 à 366.")
    if premier_mois is not None and not 1 <= premier_mois <= 12:
        raise ValueError("Le 1er mois va de 1 (janvier) à 12 (décembre).")
    with transaction(conn):
        if conn.execute("SELECT 1 FROM periodicites WHERE lower(nom) = lower(?) AND id IS NOT ?", (nom, id)).fetchone():
            raise ValueError(f"La périodicité « {nom} » existe déjà.")
        valeurs = (nom, occurrences, premier_mois, int(mois_consecutifs))
        ancien = conn.execute("SELECT nom FROM periodicites WHERE id = ?", (id,)).fetchone() if id else None
        if ancien and ancien["nom"] != nom:
            for table in ("charges", "revenus"):
                conn.execute(f"UPDATE {table} SET periodicite = ? WHERE periodicite = ?", (nom, ancien["nom"]))
        if id is None:
            id = conn.execute("INSERT INTO periodicites (nom, occurrences, premier_mois, mois_consecutifs, ordre)"
                              " VALUES (?, ?, ?, ?, ?)", (*valeurs, _ordre_suivant(conn, "periodicites"))).lastrowid
        elif conn.execute("UPDATE periodicites SET nom = ?, occurrences = ?, premier_mois = ?, mois_consecutifs = ?"
                          " WHERE id = ?", (*valeurs, id)).rowcount == 0:
            raise ValueError("Cette périodicité n'existe plus.")
        actions.noter(conn, personne_id, "périodicité enregistrée", nom)
    return id


def supprimer_periodicite(conn: sqlite3.Connection, personne_id: int | None, id: int) -> None:
    with transaction(conn):
        ligne = conn.execute("SELECT nom FROM periodicites WHERE id = ?", (id,)).fetchone()
        if ligne:
            _refuser_si_utilise(conn, f"La périodicité « {ligne['nom']} »",
                                [(t, "periodicite = ?", nom, (ligne["nom"],)) for t, nom in _NOMMANTS[1:3]])
            conn.execute("DELETE FROM periodicites WHERE id = ?", (id,))
            actions.noter(conn, personne_id, "périodicité supprimée", ligne["nom"])


# ================================================================ hypothèses
def lister_hypotheses(conn: sqlite3.Connection) -> list[dict]:
    return [dict(r) for r in conn.execute("SELECT cle, libelle, valeur, commentaire FROM hypotheses ORDER BY cle")]


def enregistrer_hypothese(conn: sqlite3.Connection, personne_id: int | None, *, cle: str, libelle: str,
                          valeur: float | None, commentaire: str) -> None:
    cle = (cle or "").strip()
    if not _CLE_HYPOTHESE.match(cle):
        raise ValueError("La clé d'une hypothèse s'écrit en minuscules, chiffres et « _ » (ex. taux_livret_a).")
    with transaction(conn):
        conn.execute("INSERT INTO hypotheses (cle, libelle, valeur, commentaire) VALUES (?, ?, ?, ?)"
                     " ON CONFLICT (cle) DO UPDATE SET libelle = excluded.libelle, valeur = excluded.valeur,"
                     " commentaire = excluded.commentaire",
                     (cle, " ".join((libelle or "").split()), valeur, (commentaire or "").strip()))
        actions.noter(conn, personne_id, "hypothèse enregistrée", f"{cle} = {valeur}")


def supprimer_hypothese(conn: sqlite3.Connection, personne_id: int | None, cle: str) -> None:
    with transaction(conn):
        if conn.execute("DELETE FROM hypotheses WHERE cle = ?", (cle,)).rowcount:
            actions.noter(conn, personne_id, "hypothèse supprimée", cle)
