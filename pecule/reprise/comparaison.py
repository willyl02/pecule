"""Comparaison avec le classeur : les chiffres qu'affiche le classeur, face à ceux que Pécule calcule sur les
données reprises. Égalité au centime. Chaque lot ajoute ses blocs à BLOCS (docs/reference/tableau-de-bord.md).

Le classeur lu est par défaut la copie gardée par la dernière reprise ; l'année est l'« année analysée » du
tableau de bord (C3), sinon celle des Paramètres (R9), sinon l'année en cours.
"""
from __future__ import annotations

import sqlite3
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import date, datetime
from pathlib import Path

from .. import journal
from ..argent import en_centimes
from ..db import sans_accents
from . import appliquer
from .classeur import MOIS, _colonnes, _table, ouvrir

Valeur = int | str | None
TABLEAU = "Tableau de bord"


@dataclass
class Bloc:
    nom: str
    lire_excel: Callable[[object], dict[str, Valeur]]                  # classeur → {libellé: valeur}
    calculer: Callable[[sqlite3.Connection, int], dict[str, Valeur]]   # (base, année) → {libellé: valeur}
    unites: dict[str, str] = field(default_factory=dict)   # libellé → "nombre" ou "date" ; sinon "euros" (centimes)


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


def _journal_pecule(conn: sqlite3.Connection, annee: int) -> dict[str, Valeur]:
    tout = journal.lister(conn, journal.Filtre(), par_page=1)
    derniere_date = conn.execute("SELECT max(date) FROM operations").fetchone()[0]
    return {"Nombre d'opérations": tout["total"], "Dernière date": derniere_date, "Total des revenus": tout["revenus"],
            "Total des dépenses": tout["depenses"]}


# ------------------------------------------------------------- indicateurs de l'année (vision budget)
def _indicateurs_excel(wb) -> dict[str, Valeur]:
    a, ws = annee_analysee(wb), wb[TABLEAU]
    return {f"Revenus {a}": centimes(ws["C6"].value), f"Dépenses {a}": centimes(ws["C7"].value),
            f"Solde {a}": centimes(ws["C8"].value)}


def _indicateurs_pecule(conn: sqlite3.Connection, annee: int) -> dict[str, Valeur]:
    r = journal.lister(conn, journal.Filtre(annee=annee, budget=True), par_page=1)
    return {f"Revenus {annee}": r["revenus"], f"Dépenses {annee}": r["depenses"],
            f"Solde {annee}": r["revenus"] - r["depenses"]}


# ------------------------------------------------------------- douze mois (vision budget)
def _libelles_mois(m: int) -> tuple[str, str]:
    nom = MOIS[m - 1].capitalize()
    return f"{nom} — revenus", f"{nom} — dépenses"


def _mois_excel(wb) -> dict[str, Valeur]:
    ws, valeurs = wb[TABLEAU], {}
    for m in range(1, 13):
        revenus, depenses = _libelles_mois(m)
        valeurs[revenus], valeurs[depenses] = centimes(ws[f"C{15 + m}"].value), centimes(ws[f"D{15 + m}"].value)
    return valeurs


def _mois_pecule(conn: sqlite3.Connection, annee: int) -> dict[str, Valeur]:
    valeurs = {}
    for m in range(1, 13):
        r = journal.lister(conn, journal.Filtre(annee=annee, mois=m, budget=True), par_page=1)
        revenus, depenses = _libelles_mois(m)
        valeurs[revenus], valeurs[depenses] = r["revenus"], r["depenses"]
    return valeurs


BLOCS: list[Bloc] = [
    Bloc("Journal", _journal_excel, _journal_pecule, {"Nombre d'opérations": "nombre", "Dernière date": "date"}),
    Bloc("Indicateurs de l'année", _indicateurs_excel, _indicateurs_pecule),
    Bloc("Douze mois", _mois_excel, _mois_pecule),
]


def comparer(conn: sqlite3.Connection, chemin_classeur: Path | None = None) -> list[LigneComparaison]:
    chemin = Path(chemin_classeur) if chemin_classeur else appliquer.copie_gardee(conn)
    if not chemin.exists():
        raise ValueError("Pas encore de reprise du classeur : fais-la d'abord, la comparaison lit la copie qu'elle garde.")
    lignes = []
    with ouvrir(chemin) as wb:
        annee = annee_analysee(wb)
        for bloc in BLOCS:
            excel, pecule = bloc.lire_excel(wb), bloc.calculer(conn, annee)
            for libelle in dict.fromkeys([*excel, *pecule]):
                e, p = excel.get(libelle), pecule.get(libelle)
                lignes.append(LigneComparaison(bloc.nom, libelle, e, p, e == p and e is not None,
                                               bloc.unites.get(libelle, "euros")))
    return lignes
