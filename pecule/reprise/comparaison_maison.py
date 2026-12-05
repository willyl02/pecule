"""Comparaison avec le classeur, lot 5 : Eau, Électricité, Taxe foncière, Fiscalité locale, Impôt sur le revenu
(docs/reference/compteurs.md, fiscalite.md).

Chaque bloc lit les cellules calculées du classeur — seulement celles qui ne sont pas vides — et compte ses lignes
(« Factures du tableau », « Années du tableau ») pour qu'une ligne en trop ou en moins se voie. Pécule calcule
« comme le classeur », sur l'horizon que le classeur affiche (`parametres`). Libellés : le champ, puis « — » et la
facture (« facture du JJ/MM/AAAA ») ou l'année. Les contrôles sont ramenés à « OK » / « écart ».

Chaque calcul rend ses cellules (adresse, libellé, valeur, unité, à écrire) : le libellé sert à la comparaison,
l'adresse au classeur inventé (`vers_excel`), qui ne reçoit que des cellules calculées — jamais une cellule que la
reprise lit.
"""
from __future__ import annotations

import sqlite3
from collections.abc import Callable
from datetime import date, datetime
from typing import NamedTuple

from .. import compteurs, fiscalite, impot
from ..compteurs import REGLAGES
from .blocs import Bloc, Valeur, centimes
from .maison import annee as lire_annee

FACTURES, ANNEES = "Factures du tableau", "Années du tableau"
RECUES = "factures reçues"


class Cellule(NamedTuple):
    adresse: str | None      # « Feuille!A1 » (None : rien à écrire, comme un compte de lignes)
    libelle: str | None      # None : cellule écrite dans le classeur inventé mais pas comparée (une date de facture)
    valeur: Valeur
    unite: str               # "euros", "nombre", "date", "texte", "controle"
    ecrire: bool


# ------------------------------------------------------------------ lecture
def _texte(v) -> str:
    return " ".join(str(v if v is not None else "").split())


def controle(v) -> Valeur:
    """Un contrôle du classeur ramené à « OK » ou « écart » (il écrit « écart 3 », « ÉCART »…)."""
    texte = _texte(v)
    if not texte:
        return None
    plie = texte.casefold()
    if plie.startswith("ok"):
        return "OK"
    if plie.startswith(("écart", "ecart")):
        return "écart"
    return texte


def _lire(v, unite: str) -> Valeur:
    if unite == "controle":
        return controle(v)
    if unite == "nombre" and isinstance(v, int | float) and not isinstance(v, bool):
        return int(v) if float(v).is_integer() else str(v)
    return centimes(v)


def _poser(valeurs: dict[str, Valeur], libelle: str, v: Valeur) -> None:
    """Seules les cellules non vides sont comparées (une cellule vide des deux côtés serait rouge)."""
    if v is not None:
        valeurs[libelle] = v


def _facture(v) -> str | None:
    """« facture du JJ/MM/AAAA » d'après la date de facture (colonne A)."""
    if isinstance(v, datetime):
        v = v.date()
    if isinstance(v, date):
        return f"facture du {v:%d/%m/%Y}"
    texte = _texte(v)
    return f"facture du {texte}" if texte else None


def _an(v) -> str | None:
    a = lire_annee(v)
    return str(a) if a is not None else None


def _ok(c: dict | None) -> str | None:
    return None if c is None else ("OK" if c["ok"] else "écart")


def _vers(v: Valeur, unite: str):
    """Une valeur de Pécule en valeur Excel."""
    if v is None or unite in ("nombre", "texte", "controle"):
        return v
    if unite == "date":
        return datetime.fromisoformat(v)
    return v / 100


def _unites(champs: list[tuple[str, str]], seuls: list[tuple[str, str]]) -> dict[str, str]:
    """Les unités des libellés : « champ — … » pour les champs des lignes, le libellé exact pour les cellules seules."""
    unites = {f"{champ} — ": u for champ, u in champs if u in ("nombre", "date")}
    return unites | {libelle: u for libelle, u in seuls if u in ("nombre", "date")}


def _bloc(nom: str, lire_excel, cellules: Callable[..., list[Cellule]], unites: dict[str, str], parametres,
          vers_excel_parametres: Callable[[sqlite3.Connection], dict] | None) -> Bloc:
    def calculer(conn: sqlite3.Connection, annee: int, aujourd_hui: date, **reglages) -> dict[str, Valeur]:
        return {c.libelle: c.valeur for c in cellules(conn, aujourd_hui, **reglages) if c.libelle}

    def vers_excel(conn: sqlite3.Connection, annee: int, aujourd_hui: date) -> dict[str, object]:
        reglages = vers_excel_parametres(conn) if vers_excel_parametres else {}
        return {c.adresse: _vers(c.valeur, c.unite) for c in cellules(conn, aujourd_hui, **reglages)
                if c.ecrire and c.adresse}
    return Bloc(nom, lire_excel, calculer, unites, libelles_du_classeur=True, parametres=parametres,
                vers_excel=vers_excel)


# ================================================================== compteurs
class _Compteur(NamedTuple):
    id: str
    lignes: tuple[int, int]
    colonnes: dict[str, tuple[str, str, Callable[[dict], Valeur]]]   # colonne → (champ, unité, valeur de la facture)
    ligne_totaux: int
    totaux: dict[str, tuple[str, str, str]]                          # colonne → (champ, unité, clé de totaux_reels)
    synthese: dict[str, tuple[str, str, Callable[[dict], Valeur]]]   # cellule → (libellé, unité, valeur de la vue)
    par_annee: bool


_EN_CE_MOMENT = {"A6": ("Factures reçues", "nombre", lambda v: v["en_ce_moment"]["reelles"]),
                 "E6": ("Coût par mois", "euros", lambda v: v["en_ce_moment"]["cout_par_mois"]),
                 "F6": ("Mensualité en cours", "euros", lambda v: v["en_ce_moment"]["mensualite"]),
                 "G6": ("Payé cette année", "euros", lambda v: v["en_ce_moment"]["paye"]),
                 "H6": ("Dernier relevé", "date", lambda v: v["en_ce_moment"]["dernier_releve"]),
                 "I6": ("Dernier index", "nombre", lambda v: v["en_ce_moment"]["dernier_index"])}


def _synthese(volume: str, cout: str, reference: str) -> dict:
    return {**_EN_CE_MOMENT, "B6": (volume, "nombre", lambda v: v["en_ce_moment"]["volume"]),
            "C6": (cout, "euros", lambda v: v["en_ce_moment"]["cout"]),
            reference: ("Consommation de référence", "nombre", lambda v: v["hypotheses"]["consommation_reference"])}


EAU = _Compteur(
    "eau", (14, 42),
    {"C": ("Fin de période", "date", lambda f: f["fin"]), "D": ("Jours", "nombre", lambda f: f["jours"]),
     "G": ("Volume", "nombre", lambda f: f["volume"]), "M": ("Total calculé", "euros", lambda f: f["total_calcule"]),
     "O": ("Écart", "euros", lambda f: f["ecart"]), "R": ("Statut", "texte", lambda f: f["statut"])},
    43, {"G": ("Volume", "nombre", "volume"), "M": ("Total calculé", "euros", "total_calcule"),
         "O": ("Écart", "euros", "ecart")},
    _synthese("Volume 12 mois", "Coût 12 mois", "C10"), True)
ELECTRICITE = _Compteur(
    "electricite", (14, 31),
    {"C": ("Fin de période", "date", lambda f: f["fin"]), "D": ("Jours", "nombre", lambda f: f["jours"]),
     "I": ("Volume", "nombre", lambda f: f["volume"]), "P": ("Total calculé", "euros", lambda f: f["total_calcule"]),
     "R": ("Écart", "euros", lambda f: f["ecart"]), "U": ("Solde", "euros", lambda f: f["solde"]),
     "V": ("Statut", "texte", lambda f: f["statut"])},
    32, {"I": ("Volume", "nombre", "volume"), "Q": ("Total sur la facture", "euros", "total_facture"),
         "R": ("Écart", "euros", "ecart"), "T": ("Mensualités réglées", "euros", "reglees")},
    _synthese("Volume de la dernière facture", "Coût de la dernière facture", "D10"), False)
# Par année (Eau, lignes 49 à 63, année en A) ; lignes 64 et 65 : années réelles, années projetées.
PAR_ANNEE = {"B": ("Volume", "nombre", "volume"), "C": ("Facturé", "euros", "facture"),
             "G": ("Prélevé", "euros", "preleve"), "H": ("Écart", "euros", "ecart"), "I": ("Statut", "texte", "statut")}
TOTAUX_PAR_ANNEE = {64: ("années réelles", "reel"), 65: ("années projetées", "projection")}


def _compteur_excel(c: _Compteur, wb) -> dict[str, Valeur]:
    feuille = REGLAGES[c.id].nom
    if feuille not in wb.sheetnames:
        return {}
    ws, valeurs, nombre = wb[feuille], {}, 0
    for n in range(c.lignes[0], c.lignes[1] + 1):
        suffixe = _facture(ws[f"A{n}"].value)
        if suffixe is None:
            continue
        nombre += 1
        for col, (champ, unite, _) in c.colonnes.items():
            _poser(valeurs, f"{champ} — {suffixe}", _lire(ws[f"{col}{n}"].value, unite))
    valeurs[FACTURES] = nombre
    for col, (champ, unite, _) in c.totaux.items():
        _poser(valeurs, f"{champ} — {RECUES}", _lire(ws[f"{col}{c.ligne_totaux}"].value, unite))
    for cellule, (libelle, unite, _) in c.synthese.items():
        _poser(valeurs, libelle, _lire(ws[cellule].value, unite))
    if c.par_annee:
        annees = 0
        for n in range(49, 64):
            suffixe = _an(ws[f"A{n}"].value)
            if suffixe is None:
                continue
            annees += 1
            for col, (champ, unite, _) in PAR_ANNEE.items():
                _poser(valeurs, f"{champ} — {suffixe}", _lire(ws[f"{col}{n}"].value, unite))
        valeurs[ANNEES] = annees
        for n, (suffixe, _) in TOTAUX_PAR_ANNEE.items():
            for col in "BCG":
                champ, unite, _ = PAR_ANNEE[col]
                _poser(valeurs, f"{champ} — {suffixe}", _lire(ws[f"{col}{n}"].value, unite))
    return valeurs


def _compteur_cellules(c: _Compteur, conn: sqlite3.Connection, aujourd_hui: date, *, lignes: int | None = None,
                       comme_le_classeur: bool = False) -> list[Cellule]:
    feuille = REGLAGES[c.id].nom
    v = compteurs.vue(conn, c.id, aujourd_hui, lignes=lignes, comme_le_classeur=comme_le_classeur)
    cellules = []
    for n, f in enumerate(v["factures"], start=c.lignes[0]):
        suffixe, projetee = _facture(date.fromisoformat(f["date_facture"])), f["statut"] == "projection"
        cellules.append(Cellule(f"{feuille}!A{n}", None, f["date_facture"], "date", projetee))
        for col, (champ, unite, valeur) in c.colonnes.items():
            # la fin d'une facture reçue est une saisie (lue par la reprise) ; celle d'une projetée, un calcul
            cellules.append(Cellule(f"{feuille}!{col}{n}", f"{champ} — {suffixe}", valeur(f), unite,
                                    col != "C" or projetee))
    cellules.append(Cellule(None, FACTURES, len(v["factures"]), "nombre", False))
    for col, (champ, unite, cle) in c.totaux.items():
        cellules.append(Cellule(f"{feuille}!{col}{c.ligne_totaux}", f"{champ} — {RECUES}", v["totaux_reels"][cle],
                                unite, True))
    for cellule, (libelle, unite, valeur) in c.synthese.items():
        cellules.append(Cellule(f"{feuille}!{cellule}", libelle, valeur(v), unite, True))
    if c.par_annee:
        par_annee = v["par_annee"]
        for n, ligne in enumerate(par_annee["lignes"], start=49):
            suffixe = str(ligne["annee"])
            cellules.append(Cellule(f"{feuille}!A{n}", None, ligne["annee"], "nombre", True))
            for col, (champ, unite, cle) in PAR_ANNEE.items():
                cellules.append(Cellule(f"{feuille}!{col}{n}", f"{champ} — {suffixe}", ligne[cle], unite, True))
        cellules.append(Cellule(None, ANNEES, len(par_annee["lignes"]), "nombre", False))
        for n, (suffixe, cle) in TOTAUX_PAR_ANNEE.items():
            for col in "BCG":
                champ, unite, champ_total = PAR_ANNEE[col]
                cellules.append(Cellule(f"{feuille}!{col}{n}", f"{champ} — {suffixe}", par_annee[cle][champ_total],
                                        unite, True))
    return cellules


def _compteur_parametres(c: _Compteur):
    def parametres(wb) -> dict:
        """L'horizon du classeur : le nombre de lignes datées du tableau des factures."""
        feuille = REGLAGES[c.id].nom
        if feuille not in wb.sheetnames:
            return {}
        ws = wb[feuille]
        lignes = sum(isinstance(ws[f"A{n}"].value, datetime | date) for n in range(c.lignes[0], c.lignes[1] + 1))
        return {"lignes": lignes, "comme_le_classeur": True}
    return parametres


def _bloc_compteur(c: _Compteur) -> Bloc:
    champs = [(champ, u) for champ, u, _ in c.colonnes.values()] + [(champ, u) for champ, u, _ in c.totaux.values()]
    if c.par_annee:
        champs += [(champ, u) for champ, u, _ in PAR_ANNEE.values()]
    seuls = [(FACTURES, "nombre"), (ANNEES, "nombre")] + [(libelle, u) for libelle, u, _ in c.synthese.values()]
    return _bloc(REGLAGES[c.id].nom, lambda wb: _compteur_excel(c, wb),
                 lambda conn, aujourd_hui, **r: _compteur_cellules(c, conn, aujourd_hui, **r), _unites(champs, seuls),
                 _compteur_parametres(c),
                 lambda conn: {"lignes": REGLAGES[c.id].lignes_du_classeur, "comme_le_classeur": True})


# ================================================================== taxe foncière
TF = "Taxe foncière"
COLONNES_TF = {"B": ("Base", "euros", lambda a: a["base"]),
               **{col: (f"Cotisation {nom}", "euros", lambda a, cle=cle: a["cotisations"][cle])
                  for col, cle, nom in (("E", "commune", "commune"), ("G", "interco", "intercommunalité"),
                                        ("I", "teom", "TEOM"), ("K", "tse", "TSE"), ("M", "gemapi", "GEMAPI"))},
               "N": ("Total des cotisations", "euros", lambda a: a["total_cotisations"]),
               "O": ("Frais de gestion", "euros", lambda a: a["frais"]),
               "P": ("Total calculé", "euros", lambda a: a["total"]),
               "Q": ("Montant de l'avis", "euros", lambda a: a["avis"]),
               "R": ("Écart", "euros", lambda a: a["ecart"]),
               "T": ("Statut", "texte", lambda a: a["statut"])}
SAISIES_TF = {"B", "Q"}


def _tf_excel(wb) -> dict[str, Valeur]:
    if TF not in wb.sheetnames:
        return {}
    ws, valeurs, nombre = wb[TF], {}, 0
    for n in range(5, 30):
        suffixe = _an(ws[f"A{n}"].value)
        if suffixe is None or ws[f"B{n}"].value in (None, ""):
            continue
        nombre += 1
        for col, (champ, unite, _) in COLONNES_TF.items():
            _poser(valeurs, f"{champ} — {suffixe}", _lire(ws[f"{col}{n}"].value, unite))
    valeurs[ANNEES] = nombre
    return valeurs


def _tf_cellules(conn: sqlite3.Connection, aujourd_hui: date, *, jusqu_a: int | None = None,
                 comme_le_classeur: bool = False) -> list[Cellule]:
    annees = fiscalite.taxe_fonciere(conn, aujourd_hui, jusqu_a=jusqu_a)["annees"]
    cellules = []
    for n, a in enumerate(annees, start=5):
        for col, (champ, unite, valeur) in COLONNES_TF.items():
            cellules.append(Cellule(f"{TF}!{col}{n}", f"{champ} — {a['annee']}", valeur(a), unite,
                                    col not in SAISIES_TF))
    cellules.append(Cellule(None, ANNEES, sum(a["base"] is not None for a in annees), "nombre", False))
    return cellules


def _derniere_annee(wb, feuille: str, premiere: int, derniere: int, colonne: str) -> int | None:
    ws, trouvee = wb[feuille], None
    for n in range(premiere, derniere + 1):
        a = lire_annee(ws[f"A{n}"].value)
        if a is not None and ws[f"{colonne}{n}"].value not in (None, ""):
            trouvee = a
    return trouvee


def _tf_parametres(wb) -> dict:
    """L'horizon : la dernière année de A5:A29 dont la base (B) n'est pas vide."""
    if TF not in wb.sheetnames:
        return {}
    jusqu_a = _derniere_annee(wb, TF, 5, 29, "B")
    return {"jusqu_a": jusqu_a, "comme_le_classeur": True} if jusqu_a is not None else {"comme_le_classeur": True}


def _derniere_saisie(conn: sqlite3.Connection) -> dict:
    """Le classeur inventé s'arrête à la dernière année de taxe foncière saisie (pas de base projetée, que la
    reprise prendrait pour une saisie)."""
    return {"jusqu_a": conn.execute("SELECT max(annee) FROM taxe_fonciere").fetchone()[0], "comme_le_classeur": True}


# ================================================================== fiscalité locale
FL = "Fiscalité locale"
COLONNES_FL = {"B": ("Taxe foncière", "euros", "taxe_fonciere"), "C": ("Service déchets", "euros", "dechets"),
               "D": ("Total", "euros", "total"), "F": ("Coût par mois", "euros", "cout_par_mois"),
               "H": ("Statut", "texte", "statut")}
LEVEES = {"D": ("Levées supplémentaires", "nombre", "supplementaires"),
          "E": ("Coût des levées supplémentaires", "euros", "cout_supplementaires"),
          "G": ("Coût réel des levées", "euros", "cout_reel")}
FACTURE_DECHETS = ("Total facturé", "euros")
EVOLUTION = "Évolution depuis la première année"
SIMULATION = {"B98": ("Économie annuelle", "simulation", "economie"),
              "B99": ("Coût déchets projeté", "simulation", "cout_projete"),
              "B100": ("Coût marginal d'une levée", "simulation", "cout_marginal"),
              "B104": ("Base de la dernière année réelle", "teom", "base"),
              "B106": ("Cotisation TEOM théorique", "teom", "cotisation"),
              "B107": ("Frais de gestion de la TEOM", "teom", "frais"),
              "B108": ("Coût théorique de la TEOM", "teom", "theorique"),
              "B109": ("Coût réel de la redevance", "teom", "reel"),
              "B110": ("Écart redevance − TEOM", "teom", "ecart")}


def _fl_excel(wb) -> dict[str, Valeur]:
    if FL not in wb.sheetnames:
        return {}
    ws, valeurs, nombre = wb[FL], {}, 0
    for n in range(6, 31):
        suffixe = _an(ws[f"A{n}"].value)
        if suffixe is None or ws[f"D{n}"].value in (None, ""):
            continue
        nombre += 1
        for col, (champ, unite, _) in COLONNES_FL.items():
            _poser(valeurs, f"{champ} — {suffixe}", _lire(ws[f"{col}{n}"].value, unite))
    valeurs[ANNEES] = nombre
    _poser(valeurs, EVOLUTION, _lire(ws["D31"].value, "euros"))
    for n in range(36, 60):   # G36:G59 (références des factures) n'est jamais lu
        suffixe = _an(ws[f"A{n}"].value)
        if suffixe is not None:
            _poser(valeurs, f"{FACTURE_DECHETS[0]} — {suffixe}", _lire(ws[f"E{n}"].value, "euros"))
    for n in range(64, 88):
        suffixe = _an(ws[f"A{n}"].value)
        if suffixe is None or ws[f"B{n}"].value in (None, ""):
            continue
        for col, (champ, unite, _) in LEVEES.items():
            _poser(valeurs, f"{champ} — {suffixe}", _lire(ws[f"{col}{n}"].value, unite))
    for cellule, (libelle, _, _) in SIMULATION.items():
        _poser(valeurs, libelle, _lire(ws[cellule].value, "euros"))
    return valeurs


def _fl_cellules(conn: sqlite3.Connection, aujourd_hui: date, *, jusqu_a: int | None = None,
                 comme_le_classeur: bool = False) -> list[Cellule]:
    fl = fiscalite.fiscalite_locale(conn, aujourd_hui, jusqu_a=jusqu_a, comme_le_classeur=comme_le_classeur)
    cellules = []
    for n, a in enumerate(fl["annees"], start=6):
        for col, (champ, unite, cle) in COLONNES_FL.items():
            # le service déchets (C) est saisi dans le classeur inventé (lu par la reprise) : jamais écrit
            cellules.append(Cellule(f"{FL}!{col}{n}", f"{champ} — {a['annee']}", a[cle], unite, col != "C"))
    cellules.append(Cellule(None, ANNEES, len(fl["annees"]), "nombre", False))
    cellules.append(Cellule(f"{FL}!D31", EVOLUTION, fl["evolution"]["euros"], "euros", True))
    for n, f in enumerate(fl["factures"], start=36):
        cellules.append(Cellule(f"{FL}!E{n}", f"{FACTURE_DECHETS[0]} — {f['annee']}", f["total"], "euros", True))
    for n, levee in enumerate(fl["levees"], start=64):
        for col, (champ, unite, cle) in LEVEES.items():
            cellules.append(Cellule(f"{FL}!{col}{n}", f"{champ} — {levee['annee']}", levee[cle], unite, True))
    for cellule, (libelle, partie, cle) in SIMULATION.items():
        cellules.append(Cellule(f"{FL}!{cellule}", libelle, fl[partie][cle], "euros", True))
    return cellules


def _fl_parametres(wb) -> dict:
    """L'horizon : la dernière année de A6:A30 dont le total (D) n'est pas vide."""
    if FL not in wb.sheetnames:
        return {}
    jusqu_a = _derniere_annee(wb, FL, 6, 30, "D")
    return {"jusqu_a": jusqu_a, "comme_le_classeur": True} if jusqu_a is not None else {"comme_le_classeur": True}


# ================================================================== impôt sur le revenu
IR = "Impôt sur le revenu"


def _plafond(g: dict) -> str:
    return "OUI" if g["plafond_atteint"] else "non"


# (première ligne du bloc, colonne, champ, unité, valeur de l'année) ; l'année k est à la ligne + k.
PAR_AVIS = (
    (6, "F", "Total brut", "euros", lambda a: a["total_brut"]),
    (6, "M", "Statut", "texte", lambda a: a["statut"]),
    (40, "D", "Écart du revenu fiscal", "euros", lambda a: a["rfr"]["ecart"]),
    (40, "H", "Total exonéré", "euros", lambda a: a["rfr"]["exonere"]),
    (40, "I", "Contrôle du revenu fiscal", "controle", lambda a: _ok(a["rfr"]["controle"])),
    (73, "I", "Contrôle du barème", "controle", lambda a: _ok(a["bareme"]["controle"])),
    (107, "E", "Solde recalculé", "euros", lambda a: a["source"]["solde_recalcule"]),
    (107, "G", "Contrôle du solde", "controle", lambda a: _ok(a["source"]["controle"])),
    (140, "D", "Plafond de garde atteint", "texte", lambda a: _plafond(a["garde"])),
    (140, "E", "Crédit de garde obtenu", "euros", lambda a: a["garde"]["credit"]),
    (140, "F", "Dépenses de garde au-delà", "euros", lambda a: a["garde"]["au_dela"]),
    (173, "B", "Exonéré", "euros", lambda a: a["heures_sup"]["exonere"]),
    (173, "D", "Économie estimée", "euros", lambda a: a["heures_sup"]["economie"]),
)
TOTAUX_IR = {
    "B102": ("Impôt au barème — total", lambda t: t["bareme"]["bareme"]),
    "C102": ("Décote — total", lambda t: t["bareme"]["decote"]),
    "D102": ("Réduction — total", lambda t: t["bareme"]["reduction"]),
    "E102": ("Reprise d'avance — total", lambda t: t["bareme"]["reprise_avance"]),
    "F102": ("Crédit frais de garde — total", lambda t: t["bareme"]["credit_garde"]),
    "G102": ("Crédit modernisation — total", lambda t: t["bareme"]["credit_modernisation"]),
    "H102": ("Impôt net — total", lambda t: t["bareme"]["impot_net"]),
    "B169": ("Dépenses de garde — total", lambda t: t["garde"]["depenses"]),
    "C169": ("Montant de garde retenu — total", lambda t: t["garde"]["retenu"]),
    "E169": ("Crédit de garde obtenu — total", lambda t: t["garde"]["credit"]),
    "F169": ("Dépenses de garde au-delà — total", lambda t: t["garde"]["au_dela"]),
    "B202": ("Exonéré — total", lambda t: t["heures_sup"]["exonere"]),
    "D202": ("Économie estimée — total", lambda t: t["heures_sup"]["economie"]),
}
SYNTHESE_IR = {"C211": ("Impôt net cumulé", "euros", "impot_cumule"),
               "C212": ("Retenue à la source cumulée", "euros", "retenue_cumulee"),
               "C213": ("Crédits de garde cumulés", "euros", "credits_garde_cumules"),
               "C214": ("Revenus exonérés cumulés", "euros", "exoneres_cumules"),
               "C215": ("Économie cumulée", "euros", "economie_cumulee"),
               "C216": ("Années saisies", "nombre", "annees_saisies"),
               "C217": ("Années remboursées", "nombre", "annees_remboursees"),
               "C218": ("Solde moyen", "euros", "solde_moyen")}


def _ir_excel(wb) -> dict[str, Valeur]:
    """Les années dont le revenu imposable (G) n'est pas vide ; chaque bloc à la même position que l'historique."""
    if IR not in wb.sheetnames:
        return {}
    ws, valeurs, nombre = wb[IR], {}, 0
    for k in range(29):
        suffixe = _an(ws[f"A{6 + k}"].value)
        if suffixe is None or ws[f"G{6 + k}"].value in (None, ""):
            continue
        nombre += 1
        for premiere, col, champ, unite, _ in PAR_AVIS:
            _poser(valeurs, f"{champ} — {suffixe}", _lire(ws[f"{col}{premiere + k}"].value, unite))
    valeurs[ANNEES] = nombre
    for cellule, (libelle, _) in TOTAUX_IR.items():
        _poser(valeurs, libelle, _lire(ws[cellule].value, "euros"))
    for cellule, (libelle, unite, _) in SYNTHESE_IR.items():
        _poser(valeurs, libelle, _lire(ws[cellule].value, unite))
    return valeurs


def _ir_cellules(conn: sqlite3.Connection, aujourd_hui: date, **_) -> list[Cellule]:
    r = impot.calculer(conn)
    cellules = []
    for k, a in enumerate(r["annees"]):
        for premiere, col, champ, unite, valeur in PAR_AVIS:
            cellules.append(Cellule(f"{IR}!{col}{premiere + k}", f"{champ} — {a['annee']}", valeur(a), unite, True))
    cellules.append(Cellule(None, ANNEES, r["synthese"]["annees_saisies"], "nombre", False))
    for cellule, (libelle, valeur) in TOTAUX_IR.items():
        cellules.append(Cellule(f"{IR}!{cellule}", libelle, valeur(r["totaux"]), "euros", True))
    for cellule, (libelle, unite, cle) in SYNTHESE_IR.items():
        cellules.append(Cellule(f"{IR}!{cellule}", libelle, r["synthese"][cle], unite, True))
    return cellules


# ================================================================== les blocs
BLOCS_MAISON: list[Bloc] = [
    _bloc_compteur(EAU),
    _bloc_compteur(ELECTRICITE),
    _bloc(TF, _tf_excel, _tf_cellules, _unites([], [(ANNEES, "nombre")]), _tf_parametres, _derniere_saisie),
    _bloc(FL, _fl_excel, _fl_cellules, _unites([(c, u) for c, u, _ in LEVEES.values()], [(ANNEES, "nombre")]),
          _fl_parametres, _derniere_saisie),
    _bloc(IR, _ir_excel, _ir_cellules,
          _unites([], [(ANNEES, "nombre"), *((libelle, u) for libelle, u, _ in SYNTHESE_IR.values())]), None, None),
]
