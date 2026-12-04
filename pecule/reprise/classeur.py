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


@contextmanager
def ouvrir(chemin: Path) -> Iterator[openpyxl.Workbook]:
    """Le classeur ouvert sur une copie (il peut rester ouvert dans Excel), avec les valeurs enregistrées."""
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
        except (InvalidFileException, zipfile.BadZipFile, KeyError, OSError):
            raise ValueError(f"« {chemin.name} » n'est pas un classeur Excel lisible.") from None
        try:
            yield wb
        finally:
            wb.close()


def lire(chemin: Path) -> DonneesClasseur:
    """Lit le classeur (sur une copie, sans le modifier)."""
    chemin = Path(chemin)
    d = DonneesClasseur(chemin=chemin)
    lecteur = _Lecteur(d.anomalies)
    with ouvrir(chemin) as wb:
        d.imports = _imports(wb, lecteur)
        _referentiels(wb, d, lecteur)
        d.operations = _operations(wb, lecteur)
        d.paypal = _paypal(wb, lecteur)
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
