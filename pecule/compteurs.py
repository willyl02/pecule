"""Les compteurs d'eau et d'électricité : un seul moteur, deux réglages (docs/reference/compteurs.md).

La base ne garde que les factures **reçues**. Chacune part de l'index de fin de la précédente (la chaîne du compteur
n'a pas de trou) ; seules la première facture et celle d'un compteur remplacé ont un index de départ. Les factures
projetées, les synthèses (« en ce moment », « par année ») et les références se recalculent à chaque lecture.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from . import actions
from .argent import arrondir, diviser, produit
from .db import transaction
from .echeancier import plus_mois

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


def poser_mensualite(conn: sqlite3.Connection, personne_id: int | None, compteur: str, mensualite: int) -> None:
    """La mensualité d'un nouvel échéancier. Celle de l'eau vient de sa dernière facture : elle n'est pas touchée ici."""
    if not _reglage(compteur).mensualite_par_facture:
        with transaction(conn):
            conn.execute(f"UPDATE compteurs SET mensualite = ?, modifie_par = ?, modifie_le = {MAINTENANT} WHERE id = ?",
                         (mensualite, personne_id, compteur))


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
                        exceptionnelle: bool = False, commentaire: str = "", depuis_pdf: bool = False) -> int:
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
        actions.noter(conn, personne_id, f"facture {reglage.article}", f"du {_fr(jour_facture)}", depuis_pdf=depuis_pdf)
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


# ------------------------------------------------------------------ chaîne et projections
def _apres(fin: str, reglage: Reglage) -> str:
    """Le début d'une période qui suit celle qui finit le jour `fin`."""
    return (date.fromisoformat(fin) + timedelta(days=1 if reglage.bornes_incluses else 0)).isoformat()


def _jours(debut: str | None, fin: str, reglage: Reglage) -> int | None:
    if debut is None:
        return None
    return (date.fromisoformat(fin) - date.fromisoformat(debut)).days + (1 if reglage.bornes_incluses else 0)


def _rapport(a: int | None, b: int | None) -> float | None:
    return a / b if a is not None and b else None


def _recue(r: dict, precedente: dict | None, reglage: Reglage) -> dict:
    debut = _apres(precedente["fin"], reglage) if precedente else r["debut"]
    index_debut = r["index_depart"] if r["index_depart"] is not None else (precedente or {}).get("index_fin")
    index_debut_2 = None
    if r["index_fin_2"] is not None:
        index_debut_2 = r["index_depart_2"] if r["index_depart_2"] is not None else (
            (precedente or {}).get("index_fin_2") or 0)
    volume = None
    if index_debut is not None:
        volume = r["index_fin"] - index_debut + (r["index_fin_2"] - index_debut_2 if index_debut_2 is not None else 0)
    montants = {b: r[b] for b in reglage.blocs}
    total = sum(v for v in montants.values() if v is not None)
    jours = _jours(debut, r["fin"], reglage)
    return {"id": r["id"], "date_facture": r["date_facture"], "debut": debut, "fin": r["fin"], "jours": jours,
            "index_debut": index_debut, "index_fin": r["index_fin"], "index_debut_2": index_debut_2,
            "index_fin_2": r["index_fin_2"], "volume": volume, "par_jour": _rapport(volume, jours),
            "montants": montants, "total_calcule": total, "total_facture": r["total_facture"],
            "ecart": total - r["total_facture"] if r["total_facture"] is not None else None,
            "prix_unitaire": _rapport(total, volume), "mensualite": r["mensualite"], "reglees": r["reglees"],
            "solde": (r["total_facture"] - r["reglees"]
                      if r["total_facture"] is not None and r["reglees"] is not None else None),
            "statut": "réel", "exceptionnelle": bool(r["exceptionnelle"]),
            "a_completer": debut is None or index_debut is None, "commentaire": r["commentaire"]}


def _reference(liste: list[dict], rang: int, pas: int) -> dict:
    """La facture qui sert de référence à la facture projetée de rang `rang` : celle `pas` rangs plus haut, ou, si
    c'est une facture reçue exceptionnelle, la première d'avant (de `pas` en `pas`) qui ne l'est pas ; à défaut,
    celle de la même période."""
    j = rang - pas
    while j >= 0:
        if not liste[j]["exceptionnelle"]:
            return liste[j]
        j -= pas
    return liste[rang - pas]


def factures(conn: sqlite3.Connection, compteur: str, *, jusqu_a: date | None = None, lignes: int | None = None,
             comme_le_classeur: bool = False) -> list[dict]:
    """Les factures reçues, enchaînées, puis les projetées : jusqu'à la date de facture `jusqu_a`, ou jusqu'à
    `lignes` factures en tout (l'horizon du classeur) ; ni l'un ni l'autre : aucune projetée.

    Une facture projetée reprend la même période de l'année précédente (`factures_par_an` rangs plus haut) : mêmes
    dates + 12 mois, volume × (1 + dérive du volume), total de la référence sans sa régularisation × (1 + dérive du
    prix) × (1 + dérive du volume). Le classeur n'applique pas la dérive du volume au coût de l'eau."""
    reglage = _reglage(compteur)
    reglages = lire_compteur(conn, compteur)
    liste: list[dict] = []
    for r in lister_factures(conn, compteur):
        liste.append(_recue(r, liste[-1] if liste else None, reglage))
    pas = reglage.factures_par_an
    dp, dv = 1 + reglages["derive_prix"], 1 + reglages["derive_volume"]
    sur_le_cout = (dp, dv) if not comme_le_classeur or reglage.derive_volume_sur_le_cout_classeur else (dp,)
    while len(liste) >= pas and (lignes is not None or jusqu_a is not None):
        rang = len(liste)
        if lignes is not None and rang >= lignes:
            break
        meme_periode = liste[rang - pas]
        jour = plus_mois(date.fromisoformat(meme_periode["date_facture"]), 12)
        if lignes is None and jour > jusqu_a:
            break
        ref = _reference(liste, rang, pas)
        fin = plus_mois(date.fromisoformat(meme_periode["fin"]), 12).isoformat()
        debut = _apres(liste[-1]["fin"], reglage)
        hors = ref["montants"].get(reglage.bloc_hors_reference) or 0 if reglage.bloc_hors_reference else 0
        volume = produit(ref["volume"], dv) if ref["volume"] is not None else None
        total = produit(ref["total_calcule"] - hors, *sur_le_cout)
        jours = _jours(debut, fin, reglage)
        liste.append({"id": None, "date_facture": jour.isoformat(), "debut": debut, "fin": fin, "jours": jours,
                      "index_debut": None, "index_fin": None, "index_debut_2": None, "index_fin_2": None,
                      "volume": volume, "par_jour": _rapport(volume, jours),
                      "montants": dict.fromkeys(reglage.blocs), "total_calcule": total, "total_facture": None,
                      "ecart": None, "prix_unitaire": _rapport(total, volume), "mensualite": None, "reglees": None,
                      "solde": None, "statut": "projection", "exceptionnelle": False, "a_completer": False,
                      "commentaire": ""})
    return liste


# ------------------------------------------------------------------ synthèses
def paye(conn: sqlite3.Connection, compteur: str, annee: int, *, comme_le_classeur: bool = False) -> int | None:
    """Ce que le journal a payé pour le compteur dans l'année : dépenses − remboursements du couple rattaché (None
    sans rattachement) ; comme le classeur : la somme des montants des lignes dont la sous-catégorie porte le nom
    du compteur, tous types."""
    reglage = _reglage(compteur)
    debut, fin = f"{annee:04d}-01-01", f"{annee:04d}-12-31"
    if comme_le_classeur:
        return conn.execute("SELECT coalesce(sum(montant), 0) FROM operations WHERE sous_categorie = ?"
                            " AND date BETWEEN ? AND ?", (reglage.sous_categorie_du_classeur, debut, fin)).fetchone()[0]
    c = lire_compteur(conn, compteur)
    if not c["categorie"]:
        return None
    return conn.execute("SELECT coalesce(sum(CASE type WHEN 'Dépense' THEN montant WHEN 'Revenu' THEN -montant"
                        " ELSE 0 END), 0) FROM operations WHERE categorie = ? AND sous_categorie = ?"
                        " AND date BETWEEN ? AND ?", (c["categorie"], c["sous_categorie"], debut, fin)).fetchone()[0]


def _par_annee(conn, compteur: str, liste: list[dict], comme_le_classeur: bool) -> dict:
    lignes, precedente = [], None
    annees = sorted({int(f["date_facture"][:4]) for f in liste})
    for annee in range(annees[0], annees[-1] + 1) if annees else []:
        du_an = [f for f in liste if int(f["date_facture"][:4]) == annee]
        volume = sum(f["volume"] or 0 for f in du_an)
        facture = sum(f["total_calcule"] for f in du_an)
        statut = None if facture == 0 else ("projection" if any(f["statut"] == "projection" for f in du_an)
                                             else "réel")
        preleve = paye(conn, compteur, annee, comme_le_classeur=comme_le_classeur) or None
        lignes.append({"annee": annee, "volume": volume, "facture": facture,
                       "prix_unitaire": _rapport(facture, volume),
                       "cout_par_mois": diviser(facture, 12) if facture else None,
                       "evolution": facture / precedente - 1 if precedente and facture else None,
                       "preleve": preleve,
                       "ecart": facture - preleve if statut == "réel" and preleve is not None else None,
                       "statut": statut})
        precedente = facture
    totaux = {}
    for statut, cle in (("réel", "reel"), ("projection", "projection")):
        les = [x for x in lignes if x["statut"] == statut]
        totaux[cle] = {"volume": sum(x["volume"] for x in les), "facture": sum(x["facture"] for x in les),
                       "preleve": sum(x["preleve"] or 0 for x in les) or None}
    return {"lignes": lignes, **totaux}


def vue(conn: sqlite3.Connection, compteur: str, aujourd_hui: date, *, jusqu_a: date | None = None,
        lignes: int | None = None, comme_le_classeur: bool = False) -> dict:
    """Tout ce que montre la page d'un compteur. Horizon par défaut : le 31 décembre de l'année du jour + 10."""
    reglage = _reglage(compteur)
    c = lire_compteur(conn, compteur)
    if jusqu_a is None and lignes is None:
        jusqu_a = date(aujourd_hui.year + 10, 12, 31)
    liste = factures(conn, compteur, jusqu_a=jusqu_a, lignes=lignes, comme_le_classeur=comme_le_classeur)
    recues = [f for f in liste if f["statut"] == "réel"]
    pas, derniere = reglage.factures_par_an, (recues[-1] if recues else {})

    def cout(f: dict) -> int:
        if comme_le_classeur:
            return f[reglage.cout_du_classeur] or 0
        return f["total_facture"] if f["total_facture"] is not None else f["total_calcule"]

    derniers = recues[-pas:] if len(recues) >= pas else []
    volume = sum(f["volume"] or 0 for f in derniers) if derniers else None
    cout_12 = sum(cout(f) for f in derniers) if derniers else None
    references = [f for f in recues if comme_le_classeur or not f["exceptionnelle"]]
    n_ref = reglage.annees_de_reference * pas
    references = references[-n_ref:] if len(references) >= n_ref else []
    volume_ref = sum(f["volume"] or 0 for f in references)
    prochaine = next(({k: f[k] for k in ("date_facture", "debut", "fin")} for f in liste
                      if f["statut"] == "projection"), None)
    if prochaine is None and recues:
        fin = plus_mois(date.fromisoformat(derniere["fin"]), 12 // pas).isoformat()
        prochaine = {"date_facture": None, "debut": _apres(derniere["fin"], reglage), "fin": fin}
    composition: dict[int, dict] = {}
    for f in recues:
        montants = composition.setdefault(int(f["date_facture"][:4]), dict.fromkeys(reglage.blocs, 0))
        for b, v in f["montants"].items():
            montants[b] += v or 0
    return {
        "compteur": {"id": compteur, "nom": reglage.nom, "unite": reglage.unite,
                     "blocs": [{"cle": k, "libelle": v} for k, v in reglage.blocs.items()],
                     "factures_par_an": pas, "cadrans": reglage.cadrans,
                     "mensualite_par_facture": reglage.mensualite_par_facture, "categorie": c["categorie"],
                     "sous_categorie": c["sous_categorie"]},
        "en_ce_moment": {"reelles": len(recues), "volume": volume, "cout": cout_12,
                         "prix_moyen": _rapport(cout_12, volume),
                         "cout_par_mois": diviser(cout_12, 12) if cout_12 is not None else None,
                         "mensualite": derniere.get("mensualite") if reglage.mensualite_par_facture
                         else c["mensualite"],
                         "paye": paye(conn, compteur, aujourd_hui.year, comme_le_classeur=comme_le_classeur),
                         "annee": aujourd_hui.year, "dernier_releve": derniere.get("fin"),
                         "dernier_index": derniere.get("index_fin")},
        "hypotheses": {"derive_prix": c["derive_prix"], "derive_volume": c["derive_volume"],
                       "mensualite": c["mensualite"],
                       "consommation_reference": (arrondir(Decimal(volume_ref) / reglage.annees_de_reference)
                                                  if references else None),
                       "prix_reference": (_rapport(sum(cout(f) for f in references), volume_ref)
                                          if references else None)},
        "factures": liste,
        "totaux_reels": {"volume": sum(f["volume"] or 0 for f in recues),
                         "total_calcule": sum(f["total_calcule"] for f in recues),
                         "total_facture": sum(f["total_facture"] or 0 for f in recues),
                         "ecart": sum(f["ecart"] or 0 for f in recues),
                         "reglees": sum(f["reglees"] or 0 for f in recues),
                         "prix_unitaire": _rapport(sum(f["total_calcule"] for f in recues),
                                                   sum(f["volume"] or 0 for f in recues))},
        "par_annee": _par_annee(conn, compteur, liste, comme_le_classeur),
        "composition": [{"annee": a, "montants": m} for a, m in sorted(composition.items())],
        "rythme": [{"fin": f["fin"], "par_jour": f["par_jour"], "statut": f["statut"]} for f in liste],
        "prochaine": prochaine,
    }
