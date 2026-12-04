"""Comparaison avec le classeur : les chiffres qu'affiche le classeur, face à ceux que Pécule calcule sur les
données reprises. Égalité au centime. Chaque lot ajoute ses blocs à BLOCS (docs/reference/tableau-de-bord.md).

Le classeur lu est par défaut la copie gardée par la dernière reprise ; l'année est l'« année analysée » du
tableau de bord (C3), sinon celle des Paramètres (R9), sinon l'année en cours. « Aujourd'hui » est la date du
dernier enregistrement du classeur : ses formules (AUJOURDHUI) ont été calculées ce jour-là.

Un bloc lit le classeur soit par `cellules` (libellé → « Feuille!A1 »), soit par une fonction `lire_excel`.
"""
from __future__ import annotations

import sqlite3
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path

from .. import echelonnes, journal, prevision, recurrent, tableau_de_bord
from ..argent import en_centimes
from ..db import sans_accents
from . import appliquer
from ..projection import projeter
from .classeur import MOIS, _colonnes, _table, ouvrir

Valeur = int | str | None
TABLEAU = "Tableau de bord"


@dataclass
class Bloc:
    nom: str
    lire_excel: Callable[[object], dict[str, Valeur]] | None                 # classeur → {libellé: valeur}
    calculer: Callable[[sqlite3.Connection, int, date], dict[str, Valeur]]   # (base, année, aujourd'hui)
    unites: dict[str, str] = field(default_factory=dict)   # libellé → "nombre" ou "date" ; sinon "euros" (centimes)
    cellules: Callable[[int], dict[str, str]] | None = None   # année → {libellé: "Feuille!A1"}
    libelles_du_classeur: bool = False   # ne comparer que les libellés que le classeur affiche


@dataclass
class LigneComparaison:
    bloc: str
    libelle: str
    excel: Valeur
    pecule: Valeur
    egal: bool
    unite: str = "euros"

    @property
    def ecart(self) -> int | None:
        """Pécule − classeur, en centimes (ou en nombre), quand les deux sont des nombres."""
        if type(self.excel) is int and type(self.pecule) is int:
            return self.pecule - self.excel
        return None

    def en_dict(self) -> dict:
        return {**asdict(self), "ecart": self.ecart}


# ------------------------------------------------------------- lecture des cellules
def centimes(v) -> Valeur:
    """Une cellule du classeur : un nombre en centimes, une date ISO, ou le texte (une erreur #VALEUR!…)."""
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, datetime):
        return v.date().isoformat()
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, int | float):
        return en_centimes(v)
    return str(v).strip() or None


def date_du_classeur(wb) -> date:
    """Le jour du dernier enregistrement (heure locale ; Excel l'écrit en temps universel), sinon aujourd'hui."""
    quand = getattr(wb.properties, "modified", None)
    if not isinstance(quand, datetime):
        return date.today()
    if quand.tzinfo is None:
        quand = quand.replace(tzinfo=timezone.utc)
    return quand.astimezone().date()


def lire_cellule(wb, adresse: str, unite: str = "euros") -> Valeur:
    feuille, cellule = adresse.rsplit("!", 1)
    if feuille not in wb.sheetnames:
        return None
    v = wb[feuille][cellule].value
    if unite == "nombre" and isinstance(v, int | float) and not isinstance(v, bool):
        return int(v) if float(v).is_integer() else str(v)
    return centimes(v)


def annee_analysee(wb) -> int:
    for feuille, cellule in ((TABLEAU, "C3"), ("Paramètres", "R9")):
        if feuille in wb.sheetnames:
            v = wb[feuille][cellule].value
            if isinstance(v, int | float) and not isinstance(v, bool) and 1900 < v < 3000:
                return int(v)
    return date.today().year


# ------------------------------------------------------------- bloc Journal
def _journal_excel(wb) -> dict[str, Valeur]:
    ws, ref = _table(wb, "tblTransactions")
    col, premiere, derniere = _colonnes(ws, ref, "tblTransactions", ["Date", "Type", "Montant"])
    nombre, derniere_date, totaux = 0, None, {"revenu": 0, "depense": 0}
    for n in range(premiere, derniere + 1):
        jour = ws.cell(n, col["Date"]).value
        if jour is None or (isinstance(jour, str) and not jour.strip()):
            continue
        nombre += 1
        if isinstance(jour, datetime | date):
            iso = centimes(jour)
            derniere_date = max(derniere_date or iso, iso)
        montant, genre = ws.cell(n, col["Montant"]).value, sans_accents(str(ws.cell(n, col["Type"]).value or "").strip())
        if genre in totaux and isinstance(montant, int | float) and not isinstance(montant, bool):
            totaux[genre] += en_centimes(montant)   # comme une somme d'Excel : les textes ne comptent pas
    return {"Nombre d'opérations": nombre, "Dernière date": derniere_date, "Total des revenus": totaux["revenu"],
            "Total des dépenses": totaux["depense"]}


def _journal_pecule(conn: sqlite3.Connection, annee: int, aujourd_hui: date) -> dict[str, Valeur]:
    tout = journal.lister(conn, journal.Filtre(), par_page=1)
    derniere_date = conn.execute("SELECT max(date) FROM operations").fetchone()[0]
    return {"Nombre d'opérations": tout["total"], "Dernière date": derniere_date, "Total des revenus": tout["revenus"],
            "Total des dépenses": tout["depenses"]}


# ------------------------------------------------------------- indicateurs de l'année (vision budget)
def _t(cellule: str) -> str:
    return f"{TABLEAU}!{cellule}"


def _indicateurs_cellules(a: int) -> dict[str, str]:
    return {f"Revenus {a}": _t("C6"), f"Dépenses {a}": _t("C7"), f"Solde {a}": _t("C8"),
            "Charges fixes (annuel)": _t("C10"), "Reste à vivre moyen / mois": _t("C12"),
            f"Versé sur l'épargne en {a}": _t("C14")}


def _indicateurs_pecule(conn: sqlite3.Connection, annee: int, aujourd_hui: date) -> dict[str, Valeur]:
    r = journal.lister(conn, journal.Filtre(annee=annee, budget=True), par_page=1)
    i = tableau_de_bord.indicateurs(conn, annee)
    return {f"Revenus {annee}": r["revenus"], f"Dépenses {annee}": r["depenses"],
            f"Solde {annee}": r["revenus"] - r["depenses"], "Charges fixes (annuel)": i["charges_fixes"],
            "Reste à vivre moyen / mois": i["reste_a_vivre"], f"Versé sur l'épargne en {annee}": i["verse_epargne"]}


# ------------------------------------------------------------- douze mois (vision budget)
def _nom(m: int) -> str:
    return MOIS[m - 1].capitalize()


def _mois_cellules(a: int) -> dict[str, str]:
    cellules = {}
    for m in range(1, 13):
        cellules |= {f"{_nom(m)} — revenus": _t(f"C{15 + m}"), f"{_nom(m)} — dépenses": _t(f"D{15 + m}"),
                     f"{_nom(m)} — solde du compte": _t(f"G{15 + m}")}
    return cellules


def _mois_pecule(conn: sqlite3.Connection, annee: int, aujourd_hui: date) -> dict[str, Valeur]:
    soldes = tableau_de_bord.douze_mois(conn, annee, tableau_de_bord.compte_suivi(conn))["mois"]
    valeurs = {}
    for m in range(1, 13):
        r = journal.lister(conn, journal.Filtre(annee=annee, mois=m, budget=True), par_page=1)
        valeurs |= {f"{_nom(m)} — revenus": r["revenus"], f"{_nom(m)} — dépenses": r["depenses"],
                    f"{_nom(m)} — solde du compte": soldes[m - 1]["solde_compte"]}
    return valeurs


# ------------------------------------------------------------- rapprochement (tout le journal)
RAPPROCHEMENT = {"Revenus pointés": "C34", "Dépenses pointées": "C35", "Solde théorique pointé": "C36",
                 "Écart avec le relevé": "C38", "Lignes non pointées": "C39"}


def _rapprochement_pecule(conn: sqlite3.Connection, annee: int, aujourd_hui: date) -> dict[str, Valeur]:
    r = tableau_de_bord.rapprochement(conn, tableau_de_bord.compte_suivi(conn))
    ecart = r["ecart"] if r["ecart"] is not None else r["solde_theorique"]   # le classeur : C36 − (C37 vide = 0)
    return {"Revenus pointés": r["revenus_pointes"], "Dépenses pointées": r["depenses_pointees"],
            "Solde théorique pointé": r["solde_theorique"], "Écart avec le relevé": ecart,
            "Lignes non pointées": r["non_pointees"]}


# ------------------------------------------------------------- projection du mois (à la date du classeur)
PROJECTION = {"Solde au 1er du mois": ("C49", "solde_debut"), "Mouvements enregistrés": ("C50", "enregistre"),
              "Revenus à venir": ("C51", "revenus_a_venir"), "Charges à venir": ("C52", "charges_a_venir"),
              "Débits différés à venir": ("C53", "debits_a_venir"),
              "Solde projeté en fin de mois": ("C54", "fin_de_mois"), "Point bas": ("C55", "point_bas"),
              "Jour du point bas": ("D55", "point_bas_le"), "Journal à jour au": ("C56", "frontiere")}


def _projection_pecule(conn: sqlite3.Connection, annee: int, aujourd_hui: date) -> dict[str, Valeur]:
    p = projeter(conn, tableau_de_bord.compte_suivi(conn), aujourd_hui) or {}
    return {libelle: p.get(cle) for libelle, (_, cle) in PROJECTION.items()}


# ------------------------------------------------------------- prévision annuelle
PREVISION = "Prévision annuelle"
LIGNES_PREVISION = {19: "total des revenus", 37: "total des sorties", 39: "solde cumulé", 41: "marge de manœuvre"}
SYNTHESE_PREVISION = {"Solde de départ": ("C4", "depart"), "Solde projeté au 31 décembre": ("C5", "fin_annee"),
                      "Marge la plus faible": ("C6", "marge_min"),
                      "Reste avant le découvert": ("C8", "reste_avant_decouvert")}


def _prevision_cellules(a: int) -> dict[str, str]:
    cellules = {libelle: f"{PREVISION}!{c}" for libelle, (c, _) in SYNTHESE_PREVISION.items()}
    for m in range(1, 13):
        colonne = chr(ord("A") + m)
        cellules |= {f"{_nom(m)} — {quoi}": f"{PREVISION}!{colonne}{ligne}" for ligne, quoi in LIGNES_PREVISION.items()}
    return cellules


def _prevision_pecule(conn: sqlite3.Connection, annee: int, aujourd_hui: date) -> dict[str, Valeur]:
    p = prevision.calculer(conn, annee, aujourd_hui)
    t = p["totaux"]
    valeurs = {libelle: p["synthese"][cle] for libelle, (_, cle) in SYNTHESE_PREVISION.items()}
    for m in range(1, 13):
        valeurs |= {f"{_nom(m)} — total des revenus": t["revenus"][m - 1],
                    f"{_nom(m)} — total des sorties": t["sorties"][m - 1],
                    f"{_nom(m)} — solde cumulé": t["solde_cumule"][m - 1],
                    f"{_nom(m)} — marge de manœuvre": t["marge"][m - 1]}
    return valeurs


# ------------------------------------------------------------- charges, revenus, échelonnés
CHARGES, REVENUS, ECHELONNES = "Charges récurrentes", "Revenus récurrents", "Échelonnés"


def _charges_excel(wb) -> dict[str, Valeur]:
    """Les totaux G45, H45 et le coût annuel de chaque catégorie listée en P5:P34 (Q)."""
    if CHARGES not in wb.sheetnames:
        return {}
    ws = wb[CHARGES]
    valeurs = {"Coût annuel des charges": centimes(ws["G45"].value),
               "Coût mensualisé des charges": centimes(ws["H45"].value)}
    for n in range(5, 35):
        categorie = " ".join(str(ws[f"P{n}"].value or "").split())
        if categorie:
            valeurs[f"Coût annuel — {categorie}"] = centimes(ws[f"Q{n}"].value)
    return valeurs


def _charges_pecule(conn: sqlite3.Connection, annee: int, aujourd_hui: date) -> dict[str, Valeur]:
    s = recurrent.synthese(conn, annee)
    par = {c["categorie"]: c["annuel"] for c in s["par_categorie"]}
    noms = [r[0] for r in conn.execute("SELECT nom FROM categories ORDER BY ordre, id")]
    return {"Coût annuel des charges": s["total_annuel"], "Coût mensualisé des charges": s["total_mensuel"],
            **{f"Coût annuel — {c}": par.get(c, 0) for c in dict.fromkeys([*noms, *par])}}


def _revenus_pecule(conn: sqlite3.Connection, annee: int, aujourd_hui: date) -> dict[str, Valeur]:
    return {"Total annuel des revenus": recurrent.total_revenus_annuel(conn)}


ECHELONNES_CELLULES = {"Montant total des plans": ("C37", "total"), "Reste à payer": ("I37", "reste"),
                       "Mensualités en cours": ("E37", "mensualites_en_cours"), "Plans en cours": ("K37", "en_cours"),
                       "Prochaine échéance": ("L37", "prochaine")}


def _echelonnes_pecule(conn: sqlite3.Connection, annee: int, aujourd_hui: date) -> dict[str, Valeur]:
    t = echelonnes.lister(conn, aujourd_hui)["totaux"]
    return {libelle: t[cle] for libelle, (_, cle) in ECHELONNES_CELLULES.items()}


BLOCS: list[Bloc] = [
    Bloc("Journal", _journal_excel, _journal_pecule, {"Nombre d'opérations": "nombre", "Dernière date": "date"}),
    Bloc("Indicateurs de l'année", None, _indicateurs_pecule, cellules=_indicateurs_cellules),
    Bloc("Douze mois", None, _mois_pecule, cellules=_mois_cellules),
    Bloc("Rapprochement", None, _rapprochement_pecule, {"Lignes non pointées": "nombre"},
         cellules=lambda a: {libelle: _t(c) for libelle, c in RAPPROCHEMENT.items()}),
    Bloc("Projection du mois", None, _projection_pecule, {"Jour du point bas": "date", "Journal à jour au": "date"},
         cellules=lambda a: {libelle: _t(c) for libelle, (c, _) in PROJECTION.items()}),
    Bloc("Prévision", None, _prevision_pecule, cellules=_prevision_cellules),
    Bloc("Charges", _charges_excel, _charges_pecule, libelles_du_classeur=True),
    Bloc("Revenus", None, _revenus_pecule, cellules=lambda a: {"Total annuel des revenus": f"{REVENUS}!G26"}),
    Bloc("Échelonnés", None, _echelonnes_pecule, {"Plans en cours": "nombre", "Prochaine échéance": "date"},
         cellules=lambda a: {libelle: f"{ECHELONNES}!{c}" for libelle, (c, _) in ECHELONNES_CELLULES.items()}),
]


def lire_bloc(wb, bloc: Bloc, annee: int) -> dict[str, Valeur]:
    if bloc.cellules is not None:
        return {libelle: lire_cellule(wb, adresse, bloc.unites.get(libelle, "euros"))
                for libelle, adresse in bloc.cellules(annee).items()}
    return bloc.lire_excel(wb)


def comparer(conn: sqlite3.Connection, chemin_classeur: Path | None = None) -> list[LigneComparaison]:
    chemin = Path(chemin_classeur) if chemin_classeur else appliquer.copie_gardee(conn)
    if not chemin.exists():
        raise ValueError("Pas encore de reprise du classeur : fais-la d'abord, la comparaison lit la copie qu'elle garde.")
    lignes = []
    with ouvrir(chemin) as wb:
        annee, aujourd_hui = annee_analysee(wb), date_du_classeur(wb)
        for bloc in BLOCS:
            excel, pecule = lire_bloc(wb, bloc, annee), bloc.calculer(conn, annee, aujourd_hui)
            for libelle in (excel if bloc.libelles_du_classeur else dict.fromkeys([*excel, *pecule])):
                e, p = excel.get(libelle), pecule.get(libelle)
                unite = bloc.unites.get(libelle, "euros")
                # une date vide des deux côtés est un accord (aucune échéance) ; un nombre vide, une cellule mal lue
                egal = e == p and (e is not None or unite == "date")
                lignes.append(LigneComparaison(bloc.nom, libelle, e, p, egal, unite))
    return lignes
