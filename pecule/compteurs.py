"""Les compteurs d'eau et d'électricité : un seul moteur, deux réglages (docs/reference/compteurs.md).

La base ne garde que les factures **reçues**. Chacune part de l'index de fin de la précédente (la chaîne du compteur
n'a pas de trou) ; seules la première facture et celle d'un compteur remplacé ont un index de départ. Les factures
projetées, les synthèses (« en ce moment », « par année ») et les références se recalculent à chaque lecture.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date, timedelta

from . import actions
from .db import transaction

MAINTENANT = "strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime')"


@dataclass(frozen=True)
class Reglage:
    id: str
    nom: str
    article: str                      # « d'eau », « d'électricité » (libellés des actions)
    unite: str
    factures_par_an: int
    bornes_incluses: bool             # jours = fin − début (+ 1 si bornes incluses ; début = fin précédente + 1 jour)
    cadrans: int
    blocs: dict[str, str]             # clé (colonne de `factures`) → libellé, dans l'ordre de la facture
    bloc_hors_reference: str | None   # retiré de la facture de référence d'une projection (régularisation)
    annees_de_reference: int          # consommation de référence : moyenne sur ce nombre d'années
    mensualite_par_facture: bool      # eau : chaque facture fixe la mensualité ; électricité : celle du compteur
    cout_du_classeur: str             # coût « en ce moment » du classeur : "total_calcule" ou "total_facture"
    derive_volume_sur_le_cout_classeur: bool
    lignes_du_classeur: int
    sous_categorie_du_classeur: str


REGLAGES: dict[str, Reglage] = {
    "eau": Reglage("eau", "Eau", "d'eau", "m³", 2, False, 1,
                   {"eau": "Eau", "assainissement": "Assainissement", "organismes": "Organismes publics",
                    "regularisation": "Régularisation"},
                   "regularisation", 2, True, "total_calcule", False, 29, "Eau"),
    "electricite": Reglage("electricite", "Électricité", "d'électricité", "kWh", 1, True, 2,
                           {"abonnement": "Abonnement", "consommation": "Consommation", "services": "Services",
                            "taxes": "Taxes", "tva": "TVA"},
                           None, 3, False, "total_facture", True, 18, "Électricité"),
}
BLOCS = ("eau", "assainissement", "organismes", "regularisation", "abonnement", "consommation", "services", "taxes",
         "tva")


def _reglage(compteur: str) -> Reglage:
    if compteur not in REGLAGES:
        raise ValueError("Compteur inconnu.")
    return REGLAGES[compteur]


def _jour(texte: str | None, champ: str) -> date | None:
    if texte in (None, ""):
        return None
    try:
        return date.fromisoformat(str(texte)[:10])
    except ValueError:
        raise ValueError(f"Date invalide : {champ}.") from None


def _fr(d: date | str) -> str:
    d = date.fromisoformat(d) if isinstance(d, str) else d
    return d.strftime("%d/%m/%Y")


def _index(v, champ: str) -> int | None:
    if v is None:
        return None
    if isinstance(v, bool) or not isinstance(v, int) or v < 0:
        raise ValueError(f"Index invalide : {champ}.")
    return v


# ------------------------------------------------------------------ réglages
def lire_compteur(conn: sqlite3.Connection, compteur: str) -> dict:
    reglage = _reglage(compteur)
    ligne = conn.execute("SELECT * FROM compteurs WHERE id = ?", (compteur,)).fetchone()
    return {**dict(ligne), "reglage": reglage}


def regler(conn: sqlite3.Connection, personne_id: int | None, compteur: str, *, derive_prix: float,
           derive_volume: float, mensualite: int | None, categorie: str | None, sous_categorie: str | None) -> None:
    """Dérives par an (fractions), mensualité en cours (centimes) et sous-catégorie rattachée (les deux ou aucune)."""
    reglage = _reglage(compteur)
    categorie, sous_categorie = (categorie or "").strip() or None, (sous_categorie or "").strip() or None
    if (categorie is None) != (sous_categorie is None):
        raise ValueError("Choisis la catégorie et la sous-catégorie, ou aucune des deux.")
    if mensualite is not None and mensualite < 0:
        raise ValueError("La mensualité ne peut pas être négative.")
    with transaction(conn):
        if categorie and not conn.execute("SELECT 1 FROM sous_categories s JOIN categories c ON c.id = s.categorie_id"
                                          " WHERE c.nom = ? AND s.nom = ?", (categorie, sous_categorie)).fetchone():
            raise ValueError(f"La sous-catégorie « {categorie} / {sous_categorie} » n'existe pas.")
        conn.execute(f"UPDATE compteurs SET derive_prix = ?, derive_volume = ?, mensualite = ?, categorie = ?,"
                     f" sous_categorie = ?, modifie_par = ?, modifie_le = {MAINTENANT} WHERE id = ?",
                     (float(derive_prix or 0), float(derive_volume or 0), mensualite, categorie, sous_categorie,
                      personne_id, compteur))
        actions.noter(conn, personne_id, "réglages du compteur", reglage.nom)


# ------------------------------------------------------------------ factures reçues
def lister_factures(conn: sqlite3.Connection, compteur: str) -> list[dict]:
    _reglage(compteur)
    return [dict(r) for r in conn.execute("SELECT * FROM factures WHERE compteur = ? ORDER BY fin", (compteur,))]


def _voisines(conn: sqlite3.Connection, compteur: str, fin: str, id: int | None) -> tuple[dict | None, dict | None]:
    """La facture qui précède `fin` et celle qui la suit (sans la facture `id` elle-même)."""
    avant = conn.execute("SELECT * FROM factures WHERE compteur = ? AND fin < ? AND id IS NOT ? ORDER BY fin DESC"
                         " LIMIT 1", (compteur, fin, id)).fetchone()
    apres = conn.execute("SELECT * FROM factures WHERE compteur = ? AND fin > ? AND id IS NOT ? ORDER BY fin LIMIT 1",
                         (compteur, fin, id)).fetchone()
    return (dict(avant) if avant else None), (dict(apres) if apres else None)


def _recule(fin_index: int | None, debut_index: int | None, cadran: str) -> None:
    if fin_index is not None and debut_index is not None and fin_index < debut_index:
        raise ValueError(f"L'index de fin{cadran} ({fin_index}) est plus petit que l'index de début ({debut_index}) :"
                         " coche « nouveau compteur » s'il a été changé.")


def _suivante_casse(precedente: dict | None, suivante: dict | None) -> None:
    """La facture suivante, sans index de départ propre, part de l'index de fin de `precedente` : refus s'il dépasse
    le sien (sur un cadran comme sur l'autre)."""
    if precedente is None or suivante is None:
        return
    casse = (suivante["index_depart"] is None and precedente["index_fin"] > suivante["index_fin"]) or (
        suivante["index_depart_2"] is None and precedente["index_fin_2"] is not None
        and suivante["index_fin_2"] is not None and precedente["index_fin_2"] > suivante["index_fin_2"])
    if casse:
        raise ValueError(f"La facture du {_fr(suivante['date_facture'])} partirait d'un index plus grand que son index"
                         " de fin.")


def enregistrer_facture(conn: sqlite3.Connection, personne_id: int | None, compteur: str, *, id: int | None,
                        date_facture: str, fin: str, index_fin: int, debut: str | None = None,
                        index_depart: int | None = None, index_fin_2: int | None = None,
                        index_depart_2: int | None = None, montants: dict[str, int | None],
                        total_facture: int | None = None, mensualite: int | None = None, reglees: int | None = None,
                        exceptionnelle: bool = False, commentaire: str = "") -> int:
    """Crée (id None) ou modifie une facture reçue ; refuse ce qui casserait la chaîne des index."""
    reglage = _reglage(compteur)
    montants = dict(montants or {})
    for cle in montants:
        if cle not in reglage.blocs:
            raise ValueError(f"Le montant « {cle} » n'existe pas sur une facture {reglage.article}.")
    if reglage.cadrans < 2 and (index_fin_2 is not None or index_depart_2 is not None):
        raise ValueError(f"Le compteur {reglage.article} n'a qu'un cadran.")
    if all(v is None for v in montants.values()):
        raise ValueError("Saisis au moins un montant de la facture.")
    jour_facture, jour_fin, debut_saisi = (_jour(date_facture, "date de facture"), _jour(fin, "fin de période"),
                                           _jour(debut, "début de période"))
    jour_debut = debut_saisi
    if jour_facture is None or jour_fin is None:
        raise ValueError("Donne la date de la facture et la fin de sa période.")
    index_fin = _index(index_fin, "index de fin")
    if index_fin is None:
        raise ValueError("Donne l'index de fin.")
    index_depart, index_fin_2, index_depart_2 = (_index(index_depart, "index de départ"),
                                                 _index(index_fin_2, "index de fin du second cadran"),
                                                 _index(index_depart_2, "index de départ du second cadran"))
    fin = jour_fin.isoformat()
    with transaction(conn):
        if conn.execute("SELECT 1 FROM factures WHERE compteur = ? AND fin = ? AND id IS NOT ?",
                        (compteur, fin, id)).fetchone():
            raise ValueError(f"Une facture finit déjà le {_fr(jour_fin)}.")
        avant, apres = _voisines(conn, compteur, fin, id)
        if avant is not None:
            jour_debut = date.fromisoformat(avant["fin"]) + timedelta(days=1 if reglage.bornes_incluses else 0)
        if jour_debut is not None and jour_fin <= jour_debut:
            raise ValueError("La fin de période doit suivre son début.")
        _recule(index_fin, index_depart if index_depart is not None else (avant or {}).get("index_fin"), "")
        if index_fin_2 is not None:
            depart_2 = index_depart_2 if index_depart_2 is not None else (avant or {}).get("index_fin_2") or 0
            _recule(index_fin_2, depart_2, " du second cadran")
        _suivante_casse({"index_fin": index_fin, "index_fin_2": index_fin_2}, apres)
        valeurs = {"date_facture": jour_facture.isoformat(), "debut": debut_saisi.isoformat() if debut_saisi else None,
                   "fin": fin, "index_depart": index_depart, "index_fin": index_fin,
                   "index_depart_2": index_depart_2, "index_fin_2": index_fin_2,
                   **{b: montants.get(b) for b in BLOCS}, "total_facture": total_facture, "mensualite": mensualite,
                   "reglees": reglees, "exceptionnelle": int(bool(exceptionnelle)),
                   "commentaire": (commentaire or "").strip()}
        if id is None:
            colonnes = ", ".join(valeurs)
            id = conn.execute(f"INSERT INTO factures (compteur, {colonnes}, cree_par) VALUES"
                              f" (?, {', '.join('?' * len(valeurs))}, ?)",
                              (compteur, *valeurs.values(), personne_id)).lastrowid
        elif not conn.execute(f"UPDATE factures SET {', '.join(f'{c} = ?' for c in valeurs)}, modifie_par = ?,"
                              f" modifie_le = {MAINTENANT} WHERE id = ? AND compteur = ?",
                              (*valeurs.values(), personne_id, id, compteur)).rowcount:
            raise ValueError("Cette facture n'existe plus.")
        actions.noter(conn, personne_id, f"facture {reglage.article}", f"du {_fr(jour_facture)}")
    return id


def supprimer_facture(conn: sqlite3.Connection, personne_id: int | None, compteur: str, id: int) -> None:
    """La suivante se ré-enchaîne sur la précédente ; refus si elle partirait alors d'un index trop grand (la facture
    supprimée était celle d'un nouveau compteur)."""
    reglage = _reglage(compteur)
    with transaction(conn):
        ligne = conn.execute("SELECT * FROM factures WHERE id = ? AND compteur = ?", (id, compteur)).fetchone()
        if ligne is None:
            return
        avant, apres = _voisines(conn, compteur, ligne["fin"], id)
        _suivante_casse(avant, apres)
        conn.execute("DELETE FROM factures WHERE id = ?", (id,))
        actions.noter(conn, personne_id, f"facture {reglage.article} supprimée", f"du {_fr(ligne['date_facture'])}")
