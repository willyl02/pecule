"""Lire le classeur Excel des finances, pour la reprise (docs/reference/reprise.md).

Le classeur est ouvert sur une copie (il peut rester ouvert dans Excel), en lisant les valeurs enregistrées. Les
tableaux structurés sont trouvés par leur nom et leurs colonnes par leur en-tête ; la feuille Paramètres est lue par
colonnes. Une cellule en erreur, un montant illisible, une ligne vide au milieu d'un tableau : la valeur est sautée
et notée dans `anomalies`, rien d'autre n'est perdu.
"""
from __future__ import annotations

import re
import shutil
import tempfile
import warnings
import zipfile
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import date, datetime, time
from pathlib import Path

import openpyxl
from openpyxl.utils.exceptions import InvalidFileException

from ..argent import en_centimes
from ..db import sans_accents
from ..imports import lecture
from . import maison

MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre",
        "décembre"]
TAUX_LIVRET = "F5"
HYPOTHESES_PARAMETRES = {"R5": "frais_gestion_tf_gemapi", "R6": "frais_gestion_teom", "R7": "frais_gestion_tse",
                         "R8": "revalorisation_bases"}
NATURES = {"besoin": "Besoin", "envie": "Envie", "epargne": "Épargne"}
TYPES = {"revenu": "Revenu", "depense": "Dépense", "revenu / depense": "Revenu / Dépense", "revenu/depense": "Revenu / Dépense"}
_ERREUR = re.compile(r"#(?:N/A|[A-Z0-9/_À-Ý]+[!?])")
_CARTE = re.compile(r"(\d{4})(?!.*\d{4})")
_A_CLASSER = "À classer"


@dataclass
class DonneesClasseur:
    categories: list[dict] = field(default_factory=list)
    sous_categories: list[dict] = field(default_factory=list)
    comptes: list[dict] = field(default_factory=list)
    periodicites: list[dict] = field(default_factory=list)
    regles: list[tuple[str, str, str]] = field(default_factory=list)
    correspondances: list[tuple[str, str, str, str]] = field(default_factory=list)
    hypotheses: list[dict] = field(default_factory=list)
    operations: list[dict] = field(default_factory=list)
    imports: list[dict] = field(default_factory=list)
    paypal: list[dict] = field(default_factory=list)
    charges: list[dict] = field(default_factory=list)
    revenus: list[dict] = field(default_factory=list)
    echelonnes: list[dict] = field(default_factory=list)
    prevision: dict | None = None
    rapprochement: dict | None = None
    blocs_budget: list[dict] = field(default_factory=list)
    livrets: list[dict] = field(default_factory=list)
    compteurs: dict[str, dict] = field(default_factory=dict)
    factures: list[dict] = field(default_factory=list)
    taxe_fonciere: list[dict] = field(default_factory=list)
    dechets: list[dict] = field(default_factory=list)
    impot_revenu: list[dict] = field(default_factory=list)
    anomalies: list[str] = field(default_factory=list)
    chemin: Path | None = None


class _Lecteur:
    """Lit des cellules en notant les anomalies."""

    def __init__(self, anomalies: list[str]):
        self.anomalies = anomalies

    def signaler(self, feuille: str, ligne: int, texte: str) -> None:
        self.anomalies.append(f"{feuille}, ligne {ligne} : {texte}")

    def brute(self, cellule, feuille: str, ligne: int, champ: str, consequence: str = "ignoré"):
        v = cellule.value
        if isinstance(v, str) and (cellule.data_type == "e" or _ERREUR.fullmatch(v.strip())):
            self.signaler(feuille, ligne, f"{champ} en erreur « {v.strip()} » ({consequence}).")
            return None
        return v

    def texte(self, cellule, feuille: str, ligne: int, champ: str) -> str:
        v = self.brute(cellule, feuille, ligne, champ)
        if v is None:
            return ""
        if isinstance(v, float) and v.is_integer():
            v = int(v)
        return " ".join(str(v).split()) if not isinstance(v, str) else v.strip()

    def date(self, cellule, feuille: str, ligne: int, champ: str) -> date | None:
        v = self.brute(cellule, feuille, ligne, champ)
        if isinstance(v, datetime):
            return v.date()
        if isinstance(v, date):
            return v
        if isinstance(v, str) and v.strip():
            lue = lecture.date(v.strip())
            if lue is None:
                self.signaler(feuille, ligne, f"{champ} illisible « {v.strip()} ».")
            return lue
        if v not in (None, ""):
            self.signaler(feuille, ligne, f"{champ} illisible « {v} ».")
        return None

    def montant(self, cellule, feuille: str, ligne: int, champ: str, consequence: str = "ignoré") -> int | None:
        v = self.brute(cellule, feuille, ligne, champ, consequence)
        if v is None or (isinstance(v, str) and not v.strip()):
            return None
        try:
            if isinstance(v, bool):
                raise ValueError
            return en_centimes(v)
        except ValueError:
            self.signaler(feuille, ligne, f"{champ} illisible « {v} » ({consequence}).")
            return None

    def entier(self, cellule, feuille: str, ligne: int, champ: str) -> int | None:
        v = self.brute(cellule, feuille, ligne, champ)
        if v is None or v == "":
            return None
        try:
            n = float(str(v).replace(",", "."))
            if not n.is_integer():
                raise ValueError
            return int(n)
        except ValueError:
            self.signaler(feuille, ligne, f"{champ} illisible « {v} » (ignoré).")
            return None

    def oui(self, cellule, feuille: str, ligne: int, champ: str) -> bool:
        return self.texte(cellule, feuille, ligne, champ).lower() == "oui"


def _lignes(feuille: str, lignes: list[tuple[int, object]], lecteur: _Lecteur) -> list[int]:
    """Les numéros des lignes dont la clé est remplie ; une ligne vide avant la dernière remplie est signalée."""
    pleines = [n for n, cle in lignes if cle not in (None, "")]
    if not pleines:
        return []
    for n, cle in lignes:
        if cle in (None, "") and n < pleines[-1]:
            lecteur.signaler(feuille, n, "ligne vide au milieu du tableau (ignorée).")
    return pleines


def _table(wb, nom: str):
    for ws in wb.worksheets:
        if nom in ws.tables:
            return ws, ws.tables[nom].ref
    raise ValueError(f"Le classeur n'a pas de tableau « {nom} » : est-ce bien le classeur des finances ?")


def _colonnes(ws, ref: str, nom: str, voulues: list[str]) -> tuple[dict[str, int], int, int]:
    """{en-tête: numéro de colonne}, première et dernière ligne de données."""
    debut, fin = ref.split(":")
    c0, l0 = openpyxl.utils.cell.coordinate_from_string(debut)
    c1, l1 = openpyxl.utils.cell.coordinate_from_string(fin)
    i0, i1 = openpyxl.utils.column_index_from_string(c0), openpyxl.utils.column_index_from_string(c1)
    en_tetes = {" ".join(str(ws.cell(l0, i).value or "").split()).lower(): i for i in range(i0, i1 + 1)}
    trouvees = {}
    for v in voulues:
        cle = " ".join(v.split()).lower()
        if cle not in en_tetes:
            raise ValueError(f"Le tableau « {nom} » n'a pas de colonne « {v} » : est-ce bien le classeur des finances ?")
        trouvees[v] = en_tetes[cle]
    return trouvees, l0 + 1, l1


def _type(texte: str) -> str | None:
    return TYPES.get(sans_accents(texte))


# ================================================================== tableaux
def _operations(wb, lecteur: _Lecteur) -> list[dict]:
    ws, ref = _table(wb, "tblTransactions")
    col, l0, l1 = _colonnes(ws, ref, "tblTransactions", [
        "Date", "Type", "Catégorie", "Sous-catégorie", "Libellé", "Montant", "Compte", "Pointé", "Récurrent",
        "Commentaire", "Budget", "Règlement carte", "Référence"])
    f = ws.title
    c = lambda n, champ: ws.cell(n, col[champ])  # noqa: E731
    ops = []
    for n in _lignes(f, [(n, ws.cell(n, col["Date"]).value) for n in range(l0, l1 + 1)], lecteur):
        jour = lecteur.date(c(n, "Date"), f, n, "date")
        if jour is None:
            lecteur.signaler(f, n, "opération sans date lisible : non reprise.")
            continue
        genre = _type(lecteur.texte(c(n, "Type"), f, n, "type"))
        if genre is None:
            lecteur.signaler(f, n, "type ni « Revenu » ni « Dépense » : opération non reprise.")
            continue
        deja = len(lecteur.anomalies)
        montant = lecteur.montant(c(n, "Montant"), f, n, "montant", "opération reprise à 0")
        if montant is None:
            if len(lecteur.anomalies) == deja:  # vide : pas encore signalé
                lecteur.signaler(f, n, "montant vide : opération reprise à 0.")
            montant = 0
        elif montant < 0:
            lecteur.signaler(f, n, "montant négatif rendu positif (le type dit le sens).")
            montant = -montant
        categorie = lecteur.texte(c(n, "Catégorie"), f, n, "catégorie")
        sous = lecteur.texte(c(n, "Sous-catégorie"), f, n, "sous-catégorie")
        reglement = lecteur.date(c(n, "Règlement carte"), f, n, "règlement carte")
        ops.append({
            "date": jour.isoformat(), "type": genre, "categorie": categorie or _A_CLASSER,
            "sous_categorie": sous if categorie else _A_CLASSER,
            "libelle": lecteur.texte(c(n, "Libellé"), f, n, "libellé"), "montant": montant,
            "compte": lecteur.texte(c(n, "Compte"), f, n, "compte"),
            "pointee": int(lecteur.oui(c(n, "Pointé"), f, n, "pointé")),
            "recurrente": int(lecteur.oui(c(n, "Récurrent"), f, n, "récurrent")),
            "commentaire": lecteur.texte(c(n, "Commentaire"), f, n, "commentaire"),
            "budget": int(lecteur.texte(c(n, "Budget"), f, n, "budget").lower() != "non"),
            "date_reglement": reglement.isoformat() if reglement else None,
            "reference": lecteur.texte(c(n, "Référence"), f, n, "référence"),
        })
    return ops


def _heure(v) -> str:
    if isinstance(v, datetime):
        return v.strftime("%H:%M:%S")
    if isinstance(v, time):
        return v.strftime("%H:%M:%S")
    return str(v or "").strip()


def _paypal(wb, lecteur: _Lecteur) -> list[dict]:
    ws, ref = _table(wb, "tblPayPal")
    col, l0, l1 = _colonnes(ws, ref, "tblPayPal", [
        "Date", "Heure", "Marchand", "Nature", "Type PayPal", "État", "Montant", "N° de transaction", "Catégorie",
        "Sous-catégorie", "Correspondance bancaire", "Écart (j)"])
    f = ws.title
    c = lambda n, champ: ws.cell(n, col[champ])  # noqa: E731
    lignes, vues = [], set()
    for n in _lignes(f, [(n, ws.cell(n, col["N° de transaction"]).value) for n in range(l0, l1 + 1)], lecteur):
        jour = lecteur.date(c(n, "Date"), f, n, "date")
        if jour is None:
            lecteur.signaler(f, n, "ligne PayPal sans date lisible : non reprise.")
            continue
        numero = lecteur.texte(c(n, "N° de transaction"), f, n, "numéro de transaction")
        heure = _heure(lecteur.brute(c(n, "Heure"), f, n, "heure"))
        genre = lecteur.texte(c(n, "Type PayPal"), f, n, "type PayPal")
        etat = lecteur.texte(c(n, "État"), f, n, "état")
        cle = (numero.upper(), genre, etat, heure)
        if cle in vues:
            lecteur.signaler(f, n, f"transaction {numero} en double : non reprise.")
            continue
        vues.add(cle)
        correspondance = lecteur.brute(c(n, "Correspondance bancaire"), f, n, "correspondance bancaire")
        if isinstance(correspondance, datetime):
            correspondance = correspondance.date().isoformat()
        elif isinstance(correspondance, str) and correspondance.strip():
            lue = lecture.date(correspondance.strip()[:10])
            correspondance = lue.isoformat() if lue else None
        else:
            correspondance = None
        categorie = lecteur.texte(c(n, "Catégorie"), f, n, "catégorie") or None
        lignes.append({
            "date": jour.isoformat(), "heure": heure, "marchand": lecteur.texte(c(n, "Marchand"), f, n, "marchand"),
            "nature": lecteur.texte(c(n, "Nature"), f, n, "nature") or "Autre", "type_paypal": genre, "etat": etat,
            "montant": lecteur.montant(c(n, "Montant"), f, n, "montant") or 0, "numero": numero,
            "categorie": categorie,
            "sous_categorie": lecteur.texte(c(n, "Sous-catégorie"), f, n, "sous-catégorie") if categorie else None,
            "correspondance_date": correspondance,
            "ecart_jours": lecteur.entier(c(n, "Écart (j)"), f, n, "écart") if correspondance else None,
        })
    return lignes


def _imports(wb, lecteur: _Lecteur) -> list[dict]:
    ws, ref = _table(wb, "tblImports")
    col, l0, l1 = _colonnes(ws, ref, "tblImports", ["Date d'import", "Source", "Période début", "Période fin",
                                                    "Lignes", "Montant total", "Fichier", "Remarque"])
    f = ws.title
    c = lambda n, champ: ws.cell(n, col[champ])  # noqa: E731
    lignes = []
    for n in _lignes(f, [(n, ws.cell(n, col["Date d'import"]).value) for n in range(l0, l1 + 1)], lecteur):
        quand = lecteur.brute(c(n, "Date d'import"), f, n, "date d'import")
        if isinstance(quand, datetime):
            quand = quand.isoformat(timespec="seconds")
        else:
            jour = lecteur.date(c(n, "Date d'import"), f, n, "date d'import")
            if jour is None:
                lecteur.signaler(f, n, "import sans date lisible : non repris.")
                continue
            quand = f"{jour.isoformat()}T00:00:00"
        debut = lecteur.date(c(n, "Période début"), f, n, "période début")
        fin = lecteur.date(c(n, "Période fin"), f, n, "période fin")
        lignes.append({
            "date_import": quand, "source": lecteur.texte(c(n, "Source"), f, n, "source"),
            "debut": debut.isoformat() if debut else None, "fin": fin.isoformat() if fin else None,
            "lignes": lecteur.entier(c(n, "Lignes"), f, n, "lignes") or 0,
            "montant": lecteur.montant(c(n, "Montant total"), f, n, "montant total") or 0,
            "fichier": lecteur.texte(c(n, "Fichier"), f, n, "fichier"),
            "remarque": lecteur.texte(c(n, "Remarque"), f, n, "remarque"),
        })
    return lignes


# =============================================================== Paramètres
def _plage(ws, lecteur: _Lecteur, cle: str, premiere: int, derniere: int) -> list[int]:
    return _lignes(ws.title, [(n, ws[f"{cle}{n}"].value) for n in range(premiere, derniere + 1)], lecteur)


def _mois(texte: str) -> int | None:
    plie = sans_accents(texte)
    for i, nom in enumerate(MOIS, start=1):
        if plie == sans_accents(nom):
            return i
    return None


def _referentiels(wb, d: DonneesClasseur, lecteur: _Lecteur) -> None:
    if "Paramètres" not in wb.sheetnames:
        raise ValueError("Le classeur n'a pas de feuille « Paramètres » : est-ce bien le classeur des finances ?")
    ws = wb["Paramètres"]
    f = ws.title
    t = lambda coord, n, champ: lecteur.texte(ws[coord], f, n, champ)  # noqa: E731

    natures = {}
    for n in _plage(ws, lecteur, "AH", 5, 29):
        natures[t(f"AH{n}", n, "catégorie")] = NATURES.get(sans_accents(t(f"AI{n}", n, "nature")))
    variables = set()
    if "Prévision annuelle" in wb.sheetnames:
        prev = wb["Prévision annuelle"]
        # A16, A17 : les catégories de revenu à part ; A25:A33 : les budgets variables (prevision.md § 2)
        variables = {lecteur.texte(prev[f"A{n}"], prev.title, n, "catégorie") for n in (16, 17, *range(25, 34))} - {""}
    noms = set()
    for n in _plage(ws, lecteur, "A", 5, 200):
        nom, genre = t(f"A{n}", n, "catégorie"), _type(t(f"B{n}", n, "type"))
        if genre is None:
            lecteur.signaler(f, n, f"la catégorie « {nom} » n'a pas de type Revenu / Dépense : non reprise.")
            continue
        if nom.lower() in noms:
            lecteur.signaler(f, n, f"catégorie « {nom} » en double : non reprise.")
            continue
        noms.add(nom.lower())
        d.categories.append({"nom": nom, "type": genre, "nature": natures.get(nom), "budget_variable": nom in variables})
    for nom in sorted(variables - {c["nom"] for c in d.categories}):
        lecteur.signaler("Prévision annuelle", 25, f"budget variable « {nom} » : catégorie inconnue.")
    connues = {c["nom"] for c in d.categories}
    vues = set()
    for n in _plage(ws, lecteur, "E", 5, 400):
        cat, nom = t(f"D{n}", n, "catégorie"), t(f"E{n}", n, "sous-catégorie")
        if cat not in connues:
            lecteur.signaler(f, n, f"sous-catégorie « {nom} » d'une catégorie inconnue « {cat} » : non reprise.")
            continue
        if (cat, nom.lower()) in vues:
            continue
        vues.add((cat, nom.lower()))
        d.sous_categories.append({"categorie": cat, "nom": nom})

    comptes = []
    for n in _plage(ws, lecteur, "H", 5, 60):
        nom = t(f"H{n}", n, "compte")
        if nom.lower() in {c["nom"].lower() for c in comptes}:
            lecteur.signaler(f, n, f"compte « {nom} » en double : non repris.")
            continue
        plie = sans_accents(nom)
        carte = None
        if plie.startswith("carte"):
            nature = "carte"
            trouve = _CARTE.search(nom)
            carte = trouve.group(1) if trouve else None
            if carte is None:
                lecteur.signaler(f, n, f"la carte « {nom} » n'a pas de numéro à 4 chiffres : ses relevés ne la trouveront pas.")
        elif "livret" in plie or "pargne" in plie:
            nature = "epargne"
        else:
            nature = "courant"
        comptes.append({"nom": nom, "nature": nature, "numero_compte": None, "numero_carte": carte, "decouvert": 0})
    courant = next((c for c in comptes if c["nom"] == "Compte courant"),
                   next((c for c in comptes if c["nature"] == "courant"), None))
    if courant:
        courant["decouvert"] = abs(lecteur.montant(ws["I5"], f, 5, "découvert autorisé") or 0)
        numeros = [i["source"].split(" ", 1)[1].strip() for i in d.imports
                   if i["source"].lower().startswith("compte ") and i["source"].split(" ", 1)[1].strip()]
        if numeros:
            courant["numero_compte"] = max(set(numeros), key=numeros.count)
    d.comptes = comptes

    for n in _plage(ws, lecteur, "J", 5, 40):
        nom = t(f"J{n}", n, "périodicité")
        occurrences = lecteur.entier(ws[f"K{n}"], f, n, "nombre d'échéances")
        if not occurrences or occurrences < 1:
            lecteur.signaler(f, n, f"périodicité « {nom} » sans nombre d'échéances : non reprise.")
            continue
        mois_texte = t(f"L{n}", n, "1er mois")
        premier = _mois(mois_texte) if mois_texte else None
        if mois_texte and premier is None:
            lecteur.signaler(f, n, f"1er mois « {mois_texte} » illisible (ignoré).")
        if nom.lower() in {p["nom"].lower() for p in d.periodicites}:
            lecteur.signaler(f, n, f"périodicité « {nom} » en double : non reprise.")
            continue
        d.periodicites.append({"nom": nom, "occurrences": occurrences, "premier_mois": premier,
                               "mois_consecutifs": sans_accents(nom).startswith("mensuel")})

    mots = set()
    for n in _plage(ws, lecteur, "M", 5, 200):
        mot = t(f"M{n}", n, "mot-clé").upper()
        if mot in mots:
            lecteur.signaler(f, n, f"règle « {mot} » en double : la première l'emporte.")
            continue
        mots.add(mot)
        d.regles.append((mot, t(f"N{n}", n, "catégorie"), t(f"O{n}", n, "sous-catégorie")))

    paires = set()
    for n in _plage(ws, lecteur, "U", 5, 200):
        cb, sb = t(f"U{n}", n, "catégorie banque"), t(f"V{n}", n, "sous-catégorie banque")
        if (cb.lower(), sb.lower()) in paires:
            lecteur.signaler(f, n, f"correspondance « {cb} / {sb} » en double : la première l'emporte.")
            continue
        paires.add((cb.lower(), sb.lower()))
        d.correspondances.append((cb, sb, t(f"W{n}", n, "catégorie"), t(f"X{n}", n, "sous-catégorie")))

    def hypothese(cle: str, coord: str, libelle: str, commentaire: str) -> None:
        brute = lecteur.brute(ws[coord], f, int(coord[1:]), libelle)
        if brute is None or brute == "":
            return
        try:
            valeur = float(str(brute).replace(",", ".").replace("%", "")) / (100 if "%" in str(brute) else 1)
        except ValueError:
            lecteur.signaler(f, int(coord[1:]), f"{libelle} illisible « {brute} » (ignorée).")
            return
        d.hypotheses.append({"cle": cle, "libelle": libelle, "valeur": valeur, "commentaire": commentaire})

    hypothese("taux_livret_a", TAUX_LIVRET, t("F4", 4, "libellé") or "Taux du Livret A", "")
    for coord, cle in HYPOTHESES_PARAMETRES.items():
        n = int(coord[1:])
        hypothese(cle, coord, t(f"Q{n}", n, "libellé") or cle, t(f"S{n}", n, "commentaire"))


# ================================================================ récurrent
CHARGES = ["Libellé", "Catégorie", "Sous-catégorie", "Montant par échéance", "Périodicité", "Jour de prélèvement",
           "Commentaire", "Contrôle doublon", "Projection", "Prévision", "Libellé bancaire", "1er mois"]
REVENUS = ["Libellé", "Catégorie", "Sous-catégorie", "Montant par échéance", "Périodicité", "Jour d'encaissement",
           "Commentaire", "Projection"]
ECHELONNE = "Échelonné :"
POSTES_PREVISION = {16: "revenu", 17: "revenu", 18: "autres_revenus", 22: "charges",
                    **{n: "budget" for n in range(25, 34)}, 40: "debits_differes"}
MODES_PREVISION = {"auto": "Auto", "reel": "Réel", "simulation": "Simulation"}


def _commun(ws, lecteur: _Lecteur, n: int, c, d: DonneesClasseur, quoi: str) -> dict:
    """Les colonnes communes aux charges et aux revenus ; la périodicité hors liste est gardée et signalée."""
    f = ws.title
    connues = {p["nom"].lower(): p["nom"] for p in d.periodicites}
    periodicite = lecteur.texte(c(n, "Périodicité"), f, n, "périodicité")
    if periodicite and periodicite.lower() not in connues:
        lecteur.signaler(f, n, f"périodicité « {periodicite} » absente de Paramètres (gardée telle quelle).")
    montant = lecteur.montant(c(n, "Montant par échéance"), f, n, "montant")
    if montant is not None and montant < 0:
        lecteur.signaler(f, n, "montant négatif rendu positif.")
        montant = -montant
    jour = lecteur.entier(c(n, quoi), f, n, "jour")
    if jour is not None and not 1 <= jour <= 31:
        lecteur.signaler(f, n, f"jour « {jour} » hors de 1 à 31 (ignoré).")
        jour = None
    return {"libelle": lecteur.texte(c(n, "Libellé"), f, n, "libellé"),
            "categorie": lecteur.texte(c(n, "Catégorie"), f, n, "catégorie"),
            "sous_categorie": lecteur.texte(c(n, "Sous-catégorie"), f, n, "sous-catégorie"), "montant": montant,
            "periodicite": connues.get(periodicite.lower(), periodicite), "jour": jour,
            "commentaire": lecteur.texte(c(n, "Commentaire"), f, n, "commentaire")}


def _non(lecteur: _Lecteur, cellule, f: str, n: int, champ: str) -> int:
    return int(lecteur.texte(cellule, f, n, champ).lower() != "non")


def _recurrent(wb, d: DonneesClasseur, lecteur: _Lecteur) -> None:
    ws, ref = _table(wb, "tblCharges")
    col, l0, l1 = _colonnes(ws, ref, "tblCharges", CHARGES)
    f = ws.title
    c = lambda n, champ: ws.cell(n, col[champ])  # noqa: E731
    lignes_echelonnes: dict[int, tuple[str, str]] = {}
    for n in _lignes(f, [(n, ws.cell(n, col["Libellé"]).value) for n in range(l0, l1 + 1)], lecteur):
        if lecteur.texte(c(n, "Libellé"), f, n, "libellé").startswith(ECHELONNE):
            lignes_echelonnes[n] = (lecteur.texte(c(n, "Catégorie"), f, n, "catégorie"),
                                    lecteur.texte(c(n, "Sous-catégorie"), f, n, "sous-catégorie"))
            continue
        charge = _commun(ws, lecteur, n, c, d, "Jour de prélèvement")
        premier = lecteur.brute(c(n, "1er mois"), f, n, "1er mois")
        mois = None
        if isinstance(premier, (int, float)) and not isinstance(premier, bool) and 1 <= premier <= 12:
            mois = int(premier)
        elif premier not in (None, ""):
            mois = _mois(str(premier).strip())
            if mois is None:
                lecteur.signaler(f, n, f"1er mois illisible « {premier} » (ignoré).")
        controle = sans_accents(lecteur.texte(c(n, "Contrôle doublon"), f, n, "contrôle doublon")).upper()
        d.charges.append({**charge, "projection": _non(lecteur, c(n, "Projection"), f, n, "projection"),
                          "prevision": _non(lecteur, c(n, "Prévision"), f, n, "prévision"),
                          "libelle_bancaire": lecteur.texte(c(n, "Libellé bancaire"), f, n, "libellé bancaire"),
                          "premier_mois": mois, "doublon_verifie": int(controle == "VERIFIE")})

    ws, ref = _table(wb, "tblRevenus")
    col, l0, l1 = _colonnes(ws, ref, "tblRevenus", REVENUS)
    f = ws.title
    c = lambda n, champ: ws.cell(n, col[champ])  # noqa: E731
    for n in _lignes(f, [(n, ws.cell(n, col["Libellé"]).value) for n in range(l0, l1 + 1)], lecteur):
        d.revenus.append({**_commun(ws, lecteur, n, c, d, "Jour d'encaissement"),
                          "projection": _non(lecteur, c(n, "Projection"), f, n, "projection")})

    if "Échelonnés" not in wb.sheetnames:
        return
    ws = wb["Échelonnés"]
    f = ws.title
    for n in _plage(ws, lecteur, "A", 16, 35):
        marchand = lecteur.texte(ws[f"A{n}"], f, n, "marchand")
        total = lecteur.montant(ws[f"C{n}"], f, n, "montant total")
        echeances = lecteur.entier(ws[f"D{n}"], f, n, "nombre d'échéances")
        premiere = lecteur.date(ws[f"F{n}"], f, n, "1re échéance")
        if not total or total <= 0 or echeances is None or not 2 <= echeances <= 24 or premiere is None:
            lecteur.signaler(f, n, f"plan « {marchand} » incomplet (montant, échéances ou 1re échéance) : non repris.")
            continue
        ligne = lecteur.entier(ws[f"M{n}"], f, n, "ligne de charge")
        if ligne not in lignes_echelonnes:
            lecteur.signaler(f, n, f"plan « {marchand} » sans ligne « {ECHELONNE} » dans les charges :"
                                   " repris sans catégorie.")
        categorie, sous_categorie = lignes_echelonnes.get(ligne, ("", ""))
        d.echelonnes.append({"marchand": marchand, "montant_total": total, "echeances": echeances,
                             "premiere_echeance": premiere.isoformat(), "categorie": categorie,
                             "sous_categorie": sous_categorie,
                             "paye_via": lecteur.texte(ws[f"B{n}"], f, n, "payé via")})


def _prevision(wb, wf, lecteur: _Lecteur) -> dict | None:
    """Année analysée, modes, réglages et saisies par-dessus (une constante là où le classeur pose une formule)."""
    if "Prévision annuelle" not in wb.sheetnames:
        return None
    annee = lecteur.entier(wb["Paramètres"]["R9"], "Paramètres", 9, "année analysée") if "Paramètres" in wb.sheetnames else None
    if annee is None:
        lecteur.signaler("Prévision annuelle", 1, "année analysée (Paramètres R9) illisible : prévision non reprise.")
        return None
    ws = wb["Prévision annuelle"]
    f = ws.title
    modes = {}
    for m in range(1, 13):
        texte = lecteur.texte(ws.cell(12, m + 1), f, 12, "mode")
        mode = MODES_PREVISION.get(sans_accents(texte))
        if mode is None:
            lecteur.signaler(f, 12, f"mode « {texte} » de {MOIS[m - 1]} inconnu : Auto.")
        modes[m] = mode or "Auto"
    postes = {}
    for n, poste in POSTES_PREVISION.items():
        categorie = lecteur.texte(ws[f"A{n}"], f, n, "poste") if poste in ("revenu", "budget") else ""
        if poste in ("revenu", "budget") and not categorie:
            continue
        postes[n] = (poste, categorie)
    reglages = {}
    for n, cle in postes.items():
        if cle[0] != "charges":
            valeur = lecteur.montant(ws[f"O{n}"], f, n, "réglage")
            if valeur is not None:
                reglages[cle] = valeur
    saisies = {}
    formules = wf[f]
    for n, ligne in enumerate(formules.iter_rows(min_row=16, max_row=40, min_col=2, max_col=13, values_only=True),
                              start=16):
        if n not in postes:
            continue
        for m, v in enumerate(ligne, start=1):
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                saisies[(*postes[n], m)] = en_centimes(v)
            elif isinstance(v, str) and v.strip() and not v.startswith("="):
                lecteur.signaler(f, n, f"saisie texte « {v.strip()} » en {MOIS[m - 1]} (ignorée).")
    return {"annee": annee, "modes": modes, "reglages": reglages, "saisies": saisies}


def _rapprochement(wb, d: DonneesClasseur, lecteur: _Lecteur) -> dict | None:
    if "Tableau de bord" not in wb.sheetnames:
        return None
    ws = wb["Tableau de bord"]
    f = ws.title
    compte = lecteur.texte(ws["C32"], f, 32, "compte à rapprocher")
    if not compte:
        return None
    if compte not in {c["nom"] for c in d.comptes}:
        lecteur.signaler(f, 32, f"compte à rapprocher « {compte} » absent de Paramètres (gardé tel quel).")
    return {"compte": compte, "solde_depart": lecteur.montant(ws["C33"], f, 33, "solde de départ") or 0,
            "solde_releve": lecteur.montant(ws["C37"], f, 37, "solde du relevé")}


# Flux budget, colonne F : le bloc forcé, écrit sans accents dans le classeur.
BLOCS_DU_CLASSEUR = {"depenses incompressibles": "incompressible", "depenses compressibles": "pilotable",
                     "epargne": "epargne", "mixte": "mixte"}
FLUX_BUDGET = "Flux budget"


def _blocs_budget(wb, d: DonneesClasseur, lecteur: _Lecteur) -> list[dict]:
    """Les blocs forcés (A18:A42 catégorie, F18:F42 bloc) ; une ligne sans bloc reste en automatique."""
    if FLUX_BUDGET not in wb.sheetnames:
        return []
    ws, connues, blocs = wb[FLUX_BUDGET], {c["nom"] for c in d.categories}, []
    for n in range(18, 43):
        categorie = lecteur.texte(ws[f"A{n}"], FLUX_BUDGET, n, "catégorie")
        saisi = lecteur.texte(ws[f"F{n}"], FLUX_BUDGET, n, "bloc forcé")
        if not categorie or not saisi:
            continue
        bloc = BLOCS_DU_CLASSEUR.get(sans_accents(saisi))
        if bloc is None:
            lecteur.signaler(FLUX_BUDGET, n, f"bloc forcé « {saisi} » inconnu (catégorie laissée en automatique).")
        elif categorie not in connues:
            lecteur.signaler(FLUX_BUDGET, n, f"bloc forcé d'une catégorie absente de Paramètres « {categorie} »"
                                             " (ignoré).")
        else:
            blocs.append({"categorie": categorie, "bloc": bloc})
    return blocs


EPARGNE = "Épargne"


def _livrets(wb, d: DonneesClasseur, lecteur: _Lecteur) -> list[dict]:
    """Les livrets (lignes 11 à 14, clé B) et leurs soldes de l'année analysée (R9) : A titulaire, B sous-catégorie,
    C solde au 1er janvier, I solde relevé (0 : non saisi). La catégorie est celle du référentiel qui contient la
    sous-catégorie, de préférence de nature Épargne."""
    if EPARGNE not in wb.sheetnames:
        return []
    ws, f = wb[EPARGNE], EPARGNE
    natures = {c["nom"]: c["nature"] for c in d.categories}
    r9 = wb["Paramètres"]["R9"].value if "Paramètres" in wb.sheetnames else None   # illisible : signalé par la prévision
    annee = int(r9) if isinstance(r9, int | float) and not isinstance(r9, bool) and float(r9).is_integer() else None
    livrets, vus = [], set()
    for n in range(11, 15):
        titulaire = lecteur.texte(ws[f"A{n}"], f, n, "titulaire")
        sous_categorie = lecteur.texte(ws[f"B{n}"], f, n, "sous-catégorie")
        if not sous_categorie:
            if titulaire:
                lecteur.signaler(f, n, f"livret de « {titulaire} » sans sous-catégorie (ignoré).")
            continue
        categories = sorted((s["categorie"] for s in d.sous_categories if s["nom"] == sous_categorie),
                            key=lambda c: natures.get(c) != "Épargne")
        if not categories:
            lecteur.signaler(f, n, f"sous-catégorie « {sous_categorie} » absente de Paramètres (livret ignoré).")
            continue
        if (categories[0], sous_categorie) in vus:
            lecteur.signaler(f, n, f"un livret est déjà rattaché à « {sous_categorie} » (ignoré).")
            continue
        vus.add((categories[0], sous_categorie))
        if not titulaire:
            lecteur.signaler(f, n, f"livret sans titulaire (nommé « {sous_categorie} »).")
            titulaire = sous_categorie
        soldes = {}
        for champ, cellule, libelle in (("solde_debut", "C", "solde au 1er janvier"), ("solde_releve", "I", "solde relevé")):
            montant = lecteur.montant(ws[f"{cellule}{n}"], f, n, libelle)
            if montant is not None and montant < 0:
                lecteur.signaler(f, n, f"{libelle} négatif (ignoré).")
                montant = None
            soldes[champ] = montant
        if not soldes["solde_releve"]:
            soldes["solde_releve"] = None
        livrets.append({"titulaire": titulaire, "categorie": categories[0], "sous_categorie": sous_categorie,
                        "annee": annee, **soldes})
    return livrets


@contextmanager
def ouvrir(chemin: Path, *, formules: bool = False) -> Iterator:
    """Le classeur ouvert sur une copie (il peut rester ouvert dans Excel), avec les valeurs enregistrées.
    `formules` : rend en plus (couple) une lecture des formules, pour reconnaître les saisies par-dessus."""
    chemin = Path(chemin)
    with tempfile.TemporaryDirectory(prefix="pecule-reprise-") as temp:
        copie = Path(temp) / ("classeur" + (".xlsm" if chemin.suffix.lower() == ".xlsm" else ".xlsx"))
        try:
            shutil.copyfile(chemin, copie)
        except OSError:
            raise ValueError(f"Impossible de lire « {chemin.name} ».") from None
        try:
            with warnings.catch_warnings():  # extensions d'Excel que openpyxl ne connaît pas (mises en forme…)
                warnings.simplefilter("ignore")
                wb = openpyxl.load_workbook(copie, data_only=True, read_only=False, keep_vba=False)
                wf = openpyxl.load_workbook(copie, data_only=False, read_only=True, keep_vba=False) if formules else None
        except (InvalidFileException, zipfile.BadZipFile, KeyError, OSError):
            raise ValueError(f"« {chemin.name} » n'est pas un classeur Excel lisible.") from None
        try:
            yield (wb, wf) if formules else wb
        finally:
            wb.close()
            if wf is not None:
                wf.close()


def lire(chemin: Path) -> DonneesClasseur:
    """Lit le classeur (sur une copie, sans le modifier)."""
    chemin = Path(chemin)
    d = DonneesClasseur(chemin=chemin)
    lecteur = _Lecteur(d.anomalies)
    with ouvrir(chemin, formules=True) as (wb, wf):
        d.imports = _imports(wb, lecteur)
        _referentiels(wb, d, lecteur)
        d.operations = _operations(wb, lecteur)
        d.paypal = _paypal(wb, lecteur)
        _recurrent(wb, d, lecteur)
        d.prevision = _prevision(wb, wf, lecteur)
        d.rapprochement = _rapprochement(wb, d, lecteur)
        d.blocs_budget = _blocs_budget(wb, d, lecteur)
        d.livrets = _livrets(wb, d, lecteur)
        maison.lire_compteurs(wb, d, lecteur)
        maison.lire_fiscalite(wb, wf, d, lecteur)
    d.anomalies[:] = _dans_l_ordre(d.anomalies)
    return d


def _dans_l_ordre(anomalies: list[str]) -> list[str]:
    """Feuille par feuille (dans l'ordre de lecture), puis par numéro de ligne."""
    feuilles: dict[str, int] = {}

    def cle(texte: str) -> tuple[int, int]:
        m = re.match(r"(.*?), ligne (\d+) : ", texte)
        feuille, ligne = (m.group(1), int(m.group(2))) if m else (texte, 0)
        return feuilles.setdefault(feuille, len(feuilles)), ligne
    return sorted(anomalies, key=cle)
