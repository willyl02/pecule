"""Classement des opérations : règles par mot-clé, correspondances bancaires, reclassement, règles rejouées.

Reprend `ClasserLigne`, `NonClassee`, `AppliquerReglesAuJournal` et `AppliquerReclassement` du classeur
(docs/reference/classement.md). Le classement d'une ligne : la règle au mot-clé le plus long contenu dans le
libellé, sinon la correspondance exacte de la catégorie de la banque, sinon celle de sa catégorie seule, sinon
« À classer ».
"""
from __future__ import annotations

import json
import sqlite3
import unicodedata
from typing import Literal

from . import actions
from .db import transaction

A_CLASSER = ("À classer", "À classer")

# Tables qui portent un nom de catégorie (table, colonne catégorie, colonne sous-catégorie) : un renommage les
# met toutes à jour. Les lots suivants y ajoutent leurs tables (charges, revenus, budget…).
TABLES_NOMMEES: list[tuple[str, str, str]] = [
    ("operations", "categorie", "sous_categorie"),
    ("regles", "categorie", "sous_categorie"),
    ("correspondances", "categorie", "sous_categorie"),
    ("paypal", "categorie", "sous_categorie"),
    ("charges", "categorie", "sous_categorie"),
    ("revenus", "categorie", "sous_categorie"),
    ("echelonnes", "categorie", "sous_categorie"),
    ("livrets", "categorie", "sous_categorie"),
    ("compteurs", "categorie", "sous_categorie"),
]
# Tables qui nomment une catégorie sans sous-catégorie (les postes de la prévision, les blocs du budget).
TABLES_CATEGORIE: list[tuple[str, str]] = [("prevision_reglages", "categorie"), ("prevision_saisies", "categorie"),
                                           ("budget_blocs", "categorie")]


def renommer_categorie_partout(conn: sqlite3.Connection, ancien: str, nouveau: str) -> None:
    """Le nom d'une catégorie change dans toutes les tables qui la nomment (une fusion garde le réglage renommé)."""
    for table, col_cat, _ in TABLES_NOMMEES:
        conn.execute(f"UPDATE {table} SET {col_cat} = ? WHERE {col_cat} = ?", (nouveau, ancien))
    for table, col_cat in TABLES_CATEGORIE:
        conn.execute(f"UPDATE OR REPLACE {table} SET {col_cat} = ? WHERE {col_cat} = ?", (nouveau, ancien))

Mode = Literal["libelle", "categorie", "sous_categorie"]
Portee = Literal["a_classer", "toutes_sauf_main"]


def _cle(texte: str | None) -> str:
    return (texte or "").strip().upper()


def _normaliser(texte: str | None) -> str:
    """Majuscules, accents retirés, ponctuation remplacée par des espaces (comme `NonClassee`)."""
    sans_accents = "".join(c for c in unicodedata.normalize("NFD", texte or "") if not unicodedata.combining(c))
    return " ".join("".join(c if c.isalnum() else " " for c in sans_accents.upper()).split())


def non_classee(categorie: str | None, sous_categorie: str | None) -> bool:
    cat = _normaliser(categorie)
    return cat in ("", "A CLASSER") or (cat == "DIVERS" and _normaliser(sous_categorie) == "NON CATEGORISE")


class Classeur:
    """Classe un libellé. Construit une fois, sert pour tout un import."""

    def __init__(self, regles: list[tuple[str, str, str]], correspondances: list[tuple[str, str, str, str]]):
        propres = [(_cle(m), c, s) for m, c, s in regles if _cle(m)]
        self.regles = sorted(propres, key=lambda r: (-len(r[0]), r[0]))
        self.correspondances = {(_cle(cb), _cle(sb)): (c, s) for cb, sb, c, s in correspondances}

    def _regle(self, libelle: str) -> tuple[str, str, str] | None:
        texte = (libelle or "").upper()
        return next((r for r in self.regles if r[0] in texte), None)

    def par_regle(self, libelle: str) -> tuple[str, str] | None:
        r = self._regle(libelle)
        return (r[1], r[2]) if r else None

    def _correspondance(self, cat_banque: str, sc_banque: str) -> tuple[str, str] | None:
        cb = _cle(cat_banque)
        if not cb:
            return None
        return self.correspondances.get((cb, _cle(sc_banque))) or self.correspondances.get((cb, ""))

    def classer(self, libelle: str, cat_banque: str = "", sc_banque: str = "") -> tuple[str, str]:
        return self.par_regle(libelle) or self._correspondance(cat_banque, sc_banque) or A_CLASSER

    def expliquer(self, libelle: str, cat_banque: str = "", sc_banque: str = "") -> dict:
        """Le classement et ce qui l'a décidé (« règle » et son mot-clé, « correspondance » ou « aucune »)."""
        if r := self._regle(libelle):
            return {"categorie": r[1], "sous_categorie": r[2], "par": "règle", "mot_cle": r[0]}
        if c := self._correspondance(cat_banque, sc_banque):
            return {"categorie": c[0], "sous_categorie": c[1], "par": "correspondance", "mot_cle": None}
        return {"categorie": A_CLASSER[0], "sous_categorie": A_CLASSER[1], "par": "aucune", "mot_cle": None}


def charger_classeur(conn: sqlite3.Connection) -> Classeur:
    return Classeur([tuple(r) for r in conn.execute("SELECT mot_cle, categorie, sous_categorie FROM regles")],
                    [tuple(r) for r in conn.execute(
                        "SELECT cat_banque, sc_banque, categorie, sous_categorie FROM correspondances")])


def _hors_liste(conn: sqlite3.Connection):
    """Fonction (catégorie, sous-catégorie) → vrai si le couple n'existe pas dans le référentiel."""
    cats = {r[0] for r in conn.execute("SELECT nom FROM categories")}
    couples = {tuple(r) for r in conn.execute(
        "SELECT c.nom, s.nom FROM sous_categories s JOIN categories c ON c.id = s.categorie_id")}
    return lambda cat, sc: cat not in cats or (bool(sc) and (cat, sc) not in couples)


def _texte(valeur: str | None, message: str) -> str:
    propre = (valeur or "").strip()
    if not propre:
        raise ValueError(message)
    return propre


# ==================================================================== règles
def lister_regles(conn: sqlite3.Connection) -> list[dict]:
    """Dans l'ordre où elles s'appliquent : mot-clé le plus long d'abord, puis ordre alphabétique."""
    hors = _hors_liste(conn)
    regles = [dict(r) for r in conn.execute("SELECT id, mot_cle, categorie, sous_categorie FROM regles")]
    for r in regles:
        r["hors_liste"] = hors(r["categorie"], r["sous_categorie"])
    return sorted(regles, key=lambda r: (-len(r["mot_cle"]), r["mot_cle"]))


def _regle_par_mot(conn: sqlite3.Connection, mot_cle: str) -> int | None:
    r = conn.execute("SELECT id FROM regles WHERE mot_cle = ?", (mot_cle,)).fetchone()
    return r[0] if r else None


def enregistrer_regle(conn: sqlite3.Connection, personne_id: int | None, *, id: int | None, mot_cle: str,
                      categorie: str, sous_categorie: str = "") -> int:
    mot = _texte(mot_cle, "Donne le mot-clé que le libellé doit contenir.").upper()
    categorie = _texte(categorie, "Choisis la catégorie que la règle donne.")
    sous_categorie = (sous_categorie or "").strip()
    with transaction(conn):
        autre = _regle_par_mot(conn, mot)
        if autre is not None and autre != id:
            raise ValueError(f"La règle « {mot} » existe déjà.")
        detail = f"{mot} → {categorie} / {sous_categorie}"
        if id is None:
            id = conn.execute("INSERT INTO regles (mot_cle, categorie, sous_categorie) VALUES (?, ?, ?)",
                              (mot, categorie, sous_categorie)).lastrowid
            actions.noter(conn, personne_id, "règle créée", detail)
        else:
            if not conn.execute("UPDATE regles SET mot_cle = ?, categorie = ?, sous_categorie = ? WHERE id = ?",
                                (mot, categorie, sous_categorie, id)).rowcount:
                raise ValueError("Cette règle n'existe plus.")
            actions.noter(conn, personne_id, "règle modifiée", detail)
    return id


def supprimer_regle(conn: sqlite3.Connection, personne_id: int | None, id: int) -> None:
    with transaction(conn):
        r = conn.execute("SELECT mot_cle FROM regles WHERE id = ?", (id,)).fetchone()
        if r is not None:
            conn.execute("DELETE FROM regles WHERE id = ?", (id,))
            actions.noter(conn, personne_id, "règle supprimée", r[0])


# =========================================================== correspondances
def lister_correspondances(conn: sqlite3.Connection) -> list[dict]:
    hors = _hors_liste(conn)
    lignes = [dict(r) for r in conn.execute(
        "SELECT id, cat_banque, sc_banque, categorie, sous_categorie FROM correspondances")]
    for r in lignes:
        r["hors_liste"] = hors(r["categorie"], r["sous_categorie"])
    return sorted(lignes, key=lambda r: (_cle(r["cat_banque"]), _cle(r["sc_banque"])))


def enregistrer_correspondance(conn: sqlite3.Connection, personne_id: int | None, *, id: int | None,
                               cat_banque: str, sc_banque: str = "", categorie: str, sous_categorie: str = "") -> int:
    cat_banque = _texte(cat_banque, "Donne la catégorie telle que la banque l'écrit.")
    sc_banque = (sc_banque or "").strip()
    categorie = _texte(categorie, "Choisis la catégorie à donner.")
    sous_categorie = (sous_categorie or "").strip()
    with transaction(conn):
        for autre_id, cb, sb in conn.execute("SELECT id, cat_banque, sc_banque FROM correspondances").fetchall():
            if autre_id != id and (_cle(cb), _cle(sb)) == (_cle(cat_banque), _cle(sc_banque)):
                banque = f"{cb} / {sb}" if sb else cb
                raise ValueError(f"La correspondance pour « {banque} » existe déjà.")
        detail = f"{cat_banque} / {sc_banque or '*'} → {categorie} / {sous_categorie}"
        if id is None:
            id = conn.execute("INSERT INTO correspondances (cat_banque, sc_banque, categorie, sous_categorie)"
                              " VALUES (?, ?, ?, ?)", (cat_banque, sc_banque, categorie, sous_categorie)).lastrowid
            actions.noter(conn, personne_id, "correspondance créée", detail)
        else:
            if not conn.execute("UPDATE correspondances SET cat_banque = ?, sc_banque = ?, categorie = ?,"
                                " sous_categorie = ? WHERE id = ?",
                                (cat_banque, sc_banque, categorie, sous_categorie, id)).rowcount:
                raise ValueError("Cette correspondance n'existe plus.")
            actions.noter(conn, personne_id, "correspondance modifiée", detail)
    return id


def supprimer_correspondance(conn: sqlite3.Connection, personne_id: int | None, id: int) -> None:
    with transaction(conn):
        r = conn.execute("SELECT cat_banque, sc_banque FROM correspondances WHERE id = ?", (id,)).fetchone()
        if r is not None:
            conn.execute("DELETE FROM correspondances WHERE id = ?", (id,))
            actions.noter(conn, personne_id, "correspondance supprimée", f"{r[0]} / {r[1] or '*'}")


# ============================================================ reclassement
def _operations_visees(conn: sqlite3.Connection, mode: Mode, texte: str, categorie: str | None) -> list[sqlite3.Row]:
    if mode == "libelle":            # une opération partagée a déjà ses catégories, choisies à la main
        cherche = texte.strip().upper()
        return [r for r in conn.execute("SELECT id, libelle, montant FROM operations WHERE partage IS NULL")
                if cherche in (r["libelle"] or "").upper()]
    if mode == "categorie":
        return conn.execute("SELECT id, montant FROM operations WHERE categorie = ?", (texte,)).fetchall()
    if mode == "sous_categorie":
        if categorie:
            return conn.execute("SELECT id, montant FROM operations WHERE categorie = ? AND sous_categorie = ?",
                                (categorie, texte)).fetchall()
        return conn.execute("SELECT id, montant FROM operations WHERE sous_categorie = ?", (texte,)).fetchall()
    raise ValueError(f"Mode de reclassement inconnu : « {mode} ».")


def apercu_reclassement(conn: sqlite3.Connection, *, mode: Mode, texte: str, categorie: str | None = None) -> dict:
    """Ce que toucherait le reclassement : nombre de lignes et somme des montants (centimes)."""
    if not (texte or "").strip():
        return {"lignes": 0, "montant": 0}
    lignes = _operations_visees(conn, mode, texte.strip(), categorie)
    return {"lignes": len(lignes), "montant": sum(r["montant"] for r in lignes)}


def _renommer_categorie(conn: sqlite3.Connection, ancien: str, nouveau: str) -> str:
    """Renomme (ou fusionne dans une catégorie existante) ; rend le nom final."""
    cible = conn.execute("SELECT id, nom FROM categories WHERE lower(nom) = lower(?) AND nom <> ?",
                         (nouveau, ancien)).fetchone()
    source = conn.execute("SELECT id FROM categories WHERE nom = ?", (ancien,)).fetchone()
    if cible is not None:
        nouveau = cible["nom"]
        if source is not None:
            noms = {r[0].lower() for r in conn.execute("SELECT nom FROM sous_categories WHERE categorie_id = ?",
                                                       (cible["id"],))}
            suivant = conn.execute("SELECT coalesce(max(ordre), 0) FROM sous_categories WHERE categorie_id = ?",
                                   (cible["id"],)).fetchone()[0]
            for sc_id, nom in conn.execute("SELECT id, nom FROM sous_categories WHERE categorie_id = ? ORDER BY ordre",
                                           (source["id"],)).fetchall():
                if nom.lower() not in noms:
                    suivant += 1
                    conn.execute("UPDATE sous_categories SET categorie_id = ?, ordre = ? WHERE id = ?",
                                 (cible["id"], suivant, sc_id))
            conn.execute("DELETE FROM categories WHERE id = ?", (source["id"],))
    elif source is not None:
        conn.execute("UPDATE categories SET nom = ? WHERE id = ?", (nouveau, source["id"]))
    renommer_categorie_partout(conn, ancien, nouveau)
    return nouveau


def _renommer_sous_categorie(conn: sqlite3.Connection, ancien: str, nouveau: str, categorie: str | None) -> None:
    filtre, args = ("AND c.nom = ?", (categorie,)) if categorie else ("", ())
    for sc_id, cat_id in conn.execute(f"SELECT s.id, s.categorie_id FROM sous_categories s JOIN categories c"
                                      f" ON c.id = s.categorie_id WHERE s.nom = ? {filtre}", (ancien, *args)).fetchall():
        existe = conn.execute("SELECT 1 FROM sous_categories WHERE categorie_id = ? AND lower(nom) = lower(?)"
                              " AND id <> ?", (cat_id, nouveau, sc_id)).fetchone()
        if existe:
            conn.execute("DELETE FROM sous_categories WHERE id = ?", (sc_id,))
        else:
            conn.execute("UPDATE sous_categories SET nom = ? WHERE id = ?", (nouveau, sc_id))
    for table, col_cat, col_sc in TABLES_NOMMEES:
        if categorie:
            conn.execute(f"UPDATE {table} SET {col_sc} = ? WHERE {col_sc} = ? AND {col_cat} = ?",
                         (nouveau, ancien, categorie))
        else:
            conn.execute(f"UPDATE {table} SET {col_sc} = ? WHERE {col_sc} = ?", (nouveau, ancien))


def reclasser(conn: sqlite3.Connection, personne_id: int | None, *, mode: Mode, texte: str,
              categorie: str | None = None, nouvelle_categorie: str | None = None,
              nouvelle_sous_categorie: str | None = None, nouveau_nom: str | None = None,
              creer_regle: bool = False) -> dict:
    """Mode « libelle » : reclasse les opérations dont le libellé contient le texte (classées à la main
    désormais) et, sur demande, crée ou met à jour la règle. Modes « categorie » / « sous_categorie » :
    renomme le nom exact partout (référentiel et TABLES_NOMMEES ; fusion si le nouveau nom existe déjà)."""
    texte = _texte(texte, "Donne le texte à chercher.")
    with transaction(conn):
        visees = _operations_visees(conn, mode, texte, categorie)
        resultat = {"lignes": len(visees), "montant": sum(r["montant"] for r in visees), "regle": None}
        if mode == "libelle":
            cat = _texte(nouvelle_categorie, "Choisis la nouvelle catégorie.")
            sc = (nouvelle_sous_categorie or "").strip()
            conn.executemany("UPDATE operations SET categorie = ?, sous_categorie = ?, classee_main = 1,"
                             " modifie_par = ?, modifie_le = strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime')"
                             " WHERE id = ?", [(cat, sc, personne_id, r["id"]) for r in visees])
            actions.noter(conn, personne_id, "reclassement",
                          f"libellé contenant « {texte} » → {cat} / {sc} ({len(visees)} lignes)")
            if creer_regle:
                mot = texte.upper()
                resultat["regle"] = enregistrer_regle(conn, personne_id, id=_regle_par_mot(conn, mot), mot_cle=mot,
                                                      categorie=cat, sous_categorie=sc)
        else:
            nom = _texte(nouveau_nom, "Donne le nouveau nom.")
            if mode == "categorie":
                nom = _renommer_categorie(conn, texte, nom)
                actions.noter(conn, personne_id, "catégorie renommée", f"{texte} → {nom} ({len(visees)} lignes)")
            else:
                _renommer_sous_categorie(conn, texte, nom, categorie)
                ou = f"{categorie} / " if categorie else ""
                actions.noter(conn, personne_id, "sous-catégorie renommée",
                              f"{ou}{texte} → {nom} ({len(visees)} lignes)")
    return resultat


def rejouer_regles(conn: sqlite3.Connection, personne_id: int | None, *, portee: Portee) -> int:
    """Applique les règles (pas les correspondances) ; jamais aux lignes classées à la main."""
    if portee not in ("a_classer", "toutes_sauf_main"):
        raise ValueError(f"Portée inconnue : « {portee} ».")
    from .imports import paypal  # le rapprochement redonne aux lignes « PAYPAL » la catégorie de leur marchand

    classeur = charger_classeur(conn)
    lire = "SELECT id, categorie, sous_categorie FROM operations WHERE classee_main = 0"
    with transaction(conn):
        avant = {r["id"]: (r["categorie"], r["sous_categorie"]) for r in conn.execute(lire)}
        changements = []
        for r in conn.execute("SELECT id, libelle, categorie, sous_categorie FROM operations WHERE classee_main = 0"):
            if portee == "a_classer" and not non_classee(r["categorie"], r["sous_categorie"]):
                continue
            trouve = classeur.par_regle(r["libelle"])
            if trouve and trouve != (r["categorie"], r["sous_categorie"]):
                changements.append((*trouve, r["id"]))
        conn.executemany("UPDATE operations SET categorie = ?, sous_categorie = ? WHERE id = ?", changements)
        paypal.rapprocher(conn)
        changees = [i for i, (c, s) in ((r["id"], (r["categorie"], r["sous_categorie"])) for r in conn.execute(lire))
                    if avant.get(i) != (c, s)]
        conn.execute("UPDATE operations SET modifie_par = ?, modifie_le = strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime')"
                     " WHERE id IN (SELECT value FROM json_each(?))", (personne_id, json.dumps(changees)))
        quoi = "lignes à classer" if portee == "a_classer" else "toutes les lignes sauf celles classées à la main"
        actions.noter(conn, personne_id, "règles rejouées", f"{quoi} : {len(changees)} lignes changées")
    return len(changees)
