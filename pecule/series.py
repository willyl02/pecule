"""Les valeurs des tuiles libres du Tableau de bord (spec lot 9 § 6.4).

Un élément (voir `tuiles.valider_element`) vaut, pour une tranche de dates [début, fin[ :
- `ensemble` : revenus, dépenses, solde en vision budget (comme `tableau_de_bord._budget`) ; épargne versée comme
  `epargne.mouvements_epargne` (sans filtre budget) ;
- `categorie`, `sous_categorie` (vision budget) : ses dépenses, ses revenus pour une catégorie de revenus, dépenses
  moins revenus pour une catégorie « Revenu / Dépense » ;
- `charge` : ses prélèvements reconnus comme dans la Surveillance (`surveillance.rattacher`) ;
- `libelle` : les dépenses (vision budget) dont le libellé contient le texte, sans majuscules ni accents ;
- `livret` : son solde à la fin de la tranche (ou aujourd'hui), comme la page du livret.

Une tranche qui commence après aujourd'hui ne vaut rien (None). Un élément qui n'existe plus est « introuvable ».
"""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

from . import epargne, surveillance
from .db import sans_accents
from .tuiles import TYPES

MOIS_COURTS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]
ENSEMBLE = {"revenus": "Revenus", "depenses": "Dépenses", "solde": "Solde", "epargne": "Épargne versée"}
_SIGNE = {"Dépense": "CASE type WHEN 'Dépense' THEN montant ELSE 0 END",
          "Revenu": "CASE type WHEN 'Revenu' THEN montant ELSE 0 END",
          "Revenu / Dépense": "CASE type WHEN 'Dépense' THEN montant ELSE -montant END"}


def _options(type_: str, cle: str) -> set[str]:
    return {o[0] for r in TYPES[type_]["reglages"] if r["cle"] == cle for o in r["options"]}


def _verifier(valeur: str, permises: set[str], nom: str) -> None:
    if valeur not in permises:
        raise ValueError(f"{nom} refusé{'e' if nom == 'Période' else ''} : {valeur}.")


def _mois_suivant(d: date, n: int = 1) -> date:
    total = d.year * 12 + d.month - 1 + n
    return date(total // 12, total % 12 + 1, 1)


def _il_y_a_un_an(d: date) -> date:
    try:
        return d.replace(year=d.year - 1)
    except ValueError:      # 29 février
        return d.replace(year=d.year - 1, day=28)


# ------------------------------------------------------------------ éléments
def _livret(conn: sqlite3.Connection, id_: int) -> dict | None:
    return next((l for l in epargne.livrets_avec_flux(conn) if l["id"] == id_), None)


def _nom_livret(l: dict) -> str:
    return l.get("nom") or f"{l['sous_categorie']} ({l['titulaire']})"


def disponibles(conn: sqlite3.Connection) -> dict:
    """Ce qu'une tuile libre peut suivre, pour le dialogue de choix."""
    return {
        "ensemble": [{"nom": n, "libelle": l} for n, l in ENSEMBLE.items()],
        "categories": [{"nom": r["nom"], "type": r["type"]}
                       for r in conn.execute("SELECT nom, type FROM categories ORDER BY ordre, nom")],
        "sous_categories": [{"categorie": r["categorie"], "nom": r["nom"]} for r in conn.execute(
            "SELECT c.nom AS categorie, s.nom FROM sous_categories s JOIN categories c ON c.id = s.categorie_id"
            " ORDER BY c.ordre, c.nom, s.ordre, s.nom")],
        "charges": [{"id": r["id"], "libelle": r["libelle"]}
                    for r in conn.execute("SELECT id, libelle FROM charges ORDER BY ordre, id")],
        "livrets": [{"id": l["id"], "libelle": _nom_livret(l)} for l in epargne.lister_livrets(conn)],
    }


def _type_categorie(conn: sqlite3.Connection, nom: str) -> str | None:
    r = conn.execute("SELECT type FROM categories WHERE nom = ?", (nom,)).fetchone()
    return r["type"] if r else None


def libelle(conn: sqlite3.Connection, element: dict) -> str | None:
    """Le nom de l'élément à l'écran ; None s'il n'existe plus."""
    genre = element["genre"]
    if genre == "ensemble":
        return ENSEMBLE[element["nom"]]
    if genre == "categorie":
        return element["nom"] if _type_categorie(conn, element["nom"]) else None
    if genre == "sous_categorie":
        existe = conn.execute("SELECT 1 FROM sous_categories s JOIN categories c ON c.id = s.categorie_id"
                              " WHERE c.nom = ? AND s.nom = ?", (element["categorie"], element["nom"])).fetchone()
        return f"{element['categorie']} › {element['nom']}" if existe else None
    if genre == "charge":
        r = conn.execute("SELECT libelle FROM charges WHERE id = ?", (element["id"],)).fetchone()
        return r["libelle"] if r else None
    if genre == "libelle":
        return f"« {element['texte']} »"
    if genre == "livret":
        l = next((x for x in epargne.lister_livrets(conn) if x["id"] == element["id"]), None)
        return _nom_livret(l) if l else None
    raise AssertionError(genre)


def _nom_introuvable(element: dict) -> str:
    genre = element["genre"]
    if genre == "categorie":
        return element["nom"]
    if genre == "sous_categorie":
        return f"{element['categorie']} › {element['nom']}"
    return {"charge": "une charge supprimée", "livret": "un livret supprimé"}.get(genre, genre)


# ------------------------------------------------------------------ périodes
def periodes(regroupement: str, periode: str, annee: int, aujourdhui: date,
             premier: date | None) -> list[tuple[date, date, str]]:
    """Les tranches [début, fin[ de la période, avec leur étiquette."""
    mois_courant = aujourdhui.replace(day=1)
    if periode == "annee":
        debut, fin = date(annee, 1, 1), date(annee + 1, 1, 1)
    elif periode == "tout":
        debut, fin = (premier or aujourdhui).replace(day=1), _mois_suivant(mois_courant)
    else:
        n = int(periode)
        debut, fin = _mois_suivant(mois_courant, -(n - 1)), _mois_suivant(mois_courant)
    tranches = []
    curseur = debut
    while curseur < fin:
        if regroupement == "mois":
            suivant, etiquette = _mois_suivant(curseur), f"{MOIS_COURTS[curseur.month - 1]} {curseur.year}"
        elif regroupement == "trimestre":
            t = (curseur.month - 1) // 3
            suivant, etiquette = date(curseur.year + (t == 3), (t + 1) % 4 * 3 + 1, 1), f"T{t + 1} {curseur.year}"
        else:
            suivant, etiquette = date(curseur.year + 1, 1, 1), str(curseur.year)
        suivant = min(suivant, fin)
        tranches.append((curseur, suivant, etiquette))
        curseur = suivant
    return tranches


# ------------------------------------------------------------------ valeurs
class _Calcul:
    """Les valeurs d'éléments pour des tranches, avec ce qui ne se calcule qu'une fois par appel."""

    def __init__(self, conn: sqlite3.Connection, aujourdhui: date):
        self.conn, self.aujourdhui = conn, aujourdhui
        self._rattaches: dict | None = None

    def _somme(self, expression: str, conditions: str, args: tuple, debut: date, fin: date) -> int:
        return self.conn.execute(f"SELECT coalesce(sum({expression}), 0) FROM operations WHERE {conditions}"
                                 " AND date >= ? AND date < ?", (*args, debut.isoformat(), fin.isoformat())).fetchone()[0]

    def valeur(self, element: dict, debut: date, fin: date) -> int | None:
        if debut > self.aujourdhui:
            return None
        genre = element["genre"]
        if genre == "ensemble":
            nom = element["nom"]
            if nom == "epargne":
                return epargne.mouvements_epargne_entre(self.conn, debut.isoformat(), fin.isoformat())
            revenus = self._somme(_SIGNE["Revenu"], "budget = 1", (), debut, fin)
            depenses = self._somme(_SIGNE["Dépense"], "budget = 1", (), debut, fin)
            return {"revenus": revenus, "depenses": depenses, "solde": revenus - depenses}[nom]
        if genre == "categorie":
            return self._somme(_SIGNE[_type_categorie(self.conn, element["nom"])], "budget = 1 AND categorie = ?",
                               (element["nom"],), debut, fin)
        if genre == "sous_categorie":
            return self._somme(_SIGNE[_type_categorie(self.conn, element["categorie"])],
                               "budget = 1 AND categorie = ? AND sous_categorie = ?",
                               (element["categorie"], element["nom"]), debut, fin)
        if genre == "libelle":
            return self._somme(_SIGNE["Dépense"], "budget = 1 AND instr(sans_accents(libelle), ?) > 0",
                               (sans_accents(element["texte"]),), debut, fin)
        if genre == "charge":
            if self._rattaches is None:
                self._rattaches = surveillance.rattacher(self.conn)
            return sum(o["montant"] for o in self._rattaches.get(element["id"], [])
                       if debut.isoformat() <= o["date"] < fin.isoformat())
        if genre == "livret":
            return self.solde_livret(element["id"], min(fin - timedelta(days=1), self.aujourdhui))
        raise AssertionError(genre)

    def solde_livret(self, id_: int, jour: date) -> int | None:
        livret = _livret(self.conn, id_)
        if livret is None or epargne.ancre(self.conn, livret, jour.year) is None:
            return None
        return epargne.solde_livret_au(self.conn, livret, jour, epargne.taux_effectif(self.conn, livret))


def _premiere_operation(conn: sqlite3.Connection) -> date | None:
    r = conn.execute("SELECT min(date) FROM operations").fetchone()[0]
    return date.fromisoformat(r) if r else None


def serie(conn: sqlite3.Connection, elements: list[dict], regroupement: str, periode: str, annee: int,
          aujourdhui: date) -> dict:
    """Les tranches de la période et, pour chaque élément, sa valeur par tranche (None : pas encore, ou inconnue)."""
    _verifier(regroupement, _options("courbe", "regroupement"), "Regroupement")
    _verifier(periode, _options("courbe", "periode"), "Période")
    tranches = periodes(regroupement, periode, annee, aujourdhui, _premiere_operation(conn))
    calcul = _Calcul(conn, aujourdhui)
    resultat = []
    for e in elements:
        nom = libelle(conn, e)
        if nom is None:
            resultat.append({"element": e, "libelle": _nom_introuvable(e), "introuvable": True, "valeurs": None})
        else:
            resultat.append({"element": e, "libelle": nom, "introuvable": False,
                             "valeurs": [calcul.valeur(e, d, f) for d, f, _ in tranches]})
    return {"periodes": [{"debut": d.isoformat(), "fin": f.isoformat(), "libelle": l} for d, f, l in tranches],
            "series": resultat}


def _bornes(periode: str, aujourdhui: date) -> tuple[date, date]:
    """Début et fin (incluse) de la période d'une tuile Chiffre."""
    if periode == "mois":
        return aujourdhui.replace(day=1), aujourdhui
    if periode == "mois_dernier":
        fin = aujourdhui.replace(day=1) - timedelta(days=1)
        return fin.replace(day=1), fin
    if periode == "annee":
        return date(aujourdhui.year, 1, 1), aujourdhui
    return _mois_suivant(aujourdhui.replace(day=1), -11), aujourdhui


def chiffre(conn: sqlite3.Connection, element: dict, periode: str, aujourdhui: date) -> dict:
    """Le total de l'élément sur la période et sur la même période un an plus tôt."""
    _verifier(periode, _options("chiffre", "periode"), "Période")
    du, au = _bornes(periode, aujourdhui)
    if periode == "mois_dernier":       # un mois entier : le même mois entier un an plus tôt
        du_avant = _il_y_a_un_an(du)
        au_avant = _mois_suivant(du_avant) - timedelta(days=1)
    else:
        du_avant, au_avant = _il_y_a_un_an(du), _il_y_a_un_an(au)
    resultat = {"du": du.isoformat(), "au": au.isoformat(), "du_avant": du_avant.isoformat(),
                "au_avant": au_avant.isoformat()}
    nom = libelle(conn, element)
    if nom is None:
        return {**resultat, "libelle": _nom_introuvable(element), "introuvable": True, "valeur": None,
                "precedente": None, "evolution": None}
    calcul = _Calcul(conn, aujourdhui)
    if element["genre"] == "livret":
        valeur, precedente = calcul.solde_livret(element["id"], au), calcul.solde_livret(element["id"], au_avant)
    else:
        valeur = calcul.valeur(element, du, au + timedelta(days=1))
        precedente = calcul.valeur(element, du_avant, au_avant + timedelta(days=1))
    evolution = (valeur - precedente) / abs(precedente) if precedente and valeur is not None else None
    return {**resultat, "libelle": nom, "introuvable": False, "valeur": valeur, "precedente": precedente,
            "evolution": evolution}
