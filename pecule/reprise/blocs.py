"""Ce que partagent les blocs de la comparaison avec le classeur : le bloc, la ligne comparée, la lecture d'une
cellule (docs/reference/tableau-de-bord.md). Les blocs eux-mêmes sont dans comparaison.py et comparaison_maison.py."""
from __future__ import annotations

import sqlite3
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import date, datetime

from ..argent import en_centimes

Valeur = int | str | None


@dataclass
class Bloc:
    nom: str
    lire_excel: Callable[[object], dict[str, Valeur]] | None                 # classeur → {libellé: valeur}
    calculer: Callable[[sqlite3.Connection, int, date], dict[str, Valeur]]   # (base, année, aujourd'hui)
    unites: dict[str, str] = field(default_factory=dict)   # libellé → "nombre" ou "date" ; sinon "euros" (centimes)
    cellules: Callable[[int], dict[str, str]] | None = None   # année → {libellé: "Feuille!A1"}
    libelles_du_classeur: bool = False   # ne comparer que les libellés que le classeur affiche
    # classeur → réglages lus dans le classeur (type d'analyse, liste des catégories), passés à `calculer` en mots-clés
    parametres: Callable[[object], dict] | None = None
    # (base, année, aujourd'hui) → {"Feuille!A1": valeur Excel} : pour poser dans le classeur inventé les résultats
    # d'un bloc lu par `lire_excel` (les blocs à `cellules` n'en ont pas besoin)
    vers_excel: Callable[[sqlite3.Connection, int, date], dict[str, object]] | None = None

    def unite(self, libelle: str) -> str:
        """L'unité d'un libellé : exacte, ou par un préfixe de `unites` finissant par « — » (libellés construits sur
        des noms lus dans le classeur, comme « Achats — Carte … »)."""
        if libelle in self.unites:
            return self.unites[libelle]
        return next((u for k, u in self.unites.items() if k.endswith("— ") and libelle.startswith(k)), "euros")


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


def lire_cellule(wb, adresse: str, unite: str = "euros") -> Valeur:
    feuille, cellule = adresse.rsplit("!", 1)
    if feuille not in wb.sheetnames:
        return None
    v = wb[feuille][cellule].value
    if unite == "nombre" and isinstance(v, int | float) and not isinstance(v, bool):
        return int(v) if float(v).is_integer() else str(v)
    return centimes(v)
