"""Comparaison avec le classeur : les chiffres qu'affiche le classeur, face à ceux que Pécule calcule sur les
données reprises. Égalité au centime. Chaque lot ajoute ses blocs à BLOCS (docs/reference/tableau-de-bord.md).

Le classeur lu est par défaut la copie gardée par la dernière reprise ; l'année est l'« année analysée » du
tableau de bord (C3), sinon celle des Paramètres (R9), sinon l'année en cours. « Aujourd'hui » est la date du
dernier enregistrement du classeur : ses formules (AUJOURDHUI) ont été calculées ce jour-là.

Un bloc lit le classeur soit par `cellules` (libellé → « Feuille!A1 »), soit par une fonction `lire_excel`.
"""
from __future__ import annotations

import re
import sqlite3
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path

from .. import analyse, budget, echelonnes, epargne, journal, prevision, recurrent, tableau_de_bord, tendances
from ..cartes import lister_cartes
from ..cartes import vue as vue_cartes
from ..argent import diviser, en_centimes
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
            "Épargne estimée": _t("C13"), f"Versé sur l'épargne en {a}": _t("C14")}


def _indicateurs_pecule(conn: sqlite3.Connection, annee: int, aujourd_hui: date) -> dict[str, Valeur]:
    r = journal.lister(conn, journal.Filtre(annee=annee, budget=True), par_page=1)
    i = tableau_de_bord.indicateurs(conn, annee)
    return {f"Revenus {annee}": r["revenus"], f"Dépenses {annee}": r["depenses"],
            f"Solde {annee}": r["revenus"] - r["depenses"], "Charges fixes (annuel)": i["charges_fixes"],
            "Reste à vivre moyen / mois": i["reste_a_vivre"], "Épargne estimée": i["epargne_estimee"],
            f"Versé sur l'épargne en {annee}": i["verse_epargne"]}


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


def _charges_vers_excel(conn: sqlite3.Connection, annee: int, aujourd_hui: date) -> dict[str, object]:
    """Les coûts par catégorie suivent la colonne P qu'écrit le classeur inventé (catégories de dépense, dans
    l'ordre)."""
    calcul = _charges_pecule(conn, annee, aujourd_hui)
    valeurs: dict[str, object] = {f"{CHARGES}!G45": calcul["Coût annuel des charges"] / 100,
                                  f"{CHARGES}!H45": calcul["Coût mensualisé des charges"] / 100}
    depenses = [r[0] for r in conn.execute("SELECT nom FROM categories WHERE type <> 'Revenu' ORDER BY ordre, id")]
    for r, nom in enumerate(depenses[:30], start=5):
        valeurs[f"{CHARGES}!Q{r}"] = calcul[f"Coût annuel — {nom}"] / 100
    return valeurs


def _revenus_pecule(conn: sqlite3.Connection, annee: int, aujourd_hui: date) -> dict[str, Valeur]:
    return {"Total annuel des revenus": recurrent.total_revenus_annuel(conn)}


ECHELONNES_CELLULES = {"Montant total des plans": ("C37", "total"), "Reste à payer": ("I37", "reste"),
                       "Mensualités en cours": ("E37", "mensualites_en_cours"), "Plans en cours": ("K37", "en_cours"),
                       "Prochaine échéance": ("L37", "prochaine")}


def _echelonnes_pecule(conn: sqlite3.Connection, annee: int, aujourd_hui: date) -> dict[str, Valeur]:
    t = echelonnes.lister(conn, aujourd_hui)["totaux"]
    return {libelle: t[cle] for libelle, (_, cle) in ECHELONNES_CELLULES.items()}


# ------------------------------------------------------------- analyse, tendances, budget (lot 3)
ANALYSE, TENDANCES, FLUX = "Analyse", "Tendances", "Flux budget"
TYPES_ANALYSE = {"depense": "Dépense", "revenu": "Revenu", "(tous)": "Tous", "tous": "Tous"}
NOMS_DES_MOIS = [m.capitalize() for m in MOIS]
COLONNES_DES_MOIS = "BCDEFGHIJKLM"


def _texte(v) -> str:
    return " ".join(str(v if v is not None else "").split())


def _noms(wb, feuille: str, premiere: int, derniere: int) -> list[str]:
    ws = wb[feuille]
    return [n for n in (_texte(ws[f"A{r}"].value) for r in range(premiere, derniere + 1)) if n]


def _nombre(v) -> bool:
    return isinstance(v, int | float) and not isinstance(v, bool)


def parametres_analyse(wb) -> dict:
    """Le type choisi en E3 et les catégories des lignes A6:A35 d'Analyse (Tendances suit le même type)."""
    if ANALYSE not in wb.sheetnames:
        return {}
    saisi = sans_accents(_texte(wb[ANALYSE]["E3"].value))
    return {"type": TYPES_ANALYSE.get(saisi, "Dépense"), "categories": _noms(wb, ANALYSE, 6, 35)}


def _parametres_budget(wb) -> dict:
    return {"categories": _noms(wb, FLUX, 18, 42)} if FLUX in wb.sheetnames else {}


def _analyse_excel(wb) -> dict[str, Valeur]:
    if ANALYSE not in wb.sheetnames:
        return {}
    ws, valeurs = wb[ANALYSE], {}
    for r in range(6, 36):
        if _texte(ws[f"A{r}"].value):
            valeurs[f"Total — {_texte(ws[f'A{r}'].value)}"] = centimes(ws[f"N{r}"].value)
    for i, col in enumerate(COLONNES_DES_MOIS):
        valeurs[f"Total {MOIS[i]}"] = centimes(ws[f"{col}36"].value)
    valeurs["Total de l'année"] = centimes(ws["N36"].value)
    return valeurs


def analyse_pecule(conn: sqlite3.Connection, annee: int, aujourd_hui: date, *, type: str = "Dépense",
                   categories: list[str] | None = None) -> dict[str, Valeur]:
    c = analyse.croise(conn, annee, type, categories=categories)
    valeurs: dict[str, Valeur] = {f"Total — {l['categorie']}": l["total"] for l in c["lignes"][:30]}
    valeurs |= {f"Total {MOIS[i]}": t for i, t in enumerate(c["mois_totaux"])}
    valeurs["Total de l'année"] = c["total"]
    return valeurs


def _analyse_vers_excel(conn: sqlite3.Connection, annee: int, aujourd_hui: date) -> dict[str, object]:
    calcul = analyse_pecule(conn, annee, aujourd_hui)
    valeurs: dict[str, object] = {f"{ANALYSE}!N{r}": calcul[f"Total — {nom}"] / 100
                                  for r, nom in enumerate(analyse.referentiel(conn)[:30], start=6)}
    valeurs |= {f"{ANALYSE}!{col}36": calcul[f"Total {MOIS[i]}"] / 100 for i, col in enumerate(COLONNES_DES_MOIS)}
    valeurs[f"{ANALYSE}!N36"] = calcul["Total de l'année"] / 100
    return valeurs


LIGNES_5030 = {65: "Besoin", 66: "Envie", 67: "Épargne", 68: "Non classé", 69: "Total"}
UNITES_TENDANCES = {"Postes en zone A": "nombre", "Postes de montant positif": "nombre"}


def _tendances_excel(wb) -> dict[str, Valeur]:
    """Pareto (rangs dont le montant est un nombre non nul), moyenne mobile de mars à décembre, moyennes des mois
    actifs, 50/30/20."""
    if TENDANCES not in wb.sheetnames:
        return {}
    ws, valeurs = wb[TENDANCES], {}
    for r in range(7, 37):
        if _nombre(ws[f"C{r}"].value) and ws[f"C{r}"].value:
            valeurs[f"Rang {r - 6} : {_texte(ws[f'B{r}'].value)}"] = centimes(ws[f"C{r}"].value)
    valeurs["Somme des 30"] = centimes(ws["C37"].value)
    valeurs["Postes en zone A"] = lire_cellule(wb, f"{TENDANCES}!C39", "nombre")
    valeurs["Postes de montant positif"] = lire_cellule(wb, f"{TENDANCES}!C40", "nombre")
    for m in range(3, 13):
        valeurs[f"Moyenne mobile — {NOMS_DES_MOIS[m - 1]}"] = centimes(ws[f"C{46 + m}"].value)
    valeurs["Dépenses moyennes des mois actifs"] = centimes(ws["B59"].value)
    valeurs["Revenus moyens des mois actifs"] = centimes(ws["E59"].value)
    for r, nom in LIGNES_5030.items():
        valeurs[f"50/30/20 — {nom}"] = centimes(ws[f"B{r}"].value)
    return valeurs


def tendances_pecule(conn: sqlite3.Connection, annee: int, aujourd_hui: date, *, type: str = "Dépense",
                     categories: list[str] | None = None) -> dict[str, Valeur]:
    """Le Pareto additionne les sous-catégories par nom, comme le classeur."""
    p = tendances.pareto(conn, annee, type=type, par_nom=True, categories=categories)
    valeurs: dict[str, Valeur] = {f"Rang {x['rang']} : {x['sous_categorie']}": x["montant"] for x in p["postes"]}
    valeurs |= {"Somme des 30": p["total_30"], "Postes en zone A": p["zone_a"],
                "Postes de montant positif": p["postes_positifs"]}
    mm = tendances.moyenne_mobile(conn, annee, aujourd_hui)
    depenses = [x["depenses"] for x in mm["mois"]]
    for x in mm["mois"][2:]:
        m = x["mois"]
        # un mois futur : Pécule ne l'affiche pas, le classeur y compte des zéros ; on le recalcule comme lui
        valeurs[f"Moyenne mobile — {NOMS_DES_MOIS[m - 1]}"] = (
            x["moyenne_mobile"] if x["moyenne_mobile"] is not None else diviser(sum(depenses[m - 3:m]), 3))
    valeurs["Dépenses moyennes des mois actifs"] = mm["moyenne_depenses"]
    valeurs["Revenus moyens des mois actifs"] = mm["moyenne_revenus"]
    r = tendances.cinquante_trente_vingt(conn, annee, categories=categories)
    valeurs |= {f"50/30/20 — {x['nature']}": x["montant"] for x in r["parts"]}
    valeurs["50/30/20 — Total"] = r["total"]
    return valeurs


def _tendances_vers_excel(conn: sqlite3.Connection, annee: int, aujourd_hui: date) -> dict[str, object]:
    calcul = tendances_pecule(conn, annee, aujourd_hui)
    valeurs: dict[str, object] = {}
    for x in tendances.pareto(conn, annee, par_nom=True)["postes"]:
        valeurs[f"{TENDANCES}!B{6 + x['rang']}"] = x["sous_categorie"]
        valeurs[f"{TENDANCES}!C{6 + x['rang']}"] = x["montant"] / 100
    valeurs |= {f"{TENDANCES}!C37": calcul["Somme des 30"] / 100, f"{TENDANCES}!C39": calcul["Postes en zone A"],
                f"{TENDANCES}!C40": calcul["Postes de montant positif"],
                f"{TENDANCES}!B59": calcul["Dépenses moyennes des mois actifs"] / 100,
                f"{TENDANCES}!E59": calcul["Revenus moyens des mois actifs"] / 100}
    for m in range(3, 13):
        valeurs[f"{TENDANCES}!C{46 + m}"] = calcul[f"Moyenne mobile — {NOMS_DES_MOIS[m - 1]}"] / 100
    for r, nom in LIGNES_5030.items():
        valeurs[f"{TENDANCES}!B{r}"] = calcul[f"50/30/20 — {nom}"] / 100
    return valeurs


BUDGET_CELLULES = {"Revenus": ("D5", "revenus"), "Dépenses": ("D6", "depenses"), "Solde": ("D7", "solde"),
                   "Trésorerie mobilisée": ("D8", "tresorerie_mobilisee"), "Non affecté": ("D9", "non_affecte"),
                   "Total des entrées": ("D10", "entrees"), "Dépenses incompressibles": ("D11", "incompressible"),
                   "Dépenses pilotables (compressibles)": ("D12", "pilotable"), "Épargne": ("D13", "epargne"),
                   "Dépense hors liste": ("D14", "hors_liste_depense"),
                   "Revenu hors liste": ("D15", "hors_liste_revenu")}


def _budget_pecule(conn: sqlite3.Connection, annee: int, aujourd_hui: date, *,
                   categories: list[str] | None = None) -> dict[str, Valeur]:
    s = budget.flux(conn, annee, categories=categories)["synthese"]
    return {libelle: s[cle] for libelle, (_, cle) in BUDGET_CELLULES.items()}


# ------------------------------------------------------------- cartes, épargne (lot 4)
CARTES, EPARGNE = "Cartes", "Épargne"
_QUATRE = re.compile(r"(?<!\d)(\d{4})(?!\d)")
SYNTHESE_CARTES = {"C": "Achats", "D": "Total des achats", "E": "Panier moyen", "H": "Règlements prélevés",
                   "I": "Écart"}
TOUTES = "toutes les cartes"


def parametres_cartes(wb) -> dict:
    """Les cartes de la synthèse (A7:A9) et, parmi elles, celles des répartitions : dont les quatre chiffres
    figurent dans les en-têtes B32 ou C32."""
    if CARTES not in wb.sheetnames:
        return {}
    ws = wb[CARTES]
    noms = [n for n in (_texte(ws[f"A{r}"].value) for r in range(7, 10)) if n]
    entetes = {q for c in ("B32", "C32") for q in _QUATRE.findall(_texte(ws[c].value))}
    return {"cartes": noms, "cartes_repartition": [n for n in noms if set(_QUATRE.findall(n)) & entetes]}


def _cartes_excel(wb) -> dict[str, Valeur]:
    if CARTES not in wb.sheetnames:
        return {}
    ws, valeurs = wb[CARTES], {}
    for r in range(7, 10):
        nom = _texte(ws[f"A{r}"].value)
        if not nom:
            continue
        for col, libelle in SYNTHESE_CARTES.items():
            valeurs[f"{libelle} — {nom}"] = (lire_cellule(wb, f"{CARTES}!C{r}", "nombre") if col == "C"
                                             else centimes(ws[f"{col}{r}"].value))
    valeurs[f"Achats — {TOUTES}"] = lire_cellule(wb, f"{CARTES}!C10", "nombre")
    for col in "DHI":
        valeurs[f"{SYNTHESE_CARTES[col]} — {TOUTES}"] = centimes(ws[f"{col}10"].value)
    for m in range(1, 13):
        valeurs[f"Prélevé — {NOMS_DES_MOIS[m - 1]}"] = centimes(ws[f"H{15 + m}"].value)
        valeurs[f"Détaillé — {NOMS_DES_MOIS[m - 1]}"] = centimes(ws[f"I{15 + m}"].value)
        valeurs[f"Achats du mois — {NOMS_DES_MOIS[m - 1]}"] = centimes(ws[f"D{67 + m}"].value)
    valeurs["Prélevé — année"], valeurs["Détaillé — année"] = centimes(ws["H28"].value), centimes(ws["I28"].value)
    for r in range(33, 64):
        categorie = _texte(ws[f"A{r}"].value)
        if categorie:
            nom = "total" if categorie.upper() == "TOTAL" else categorie
            valeurs[f"Par catégorie — {nom}"] = centimes(ws[f"D{r}"].value)
    return valeurs


def cartes_pecule(conn: sqlite3.Connection, annee: int, aujourd_hui: date, *, cartes: list[str] | None = None,
                  cartes_repartition: list[str] | None = None) -> dict[str, Valeur]:
    """Comme le classeur (les remboursements s'ajoutent) ; une carte du classeur est le compte carte de Pécule qui
    porte ses quatre chiffres, sinon le compte de même nom."""
    numeros = {c["numero"]: c["compte"] for c in lister_cartes(conn) if c["numero"]}

    def compte(nom: str) -> str:
        return next((numeros[q] for q in _QUATRE.findall(nom) if q in numeros), nom)
    noms = [c["compte"] for c in lister_cartes(conn)] if cartes is None else cartes
    repartition = noms if cartes_repartition is None else cartes_repartition
    v = vue_cartes(conn, annee, cartes=[compte(n) for n in noms], cartes_repartition=[compte(n) for n in repartition],
                   comme_le_classeur=True)
    valeurs: dict[str, Valeur] = {}
    for nom, l in zip(noms, v["synthese"]["lignes"]):
        valeurs |= {f"Achats — {nom}": l["achats"], f"Total des achats — {nom}": l["total"],
                    f"Panier moyen — {nom}": l["panier"], f"Règlements prélevés — {nom}": l["preleve"],
                    f"Écart — {nom}": l["ecart"]}
    t = v["synthese"]["totaux"]
    valeurs |= {f"Achats — {TOUTES}": t["achats"], f"Total des achats — {TOUTES}": t["total"],
                f"Règlements prélevés — {TOUTES}": t["preleve"], f"Écart — {TOUTES}": t["ecart"]}
    for m in v["rapprochement"]["mois"]:
        valeurs[f"Prélevé — {NOMS_DES_MOIS[m['mois'] - 1]}"] = m["preleve"]
        valeurs[f"Détaillé — {NOMS_DES_MOIS[m['mois'] - 1]}"] = m["detaille"]
    valeurs["Prélevé — année"] = v["rapprochement"]["totaux"]["preleve"]
    valeurs["Détaillé — année"] = v["rapprochement"]["totaux"]["detaille"]
    valeurs |= {f"Par catégorie — {l['categorie']}": l["total"] for l in v["par_categorie"]["lignes"]}
    valeurs["Par catégorie — total"] = v["par_categorie"]["total"]
    valeurs |= {f"Achats du mois — {NOMS_DES_MOIS[m['mois'] - 1]}": m["total"] for m in v["par_mois"]}
    return valeurs


def _cartes_vers_excel(conn: sqlite3.Connection, annee: int, aujourd_hui: date) -> dict[str, object]:
    """Les cellules du classeur inventé : ses cartes sont celles de Pécule (A7:A9, les deux premières dans les
    répartitions), ses catégories celles du référentiel (A33…)."""
    noms = [c["compte"] for c in lister_cartes(conn)][:3]
    calcul = cartes_pecule(conn, annee, aujourd_hui, cartes=noms, cartes_repartition=noms[:2])

    def e(libelle: str) -> float | None:
        return None if calcul[libelle] is None else calcul[libelle] / 100
    valeurs: dict[str, object] = {}
    for r, nom in enumerate(noms, start=7):
        valeurs[f"{CARTES}!C{r}"] = calcul[f"Achats — {nom}"]
        valeurs |= {f"{CARTES}!{col}{r}": e(f"{libelle} — {nom}") for col, libelle in SYNTHESE_CARTES.items()
                    if col != "C"}
    valeurs[f"{CARTES}!C10"] = calcul[f"Achats — {TOUTES}"]
    valeurs |= {f"{CARTES}!{col}10": e(f"{SYNTHESE_CARTES[col]} — {TOUTES}") for col in "DHI"}
    for m, mois in enumerate(NOMS_DES_MOIS, start=1):
        valeurs |= {f"{CARTES}!H{15 + m}": e(f"Prélevé — {mois}"), f"{CARTES}!I{15 + m}": e(f"Détaillé — {mois}"),
                    f"{CARTES}!D{67 + m}": e(f"Achats du mois — {mois}")}
    valeurs |= {f"{CARTES}!H28": e("Prélevé — année"), f"{CARTES}!I28": e("Détaillé — année"),
                f"{CARTES}!D63": e("Par catégorie — total")}
    for r, nom in enumerate(analyse.referentiel(conn)[:30], start=33):
        valeurs[f"{CARTES}!D{r}"] = e(f"Par catégorie — {nom}")
    return valeurs


LIVRET_COLONNES = {"D": ("Versements", "versements"), "E": ("Retraits", "retraits"),
                   "F": ("Solde estimé", "solde_estime"), "G": ("Intérêts projetés", "interets"),
                   "H": ("Solde au 31/12", "solde_fin")}
EPARGNE_CELLULES = {"C5": "Total au 1er janvier", "C6": "Total estimé aujourd'hui",
                    "C7": "Total projeté au 31 décembre", "C18": "Mouvements épargne du journal",
                    "C19": "Dont attribué aux livrets", "C20": "Reste à reclasser"}


def _epargne_excel(wb) -> dict[str, Valeur]:
    """Lignes 11 à 14 au titulaire non vide (l'écart J seulement si un solde relevé I est saisi), C5:C7, C18:C20."""
    if EPARGNE not in wb.sheetnames:
        return {}
    ws, valeurs = wb[EPARGNE], {}
    for r in range(11, 15):
        titulaire = _texte(ws[f"A{r}"].value)
        if not titulaire:
            continue
        nom = f"{titulaire} ({_texte(ws[f'B{r}'].value)})"
        valeurs |= {f"{libelle} — {nom}": centimes(ws[f"{col}{r}"].value)
                    for col, (libelle, _) in LIVRET_COLONNES.items()}
        if _nombre(ws[f"I{r}"].value) and ws[f"I{r}"].value:
            valeurs[f"Écart — {nom}"] = centimes(ws[f"J{r}"].value)
    valeurs |= {libelle: centimes(ws[c].value) for c, libelle in EPARGNE_CELLULES.items()}
    return valeurs


def _epargne_calcul(conn: sqlite3.Connection, annee: int) -> tuple[list[tuple[str, dict]], dict[str, Valeur]]:
    e = epargne.calculer(conn, annee)
    livrets = [(f"{l['titulaire']} ({l['sous_categorie']})", l) for l in e["livrets"]]
    totaux = {"Total au 1er janvier": e["totaux"]["solde_debut"], "Total estimé aujourd'hui": e["estime_aujourd_hui"],
              "Total projeté au 31 décembre": e["projete_fin"], "Mouvements épargne du journal": e["mouvements"],
              "Dont attribué aux livrets": e["attribue"], "Reste à reclasser": e["a_reclasser"]}
    return livrets, totaux


def epargne_pecule(conn: sqlite3.Connection, annee: int, aujourd_hui: date) -> dict[str, Valeur]:
    livrets, valeurs = _epargne_calcul(conn, annee)
    for nom, l in livrets:
        valeurs |= {f"{libelle} — {nom}": l[cle] for libelle, cle in LIVRET_COLONNES.values()}
        if l["ecart"] is not None:
            valeurs[f"Écart — {nom}"] = l["ecart"]
    return valeurs


def _epargne_vers_excel(conn: sqlite3.Connection, annee: int, aujourd_hui: date) -> dict[str, object]:
    livrets, totaux = _epargne_calcul(conn, annee)
    valeurs: dict[str, object] = {}
    for r, (_, l) in enumerate(livrets[:4], start=11):
        valeurs |= {f"{EPARGNE}!{col}{r}": l[cle] / 100 for col, (_, cle) in LIVRET_COLONNES.items()}
        if l["ecart"] is not None:
            valeurs[f"{EPARGNE}!J{r}"] = l["ecart"] / 100
    valeurs |= {f"{EPARGNE}!{c}": totaux[libelle] / 100 for c, libelle in EPARGNE_CELLULES.items()}
    return valeurs


BLOCS: list[Bloc] = [
    Bloc("Journal", _journal_excel, _journal_pecule, {"Nombre d'opérations": "nombre", "Dernière date": "date"}),
    Bloc("Indicateurs de l'année", None, _indicateurs_pecule, cellules=_indicateurs_cellules),
    Bloc("Douze mois", None, _mois_pecule, cellules=_mois_cellules),
    Bloc("Rapprochement", None, _rapprochement_pecule, {"Lignes non pointées": "nombre"},
         cellules=lambda a: {libelle: _t(c) for libelle, c in RAPPROCHEMENT.items()}),
    Bloc("Projection du mois", None, _projection_pecule, {"Jour du point bas": "date", "Journal à jour au": "date"},
         cellules=lambda a: {libelle: _t(c) for libelle, (c, _) in PROJECTION.items()}),
    Bloc("Prévision", None, _prevision_pecule, cellules=_prevision_cellules),
    Bloc("Charges", _charges_excel, _charges_pecule, libelles_du_classeur=True, vers_excel=_charges_vers_excel),
    Bloc("Revenus", None, _revenus_pecule, cellules=lambda a: {"Total annuel des revenus": f"{REVENUS}!G26"}),
    Bloc("Échelonnés", None, _echelonnes_pecule, {"Plans en cours": "nombre", "Prochaine échéance": "date"},
         cellules=lambda a: {libelle: f"{ECHELONNES}!{c}" for libelle, (c, _) in ECHELONNES_CELLULES.items()}),
    Bloc("Analyse", _analyse_excel, analyse_pecule, parametres=parametres_analyse, vers_excel=_analyse_vers_excel),
    Bloc("Tendances", _tendances_excel, tendances_pecule, UNITES_TENDANCES, parametres=parametres_analyse,
         vers_excel=_tendances_vers_excel),
    Bloc("Budget", None, _budget_pecule, parametres=_parametres_budget,
         cellules=lambda a: {libelle: f"{FLUX}!{c}" for libelle, (c, _) in BUDGET_CELLULES.items()}),
    Bloc("Cartes", _cartes_excel, cartes_pecule, {"Achats — ": "nombre"}, libelles_du_classeur=True,
         parametres=parametres_cartes, vers_excel=_cartes_vers_excel),
    Bloc("Épargne", _epargne_excel, epargne_pecule, vers_excel=_epargne_vers_excel),
]


def lire_bloc(wb, bloc: Bloc, annee: int) -> dict[str, Valeur]:
    if bloc.cellules is not None:
        return {libelle: lire_cellule(wb, adresse, bloc.unite(libelle))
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
            parametres = bloc.parametres(wb) if bloc.parametres else {}
            excel, pecule = lire_bloc(wb, bloc, annee), bloc.calculer(conn, annee, aujourd_hui, **parametres)
            for libelle in (excel if bloc.libelles_du_classeur else dict.fromkeys([*excel, *pecule])):
                e, p = excel.get(libelle), pecule.get(libelle)
                unite = bloc.unite(libelle)
                # une date vide des deux côtés est un accord (aucune échéance) ; un nombre vide, une cellule mal lue
                egal = e == p and (e is not None or unite == "date")
                lignes.append(LigneComparaison(bloc.nom, libelle, e, p, egal, unite))
    return lignes
