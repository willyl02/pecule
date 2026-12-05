"""Fabrique un classeur Excel inventé, avec les feuilles, tableaux et colonnes du vrai (docs/reference/reprise.md),
rempli avec le foyer fictif. Il sert aux tests de la reprise et de la comparaison ; le dépôt ne contient aucun
classeur.
"""
from __future__ import annotations

import sqlite3
import tempfile
from datetime import date, datetime, time
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import openpyxl
from openpyxl.workbook.defined_name import DefinedName
from openpyxl.worksheet.table import Table, TableStyleInfo
from openpyxl.writer.excel import ExcelWriter

from ..argent import diviser
from ..echeancier import libelle_echelonne
from ..reprise.classeur import HYPOTHESES_PARAMETRES, MOIS, TAUX_LIVRET
from . import maison
from .foyer import FoyerFictif

FEUILLES = ["Tableau de bord", "Prévision annuelle", "Transactions", "Cartes", "PayPal", "Charges récurrentes",
            "Échelonnés", "Revenus récurrents", "Surveillance", "Épargne", "Explorateur", "Tendances", "Analyse",
            "Graphiques", "Données graph", "Import CSV", "Journal imports", "Paramètres", "Taxe foncière",
            "Impôt sur le revenu", "Fiscalité locale", "Lisez-moi", "Code VBA", "Flux budget", "Eau", "Électricité"]
EN_TETES = {
    "tblTransactions": ["Date", "Type", "Catégorie", "Sous-catégorie", "Libellé", "Montant", "Compte", "Pointé",
                        "Récurrent", "Commentaire", "Année", "Mois", "Budget", "Règlement carte", "Référence", "À pointer"],
    "tblPayPal": ["Date", "Heure", "Marchand", "Nature", "Type PayPal", "État", "Montant", "N° de transaction",
                  "Catégorie", "Sous-catégorie", "Correspondance bancaire", "Écart (j)"],
    "tblCharges": ["Libellé", "Catégorie", "Sous-catégorie", "Montant\npar échéance", "Périodicité", "Occ. / an",
                   "Coût annuel", "Coût\nmensualisé", "Jour de\nprélèvement", "Commentaire", "Contrôle doublon",
                   "Projection", "Prévision", "Libellé bancaire", "1er mois"],
    "tblRevenus": ["Libellé", "Catégorie", "Sous-catégorie", "Montant\npar échéance", "Périodicité", "Occ. / an",
                   "Total annuel", "Montant\nmensualisé", "Jour\nd'encaissement", "Commentaire", "Projection"],
    "tblImports": ["Date d'import", "Source", "Période début", "Période fin", "Lignes", "Montant total", "Fichier",
                   "Remarque"],
}
LIGNES_VIDES_EN_FIN = 5   # comme le vrai, dont les tableaux vont plus loin que les données
FIN_CHARGES, FIN_REVENUS = 43, 24   # tblCharges A4:O43, tblRevenus A4:K24 : des tableaux de taille fixe
DATE_DU_CLASSEUR = date(2026, 12, 2)   # dernier enregistrement du classeur inventé (« aujourd'hui » de ses formules)
EN_TETES_ECHELONNES = ["Marchand", "Payé via", "Montant total", "Échéances", "Montant par\néchéance", "1re échéance",
                       "Dernière\néchéance", "Déjà\npayées", "Reste à payer", "Avancement", "Statut",
                       "Prochaine\néchéance", "Ligne de\ncharge"]
NOMS = [m.capitalize() for m in MOIS]
NATURES_HORS = {"Revenu": "Revenu", "Paiements non ventilés": "Non classé", "Banque": "Hors budget"}


def _jour(iso: str | None) -> datetime | None:
    return datetime.fromisoformat(iso) if iso else None


def _euros(centimes: int | None) -> float | None:
    return None if centimes is None else centimes / 100


def _oui(v) -> str:
    return "Oui" if v else "Non"


def _tableau(ws, nom: str, lignes: list[list], colonne: str = "A", ligne_entete: int = 4, fin: int | None = None) -> None:
    en_tetes = EN_TETES[nom]
    for i, titre in enumerate(en_tetes, start=1):
        ws.cell(ligne_entete, i, titre)
    for r, valeurs in enumerate(lignes, start=ligne_entete + 1):
        for i, v in enumerate(valeurs, start=1):
            ws.cell(r, i, v)
    fin = fin or ligne_entete + max(1, len(lignes) + LIGNES_VIDES_EN_FIN)
    derniere = openpyxl.utils.get_column_letter(len(en_tetes))
    table = Table(displayName=nom, ref=f"{colonne}{ligne_entete}:{derniere}{fin}")
    table.tableStyleInfo = TableStyleInfo(name="TableStyleMedium2", showRowStripes=True)
    ws.add_table(table)


def _parametres(ws, foyer: FoyerFictif) -> None:
    ws["A1"], ws["A2"] = "Paramètres", "Poste de pilotage (classeur inventé pour les tests)."
    for col, titre in {"A": "Catégorie", "B": "Type", "C": "Nb sous-cat.", "D": "Catégorie", "E": "Sous-catégorie",
                       "F": "Taux du Livret A", "G": "Type", "H": "Compte", "I": "Découvert autorisé",
                       "J": "Périodicité", "K": "Occ. / an", "L": "1er mois", "M": "Mot-clé (libellé bancaire)",
                       "N": "Catégorie", "O": "Sous-catégorie", "Q": "Hypothèse / taux de calcul", "R": "Valeur",
                       "S": "Origine, source, commentaire", "U": "Catégorie banque", "V": "Sous-catégorie banque",
                       "W": "→ Notre catégorie", "X": "→ Notre sous-catégorie", "AH": "Catégorie",
                       "AI": "Nature 50/30/20"}.items():
        ws[f"{col}4"] = titre
    for r, c in enumerate(foyer.categories, start=5):
        ws[f"A{r}"], ws[f"B{r}"], ws[f"C{r}"] = c["nom"], c["type"], len(c["sous_categories"])
        # comme le vrai : des étiquettes qui ne sont pas des natures (Revenu, Non classé, Hors budget)
        hors = NATURES_HORS["Revenu"] if c["type"] == "Revenu" else NATURES_HORS.get(c["nom"])
        ws[f"AH{r}"], ws[f"AI{r}"] = c["nom"], c["nature"] or hors
    sous = [(c["nom"], s) for c in foyer.categories for s in c["sous_categories"]]
    for r, (cat, nom) in enumerate(sous, start=5):
        ws[f"D{r}"], ws[f"E{r}"] = cat, nom
    ws["G5"], ws["G6"] = "Revenu", "Dépense"
    courant = next((c for c in foyer.comptes if c["nom"] == "Compte courant"),
                   next(c for c in foyer.comptes if c["nature"] == "courant"))
    for r, c in enumerate(foyer.comptes, start=5):
        ws[f"H{r}"] = c["nom"]
    ws["I5"] = _euros(courant["decouvert"])
    for r, p in enumerate(foyer.periodicites, start=5):
        ws[f"J{r}"], ws[f"K{r}"] = p["nom"], p["occurrences"]
        ws[f"L{r}"] = MOIS[p["premier_mois"] - 1].capitalize() if p["premier_mois"] else None
    for r, (mot, cat, sc) in enumerate(foyer.regles, start=5):
        ws[f"M{r}"], ws[f"N{r}"], ws[f"O{r}"] = mot, cat, sc or None
    hypotheses = {h["cle"]: h for h in foyer.hypotheses}
    ws[TAUX_LIVRET] = hypotheses.get("taux_livret_a", {}).get("valeur")
    for cellule, cle in HYPOTHESES_PARAMETRES.items():
        h = hypotheses.get(cle)
        if h:
            ligne = cellule[1:]
            ws[f"Q{ligne}"], ws[cellule], ws[f"S{ligne}"] = h["libelle"], h["valeur"], h["commentaire"] or None
    ws["Q9"], ws["R9"] = "Année analysée (tableau de bord & analyse)", 2026
    ws["Q10"], ws["R10"] = "Dossier de sauvegarde (vide = à côté du classeur)", None
    ws["Q11"], ws["R11"] = "Nombre de sauvegardes conservées", 20
    for r, (cb, sb, cat, sc) in enumerate(foyer.correspondances, start=5):
        ws[f"U{r}"], ws[f"V{r}"], ws[f"W{r}"], ws[f"X{r}"] = cb, sb or None, cat, sc or None


def _mois(n: int | None) -> str | None:
    return MOIS[n - 1].capitalize() if n else None


def _recurrent(feuilles: dict, foyer: FoyerFictif) -> None:
    """tblCharges (dont une ligne « Échelonné : » par plan, comme l'ajout du classeur), tblRevenus, Échelonnés."""
    def calculs(r: int) -> list[str]:
        return [f"=IFERROR(VLOOKUP(E{r},Paramètres!$J$5:$K$60,2,FALSE),0)", f"=D{r}*F{r}", f"=G{r}/12"]
    charges = []
    for i, c in enumerate(foyer.charges):
        r = 5 + i
        charges.append([c["libelle"], c["categorie"], c["sous_categorie"] or None, _euros(c["montant"]), c["periodicite"],
                        *calculs(r), c["jour"], c["commentaire"] or None, "VÉRIFIÉ" if c["doublon_verifie"] else None,
                        _oui(c["projection"]), _oui(c["prevision"]), c["libelle_bancaire"] or None,
                        _mois(c["premier_mois"])])
    lignes_plans = []
    for e in foyer.echelonnes:
        r = 5 + len(charges)
        premiere = _jour(e["premiere_echeance"])
        montant = diviser(e["montant_total"], e["echeances"])
        charges.append([libelle_echelonne(e), e["categorie"], e["sous_categorie"] or None, _euros(montant),
                        f"Mensuel ({e['echeances']} mois)", *calculs(r), premiere.day,
                        f"Paiement en {e['echeances']} fois de {e['montant_total'] / 100:.2f} € dès le {premiere:%d/%m/%Y}",
                        "VÉRIFIÉ", "Oui", "Oui", None, _mois(premiere.month)])
        lignes_plans.append(r)
    ch = feuilles["Charges récurrentes"]
    ch["A1"] = "Charges récurrentes"
    _tableau(ch, "tblCharges", charges, fin=FIN_CHARGES)
    ch["A45"], ch["G45"], ch["H45"] = "TOTAL CHARGES FIXES", f"=SUM(G5:G{FIN_CHARGES})", f"=SUM(H5:H{FIN_CHARGES})"
    ch["P4"], ch["Q4"] = "Catégorie", "Coût annuel"
    depenses = [c["nom"] for c in foyer.categories if c["type"] != "Revenu"]
    for r, nom in enumerate(depenses[:30], start=5):
        ch[f"P{r}"], ch[f"Q{r}"] = nom, f"=SUMIFS($G$5:$G${FIN_CHARGES},$B$5:$B${FIN_CHARGES},P{r})"
    ch["P35"], ch["Q35"] = "TOTAL", "=SUM(Q5:Q34)"

    rv = feuilles["Revenus récurrents"]
    rv["A1"] = "Revenus récurrents"
    _tableau(rv, "tblRevenus", [[x["libelle"], x["categorie"], x["sous_categorie"] or None, _euros(x["montant"]),
                                 x["periodicite"], *calculs(5 + i), x["jour"], x["commentaire"] or None,
                                 _oui(x["projection"])] for i, x in enumerate(foyer.revenus)], fin=FIN_REVENUS)
    rv["A26"], rv["G26"] = "TOTAL", f"=SUM(G5:G{FIN_REVENUS})"

    ec = feuilles["Échelonnés"]
    for r, libelle in enumerate(["AJOUTER UN PAIEMENT", "Marchand", "Montant total", "Nombre d'échéances",
                                 "Date de la 1re échéance", "Catégorie", "Sous-catégorie", "Payé via"], start=4):
        ec[f"A{r}"] = libelle
    for c, titre in enumerate(EN_TETES_ECHELONNES, start=1):
        ec.cell(15, c, titre)
    for r, (e, ligne) in enumerate(zip(foyer.echelonnes, lignes_plans), start=16):
        ec[f"A{r}"], ec[f"B{r}"], ec[f"C{r}"], ec[f"D{r}"] = (e["marchand"], e["paye_via"], _euros(e["montant_total"]),
                                                              e["echeances"])
        ec[f"E{r}"], ec[f"F{r}"] = f'=IF(N(C{r})=0,"",ROUND(C{r}/D{r},2))', _jour(e["premiere_echeance"])
        for col in "GHIJKL":
            ec[f"{col}{r}"] = f'=IF(N(C{r})=0,"",0)'
        ec[f"M{r}"] = ligne
    ec["A37"], ec["C37"], ec["E37"] = "TOTAL", "=SUM(C16:C35)", '=SUMIFS(E16:E35,K16:K35,"En cours")'
    for col in "IJKL":
        ec[f"{col}37"] = "=0"


def _prevision(ws, foyer: FoyerFictif) -> None:
    """Les postes en A, les modes en ligne 12, les réglages en O, et dans B:M des formules (ici `=0`) sauf là où une
    valeur a été saisie par-dessus."""
    p = foyer.prevision
    ws["A1"], ws["A10"], ws["N10"], ws["O10"], ws["P10"] = ("PRÉVISION ANNUELLE", "Poste", "Total", "Réglage",
                                                            "Moyenne des mois réels")
    for r, libelle in {4: "Solde de départ (1er du mois en cours)", 5: "Solde projeté au 31 décembre",
                       6: "Marge la plus faible", 7: "Découvert autorisé", 8: "Reste avant le découvert", 11: "Statut",
                       12: "Mode", 13: "Mode appliqué", 14: "Contrôle", 15: "REVENUS", 18: "Autres revenus",
                       19: "Total des revenus", 21: "CHARGES RÉCURRENTES ET AUTRES POSTES",
                       22: "Charges cochées Prévision", 24: "BUDGETS VARIABLES", 34: "Total des budgets",
                       36: "RÉSULTAT", 37: "Total des sorties", 38: "Solde du mois", 39: "Solde cumulé",
                       40: "Débits différés en attente", 41: "Marge de manœuvre", 42: "Découvert autorisé"}.items():
        ws[f"A{r}"] = libelle
    for c in range(2, 14):
        ws.cell(10, c, MOIS[c - 2].capitalize())
        ws.cell(12, c, p["modes"].get(c - 1, "Auto"))
    revenus = [c["nom"] for c in foyer.categories if c["budget_variable"] and c["type"] == "Revenu"][:2]
    budgets = [c["nom"] for c in foyer.categories if c["budget_variable"] and c["type"] != "Revenu"][:9]
    postes = {**{16 + i: ("revenu", nom) for i, nom in enumerate(revenus)}, 18: ("autres_revenus", ""),
              22: ("charges", ""), **{25 + i: ("budget", nom) for i, nom in enumerate(budgets)},
              40: ("debits_differes", "")}
    for r, (poste, categorie) in postes.items():
        if categorie:
            ws[f"A{r}"] = categorie
        ws[f"O{r}"] = ("Suit l'échéancier des charges" if poste == "charges"
                       else _euros(p["reglages"].get((poste, categorie), 0)))
        for c in range(2, 14):
            saisie = p["saisies"].get((poste, categorie, c - 1))
            ws.cell(r, c, "=0" if saisie is None else _euros(saisie))
    for r in (19, 34, 37, 38, 39, 41, 42):
        for c in range(2, 14):
            ws.cell(r, c, "=0")


# Comme le vrai : les blocs forcés de Flux budget écrits sans accents.
LIBELLES_BLOCS = {"incompressible": "Depenses incompressibles", "pilotable": "Depenses compressibles",
                  "epargne": "Epargne", "mixte": "Mixte"}


def _comprendre(feuilles: dict, foyer: FoyerFictif) -> None:
    """Les zones de saisie des pages Comprendre : le type d'analyse et les catégories (Analyse E3, A6:A35), les
    catégories et les blocs forcés (Flux budget A18:A42, F18:F42). Les résultats viennent de `valeurs_calculees`."""
    noms = [c["nom"] for c in foyer.categories]
    analyse = feuilles["Analyse"]
    analyse["A1"], analyse["D3"], analyse["E3"] = "Analyse croisée", "Type :", "Dépense"
    for r, nom in enumerate(noms[:30], start=6):
        analyse[f"A{r}"] = nom
    analyse["A36"] = "TOTAL"
    flux = feuilles["Flux budget"]
    flux["A1"], flux["A17"], flux["F17"] = "Flux budget", "Catégorie", "Bloc forcé"
    for r, nom in enumerate(noms[:25], start=18):
        flux[f"A{r}"] = nom
        if nom in foyer.blocs_budget:
            flux[f"F{r}"] = LIBELLES_BLOCS[foyer.blocs_budget[nom]]


def _cartes_et_epargne(feuilles: dict, foyer: FoyerFictif) -> None:
    """Les zones de saisie de Cartes (les cartes A7:A9, les en-têtes des répartitions B32:C32, les catégories A33:A62)
    et d'Épargne (A11:C14, I11:I14). Les résultats viennent de `valeurs_calculees`."""
    ws = feuilles["Cartes"]
    ws["A1"], ws["A3"], ws["C3"] = "Cartes à débit différé", "Année analysée", 2026
    for col, titre in zip("ABCDEFGHIJ", ["Carte", "Titulaire", "Nb d'achats", "Total des achats", "Panier moyen",
                                         "1er achat", "Dernier achat", "Règlements prélevés", "Écart",
                                         "Détail disponible"]):
        ws[f"{col}6"] = titre
    cartes = [c for c in foyer.comptes if c["nature"] == "carte"]
    for r, c in enumerate(cartes[:3], start=7):
        ws[f"A{r}"], ws[f"B{r}"] = c["nom"], c["nom"].split("(")[-1].rstrip(")")
    ws["A10"], ws["A15"], ws["H15"], ws["I15"], ws["J15"] = "TOTAL", "Mois de règlement", "Total prélevé", \
        "Total détaillé", "Écart"
    for r in range(16, 28):
        ws[f"A{r}"] = NOMS[r - 16]
    ws["A28"], ws["A32"], ws["D32"], ws["A63"] = "TOTAL", "Catégorie", "Total", "TOTAL"
    ws["A67"], ws["D67"] = "Mois", "Total"
    for col, c in zip("BC", cartes[:2]):
        ws[f"{col}32"] = ws[f"{col}67"] = f"Carte {c['numero_carte']}"
    for r, c in enumerate(foyer.categories[:30], start=33):
        ws[f"A{r}"] = c["nom"]
    for r in range(68, 80):
        ws[f"A{r}"] = NOMS[r - 68]
    ws = feuilles["Épargne"]
    ws["A1"], ws["A4"], ws["A5"] = "Épargne", "Taux du Livret A", "Total au 1er janvier"
    ws["A6"], ws["A7"] = "Total estimé aujourd'hui", "Total projeté au 31 décembre"
    for col, titre in zip("ABCDEFGHIJ", ["Titulaire", "Sous-catégorie", "Solde au 1er janvier", "Versements",
                                         "Retraits", "Solde estimé", "Intérêts projetés", "Solde au 31/12",
                                         "Solde relevé", "Écart"]):
        ws[f"{col}10"] = titre
    for r, l in enumerate(foyer.livrets[:4], start=11):
        ws[f"A{r}"], ws[f"B{r}"] = l["titulaire"], l["sous_categorie"]
        ws[f"C{r}"], ws[f"I{r}"] = _euros(l["solde_debut"]), _euros(l["solde_releve"])
    ws["A15"], ws["A18"] = "TOTAL", "Mouvements Épargne & placements du journal"
    ws["A19"], ws["A20"] = "Dont attribué aux quatre livrets", "Reste à reclasser"


def valeurs_tableau_de_bord(foyer: FoyerFictif, annee: int) -> dict[str, object]:
    """Ce que le tableau de bord du classeur afficherait (docs/reference/tableau-de-bord.md), calculé à part sur le
    foyer : à passer en `valeurs_calculees` pour que le contrôle des chiffres soit tout vert."""
    def somme(genre: str, mois: int | None = None) -> int:
        return sum(o["montant"] for o in foyer.operations if o["type"] == genre and o["budget"]
                   and o["date"].startswith(str(annee)) and (mois is None or int(o["date"][5:7]) == mois))
    revenus, depenses = somme("Revenu"), somme("Dépense")
    valeurs: dict[str, object] = {"Tableau de bord!C3": annee, "Tableau de bord!C6": revenus / 100,
                                  "Tableau de bord!C7": depenses / 100, "Tableau de bord!C8": (revenus - depenses) / 100}
    # épargne estimée (Épargne C6) : soldes au 1er janvier + mouvements des catégories d'épargne de l'année
    epargne = {c["nom"] for c in foyer.categories if c["nature"] == "Épargne"}
    mouvements = sum((o["montant"] if o["type"] == "Dépense" else -o["montant"]) for o in foyer.operations
                     if o["categorie"] in epargne and o["date"].startswith(str(annee)))
    if foyer.livrets:
        valeurs["Tableau de bord!C13"] = (sum(l["solde_debut"] or 0 for l in foyer.livrets) + mouvements) / 100
    for mois in range(1, 13):
        valeurs[f"Tableau de bord!C{15 + mois}"] = somme("Revenu", mois) / 100
        valeurs[f"Tableau de bord!D{15 + mois}"] = somme("Dépense", mois) / 100
    return valeurs


def _valeur_excel(v, unite: str):
    if v is None:
        return None
    if unite == "date":
        return datetime.fromisoformat(v)
    return v if unite == "nombre" else v / 100


def valeurs_pecule(conn: sqlite3.Connection, annee: int, aujourd_hui: date) -> dict[str, object]:
    """Ce que Pécule calcule pour les cellules de résultat des blocs de la comparaison, en valeurs Excel (euros,
    dates, nombres) : posées dans le classeur inventé, elles rendent sa comparaison toute verte. Les blocs lus par
    cellules sont calculés avec les réglages par défaut, ceux qu'écrit `fabriquer` (type Dépense, catégories du
    référentiel) ; les autres posent leurs cellules eux-mêmes (`vers_excel`)."""
    from ..reprise import comparaison
    valeurs: dict[str, object] = {}
    for bloc in comparaison.BLOCS:
        if bloc.cellules is not None:
            calcul = bloc.calculer(conn, annee, aujourd_hui)
            for libelle, adresse in bloc.cellules(annee).items():
                valeurs[adresse] = _valeur_excel(calcul.get(libelle), bloc.unite(libelle))
        elif bloc.vers_excel is not None:
            valeurs.update(bloc.vers_excel(conn, annee, aujourd_hui))
    return valeurs


def valeurs_de_la_demo(foyer: FoyerFictif, annee: int = 2026) -> dict[str, object]:
    """Les cellules de résultat du classeur de la démo : celles du tableau de bord calculées à part sur le foyer,
    les autres calculées par Pécule sur une reprise d'essai (base temporaire), à la date du classeur."""
    from .. import db
    from ..reprise.appliquer import _ecrire
    from ..reprise.classeur import lire
    with tempfile.TemporaryDirectory(prefix="pecule-classeur-") as dossier:
        chemin = Path(dossier) / "classeur.xlsx"
        fabriquer(chemin, foyer)
        conn = db.connecter(Path(dossier) / "essai.db")
        try:
            db.migrer(conn)
            with db.transaction(conn):
                _ecrire(conn, lire(chemin), datetime.combine(DATE_DU_CLASSEUR, time(9, 0)).isoformat())
            valeurs = valeurs_pecule(conn, annee, DATE_DU_CLASSEUR)
        finally:
            conn.close()
    return {**valeurs, **valeurs_tableau_de_bord(foyer, annee)}


def fabriquer(chemin: Path, foyer: FoyerFictif, *, valeurs_calculees: dict[str, object] | None = None,
              abimer: dict | None = None) -> None:
    """Écrit le classeur. `valeurs_calculees` : « Feuille!A1 » → valeur, pour les cellules de résultat.
    `abimer` : montant_ligne_3 (valeur d'erreur écrite dans le montant de la 3e opération), ligne_vide (numéro
    de l'opération dont la ligne est vidée), categorie_inconnue (catégorie donnée à une opération)."""
    abimer = abimer or {}
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    feuilles = {nom: wb.create_sheet(nom) for nom in FEUILLES}

    ops = []
    for o in foyer.operations:
        jour = _jour(o["date"])
        ops.append([jour, o["type"], o["categorie"], o["sous_categorie"] or None, o["libelle"], _euros(o["montant"]),
                    o["compte"], _oui(o["pointee"]), _oui(o["recurrente"]), o["commentaire"] or None, jour.year,
                    jour.month, _oui(o["budget"]), _jour(o["date_reglement"]), o["reference"] or None,
                    None if o["pointee"] else "À pointer"])
    tx = feuilles["Transactions"]
    tx["A1"] = "Transactions"
    _tableau(tx, "tblTransactions", ops)

    pp = feuilles["PayPal"]
    _tableau(pp, "tblPayPal", [[_jour(p["date"]), time.fromisoformat(p["heure"]), p["marchand"] or None, p["nature"],
                                p["type_paypal"], p["etat"], _euros(p["montant"]), p["numero"], p["categorie"],
                                p["sous_categorie"] or None, _jour(p["correspondance_date"]), p["ecart_jours"]]
                               for p in foyer.paypal])
    _tableau(feuilles["Journal imports"], "tblImports",
             [[datetime.fromisoformat(i["date_import"]), i["source"], _jour(i["debut"]), _jour(i["fin"]), i["lignes"],
               _euros(i["montant"]), i["fichier"], i["remarque"] or None] for i in foyer.imports])
    _recurrent(feuilles, foyer)

    _parametres(feuilles["Paramètres"], foyer)
    wb.defined_names["Decouvert_Autorise"] = DefinedName("Decouvert_Autorise", attr_text="'Paramètres'!$I$5")
    _prevision(feuilles["Prévision annuelle"], foyer)
    _comprendre(feuilles, foyer)
    _cartes_et_epargne(feuilles, foyer)
    maison.ecrire_feuilles(feuilles, foyer.maison)
    tdb = feuilles["Tableau de bord"]
    tdb["A31"] = "RAPPROCHEMENT BANCAIRE"
    tdb["A32"], tdb["C32"] = "Compte à rapprocher", foyer.rapprochement["compte"]
    tdb["A33"], tdb["C33"] = "Solde de départ du compte", _euros(foyer.rapprochement["solde_depart"])
    tdb["A37"], tdb["C37"] = "Solde réel du relevé", _euros(foyer.rapprochement["solde_releve"])

    if "montant_ligne_3" in abimer:
        cellule = tx["F7"]
        cellule.value = abimer["montant_ligne_3"]
        cellule.data_type = "e"
    if "categorie_inconnue" in abimer:
        ligne = 5 if abimer.get("ligne_vide") != 1 else 6
        tx[f"C{ligne}"] = abimer["categorie_inconnue"]
    if "ligne_vide" in abimer:
        for colonne in range(1, len(EN_TETES["tblTransactions"]) + 1):
            tx.cell(4 + abimer["ligne_vide"], colonne).value = None
    for adresse, valeur in (valeurs_calculees or {}).items():
        feuille, cellule = adresse.rsplit("!", 1)
        feuilles[feuille][cellule] = valeur
    # Comme le vrai, la date du dernier enregistrement : wb.save() la remplacerait par l'heure présente.
    wb.properties.modified = datetime.combine(DATE_DU_CLASSEUR, time(9, 0))
    with ZipFile(chemin, "w", ZIP_DEFLATED, allowZip64=True) as archive:
        ExcelWriter(wb, archive).save()
